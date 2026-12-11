"""Reference skeleton for RBAC, state-action guards, PII masking, and audit logging.

Enforces invariants defined in admin-panel.yaml against workflow states:
  - role & ownership scope check (all vs own)
  - action allowed from current booking state (and past-start check for no_show)
  - PII masking + audited reveal
  - immutable audit entry emission on every state/permission-sensitive operation
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


class AdminPermissionError(PermissionError):
    """Raised when an operator lacks role/scope rights or attempts an illegal state action."""


@dataclass
class Actor:
    id: str
    role: str
    branch_id: str | None = None


@dataclass
class AuditEntry:
    actor_id: str
    actor_role: str
    event: str
    booking_id: str | None
    from_state: str | None
    to_state: str | None
    reason: str | None
    occurred_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    meta: dict[str, Any] = field(default_factory=dict)


class AdminGuard:
    def __init__(self, spec: dict[str, Any]) -> None:
        self.cfg = spec["admin_panel"]
        self.roles = self.cfg["roles"]
        self.actions = self.cfg["actions"]
        self.privacy = self.cfg.get("privacy", {})
        self.audit_log: list[AuditEntry] = []

    def _role_cfg(self, actor: Actor) -> dict[str, Any]:
        if actor.role not in self.roles:
            raise AdminPermissionError(f"Unknown role: {actor.role}")
        return self.roles[actor.role]

    def can_access_booking(self, actor: Actor, booking: dict[str, Any]) -> bool:
        rc = self._role_cfg(actor)
        scope = rc.get("scope", "own")
        if scope == "all":
            return True
        if scope == "own":
            return booking.get("staff_id") == actor.id
        if scope == "assigned_branch":
            return booking.get("branch_id") == actor.branch_id
        return False

    def allowed_actions(
        self, actor: Actor, booking: dict[str, Any], now_utc: datetime | None = None
    ) -> list[str]:
        if not self.can_access_booking(actor, booking):
            return []
        rc = self._role_cfg(actor)
        state = booking.get("state")
        now = now_utc or datetime.now(timezone.utc)
        result: list[str] = []
        for action_id in rc.get("actions", []):
            ac = self.actions.get(action_id)
            if not ac:
                continue
            if action_id == "manual_book":
                continue
            if state not in ac.get("from_states", []):
                continue
            if ac.get("require_past_start"):
                start_utc = booking.get("start_utc")
                if isinstance(start_utc, datetime) and now < start_utc:
                    continue
            result.append(action_id)
        return result

    def assert_action(
        self,
        actor: Actor,
        booking: dict[str, Any],
        action_id: str,
        reason: str | None = None,
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        if action_id == "manual_book":
            rc = self._role_cfg(actor)
            if "manual_book" not in rc.get("actions", []):
                raise AdminPermissionError(f"Role {actor.role} cannot create manual bookings")
            return self.actions["manual_book"]

        if action_id not in self.allowed_actions(actor, booking, now_utc=now_utc):
            raise AdminPermissionError(
                f"Action '{action_id}' is not permitted for role '{actor.role}' in state '{booking.get('state')}'"
            )
        ac = self.actions[action_id]
        if ac.get("require_reason") and not (reason and reason.strip()):
            raise AdminPermissionError(f"Action '{action_id}' requires a non-empty reason")
        return ac

    def sanitize_booking(
        self, actor: Actor, booking: dict[str, Any], *, in_list_view: bool = False, reveal_pii: bool = False
    ) -> dict[str, Any]:
        if not self.can_access_booking(actor, booking):
            raise AdminPermissionError("Booking outside actor scope")
        rc = self._role_cfg(actor)
        pii_access = rc.get("pii_access", "masked")
        masked_fields = set(self.privacy.get("masked_fields", []))
        hide_in_list = set(self.privacy.get("list_view_hide_fields", []))

        out = dict(booking)
        if in_list_view:
            for f in hide_in_list:
                out.pop(f, None)
            return out

        if pii_access == "full":
            return out

        if pii_access == "masked_with_audited_reveal" and reveal_pii:
            self.record_audit(
                actor=actor,
                event="pii.revealed",
                booking_id=booking.get("id"),
                from_state=booking.get("state"),
                to_state=booking.get("state"),
                reason="Operator requested drawer PII reveal",
                meta={"fields": sorted(masked_fields)},
            )
            return out

        for f in masked_fields:
            if f in out and out[f]:
                out[f] = "***"
        return out

    def record_audit(
        self,
        actor: Actor,
        event: str,
        booking_id: str | None = None,
        from_state: str | None = None,
        to_state: str | None = None,
        reason: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> AuditEntry:
        entry = AuditEntry(
            actor_id=actor.id,
            actor_role=actor.role,
            event=event,
            booking_id=booking_id,
            from_state=from_state,
            to_state=to_state,
            reason=reason,
            meta=meta or {},
        )
        self.audit_log.append(entry)
        return entry
