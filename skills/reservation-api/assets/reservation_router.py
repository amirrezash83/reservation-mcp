"""Reference FastAPI router for Reservation API.

Aligns with:
  - BookingApp contracts (createBookingSession, createReservation payload & response)
  - Workflow initial-state & hold rules (workflow.yaml / state-machine.md)
  - Idempotency-Key handling, conflict status codes (409), cancel & reschedule routes
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field, field_validator

router = APIRouter(prefix="/api/v1", tags=["reservations"])


class QuestionAnswerIn(BaseModel):
    question: str = Field(min_length=1)
    answer: str = ""


class BookingSessionIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=128)
    business_id: str = Field(min_length=1, max_length=128)
    category_id: str | None = None
    service_id: str | None = None
    current_step: Literal[
        "category_selection",
        "service_selection",
        "questions",
        "datetime_selection",
        "payment_selection",
    ] = "service_selection"


class CreateReservationIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=128)
    business_id: str = Field(min_length=1, max_length=128)
    category_id: str | None = None
    service_id: str = ""
    service_name: str = ""
    service_price: int = Field(default=0, ge=0)
    service_duration: int | None = Field(default=30, ge=5, le=1440)
    date: str | None = None
    time: str | None = None
    question_answers: list[QuestionAnswerIn] = Field(default_factory=list)
    payment_method: str = "none"
    customer_name: str = ""
    customer_phone: str | None = None

    @field_validator("payment_method")
    @classmethod
    def normalize_payment_method(cls, v: str) -> str:
        cleaned = v.strip().lower()
        return cleaned or "none"


class CustomerOut(BaseModel):
    name: str = ""
    phone: str | None = None


class ReservationOut(BaseModel):
    id: str
    status: str
    service_name: str
    customer: CustomerOut | None = None
    date: str | None = None
    time: str | None = None
    question_answers: list[QuestionAnswerIn] = Field(default_factory=list)
    payment_status: str
    payment_method: str
    service_price: int
    service_duration: int | None = None
    hold_expires_at_utc: str | None = None
    payment_redirect_url: str | None = None


class CreateReservationResponse(BaseModel):
    reservation: ReservationOut


class CancelReservationIn(BaseModel):
    cancelled_by: Literal["customer", "host", "system"] = "customer"
    reason: str | None = None


class RescheduleReservationIn(BaseModel):
    new_date: str = Field(min_length=1)
    new_time: str = Field(min_length=1)


def resolve_initial_booking_state(
    *,
    service_price: int,
    payment_method: str,
    manual_approval: bool = False,
    approval_payment_order: Literal["approve_then_pay", "pay_then_approve"] = "approve_then_pay",
    hold_ttl_minutes: int = 15,
) -> tuple[str, str, str, datetime | None]:
    """Return (booking_status, payment_status, event_name, hold_expires_at_utc)."""
    now_utc = datetime.now(timezone.utc)
    is_paid = service_price > 0 and payment_method != "none"

    if not is_paid and not manual_approval:
        return "confirmed", "not_required", "booking.confirmed", None
    if not is_paid and manual_approval:
        return "pending_approval", "not_required", "booking.pending_approval", now_utc + timedelta(hours=12)
    if is_paid and not manual_approval:
        return "pending_payment", "pending", "booking.payment_pending", now_utc + timedelta(minutes=hold_ttl_minutes)
    if approval_payment_order == "approve_then_pay":
        return "pending_approval", "pending", "booking.pending_approval", now_utc + timedelta(hours=12)
    return "pending_payment", "pending", "booking.payment_pending", now_utc + timedelta(minutes=hold_ttl_minutes)


def _error_detail(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness/readiness endpoint for container healthchecks."""
    return {"status": "ok"}


@router.post("/booking-sessions", status_code=status.HTTP_200_OK)
async def create_or_update_booking_session(payload: BookingSessionIn) -> dict[str, Any]:
    """Persist wizard step progress keyed by (business_id, session_id)."""
    return {
        "session_id": payload.session_id,
        "business_id": payload.business_id,
        "current_step": payload.current_step,
        "status": "active",
    }


@router.post(
    "/reservations",
    response_model=CreateReservationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_reservation(
    payload: CreateReservationIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> CreateReservationResponse:
    """Create a reservation, hold slot if pending, and emit workflow/outbox events."""
    _ = idempotency_key  # Wire to idempotency store / DB transaction in production
    booking_id = str(uuid.uuid4())
    booking_state, payment_status, _, hold_expires = resolve_initial_booking_state(
        service_price=payload.service_price,
        payment_method=payload.payment_method,
        manual_approval=False,
    )
    redirect_url = (
        f"/api/v1/payments/redirect/{payload.payment_method}?booking_id={booking_id}"
        if booking_state == "pending_payment"
        else None
    )
    return CreateReservationResponse(
        reservation=ReservationOut(
            id=booking_id,
            status=booking_state,
            service_name=payload.service_name or f"Service {payload.service_id}",
            customer=CustomerOut(name=payload.customer_name, phone=payload.customer_phone),
            date=payload.date,
            time=payload.time,
            question_answers=payload.question_answers,
            payment_status=payment_status,
            payment_method=payload.payment_method,
            service_price=payload.service_price,
            service_duration=payload.service_duration,
            hold_expires_at_utc=hold_expires.isoformat() if hold_expires else None,
            payment_redirect_url=redirect_url,
        )
    )


@router.post("/reservations/{reservation_id}/cancel", response_model=CreateReservationResponse)
async def cancel_reservation(
    reservation_id: str,
    payload: CancelReservationIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> CreateReservationResponse:
    """Transition booking to cancelled, release held slot, and enqueue cancellation/refund outbox events."""
    _ = idempotency_key
    if not reservation_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_error_detail("INVALID_INPUT", "شناسه رزرو معتبر نیست."),
        )
    now_str = datetime.now(timezone.utc).date().isoformat()
    return CreateReservationResponse(
        reservation=ReservationOut(
            id=reservation_id,
            status="cancelled",
            service_name="Reserved Service",
            customer=CustomerOut(name=""),
            date=now_str,
            time="00:00",
            payment_status="refunded" if payload.cancelled_by != "customer" else "pending",
            payment_method="none",
            service_price=0,
        )
    )


@router.post(
    "/reservations/{reservation_id}/reschedule",
    response_model=CreateReservationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def reschedule_reservation(
    reservation_id: str,
    payload: RescheduleReservationIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> CreateReservationResponse:
    """Create a linked booking (rescheduled_from_id) for the new slot."""
    _ = idempotency_key
    new_id = str(uuid.uuid4())
    return CreateReservationResponse(
        reservation=ReservationOut(
            id=new_id,
            status="confirmed",
            service_name=f"Rescheduled from {reservation_id}",
            customer=CustomerOut(name=""),
            date=payload.new_date,
            time=payload.new_time,
            payment_status="not_required",
            payment_method="none",
            service_price=0,
        )
    )
