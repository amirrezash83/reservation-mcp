"""Reference SQLAlchemy 2.0 models & transactional booking repository skeleton.

Shows the database invariants defined in database.yaml:
  - UTC timestamptz columns across all tables
  - PostgreSQL EXCLUDE USING gist constraint preventing double-booking on active states
  - Transactional Outbox + BookingStateHistory written atomically in one DB commit
  - Idempotent payment transaction lookup with row-level lock (with_for_update)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint, JSONB, TSTZRANGE, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_code: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    service_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)

    state: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    start_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    hold_expires_at_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    seats_reserved: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    total_price_irr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    deposit_amount_irr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    payment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="not_required")

    question_answers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    rescheduled_from_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bookings.id"), nullable=True
    )

    created_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        # Prevents double-booking on the same resource for overlapping UTC ranges in active states
        ExcludeConstraint(
            ("resource_id", "="),
            (text("tstzrange(start_at_utc, end_at_utc, '[)')"), "&&"),
            name="bookings_no_overlap_excl",
            using="gist",
            where=text("resource_id IS NOT NULL AND state IN ('pending_approval', 'pending_payment', 'confirmed')"),
        ),
        Index("ix_bookings_resource_agenda", "business_id", "resource_id", "start_at_utc"),
        Index(
            "ix_bookings_hold_expiry",
            "hold_expires_at_utc",
            postgresql_where=text("state IN ('pending_payment', 'pending_approval')"),
        ),
    )


class BookingStateHistory(Base):
    __tablename__ = "booking_state_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_state: Mapped[str] = mapped_column(String(32), nullable=False)
    event: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dedupe_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    booking_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expire_after_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index(
            "ix_outbox_pending_poll",
            "status",
            "next_attempt_at_utc",
            postgresql_where=text("status IN ('pending', 'failed')"),
        ),
    )


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_irr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    authority: Mapped[str] = mapped_column(String(128), nullable=False)
    track_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="initiated")
    raw_callback: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("provider", "authority", name="uq_payment_provider_authority"),
    )


async def transition_booking_atomic(
    session: Any,
    booking: Booking,
    *,
    to_state: str,
    event: str,
    actor_type: str,
    actor_id: str | None = None,
    reason: str | None = None,
    effects: list[str] | None = None,
    hold_ttl_minutes: int | None = None,
) -> None:
    """Apply a workflow transition, audit history, and outbox effects in one atomic DB transaction."""
    prev_state = booking.state
    booking.state = to_state
    booking.hold_expires_at_utc = (
        utcnow() + timedelta(minutes=hold_ttl_minutes)
        if hold_ttl_minutes and to_state in ("pending_payment", "pending_approval")
        else None
    )

    history = BookingStateHistory(
        booking_id=booking.id,
        from_state=prev_state,
        to_state=to_state,
        event=event,
        actor_type=actor_type,
        actor_id=actor_id,
        reason=reason,
    )
    session.add(history)
    await session.flush()

    for eff in effects or []:
        session.add(
            OutboxEvent(
                dedupe_key=f"{booking.id}:{eff}:{history.id}",
                booking_id=booking.id,
                event_type=eff,
                payload={
                    "booking_id": str(booking.id),
                    "booking_code": booking.booking_code,
                    "event": event,
                    "state": to_state,
                    "previous_state": prev_state,
                },
            )
        )
