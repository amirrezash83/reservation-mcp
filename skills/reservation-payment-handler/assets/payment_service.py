"""Reference skeleton for reservation payment handling (stdlib only).

Shows the invariants, not a production adapter:
  - amount is server-computed and re-checked after verify
  - callbacks are idempotent (same callback twice -> one confirmation)
  - late payment (hold expired) -> re-acquire slot if free, else refund
Replace FakeGateway with a real adapter, and the in-memory dicts + lock with a DB
transaction (row lock / unique constraint on (provider, gateway_ref)).
"""
from __future__ import annotations

import threading
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable


@dataclass
class VerifyResult:
    ok: bool
    amount_rial: int = 0
    receipt_ref: str | None = None


class Gateway(ABC):
    @abstractmethod
    def request(self, payment_id: str, amount_rial: int) -> tuple[str, str]:
        """-> (gateway_ref, redirect_url)"""

    @abstractmethod
    def verify(self, gateway_ref: str) -> VerifyResult: ...

    @abstractmethod
    def refund(self, receipt_ref: str, amount_rial: int) -> bool: ...


@dataclass
class Payment:
    id: str
    booking_id: str
    attempt: int
    amount_rial: int
    gateway_ref: str
    state: str = "pending"          # pending|verifying|succeeded|failed|refunded
    receipt_ref: str | None = None


class PaymentService:
    def __init__(self, gateway: Gateway, emit: Callable[[str, dict], None], max_attempts: int = 3):
        self.gw, self.emit, self.max_attempts = gateway, emit, max_attempts
        self.payments: dict[str, Payment] = {}
        self.by_ref: dict[str, Payment] = {}
        self._lock = threading.Lock()   # stand-in for a DB row lock

    def start(self, booking_id: str, amount_rial: int, booking_state: str) -> tuple[Payment, str]:
        if booking_state != "pending_payment":
            raise ValueError("booking is not waiting for payment")
        mine = [p for p in self.payments.values() if p.booking_id == booking_id]
        if any(p.state == "succeeded" for p in mine):
            raise ValueError("booking already paid")
        if len(mine) >= self.max_attempts:
            raise ValueError("max attempts reached")
        pid = uuid.uuid4().hex[:12]
        ref, url = self.gw.request(pid, amount_rial)       # amount comes from the server, never the client
        p = Payment(pid, booking_id, len(mine) + 1, amount_rial, ref)
        self.payments[pid], self.by_ref[ref] = p, p
        return p, url

    def handle_callback(self, gateway_ref: str, customer_ok: bool, booking_state: str, slot_free: bool) -> Payment:
        p = self.by_ref.get(gateway_ref)
        if p is None:
            raise KeyError("unknown gateway reference")
        with self._lock:
            if p.state in ("succeeded", "failed", "refunded"):
                return p                                    # idempotent: no second event
            if not customer_ok:
                p.state = "failed"
                self.emit("booking.payment_failed", {"booking_id": p.booking_id})
                return p
            p.state = "verifying"
            v = self.gw.verify(gateway_ref)
            if not v.ok:
                p.state = "failed"
                self.emit("booking.payment_failed", {"booking_id": p.booking_id})
                return p
            p.receipt_ref = v.receipt_ref
            if v.amount_rial != p.amount_rial:              # money moved but amount is wrong: refund + alert
                self.gw.refund(v.receipt_ref, v.amount_rial)
                p.state = "refunded"
                self.emit("payment.amount_mismatch", {"booking_id": p.booking_id})
                return p
            if booking_state != "pending_payment" and not slot_free:   # late payment, slot gone
                self.gw.refund(v.receipt_ref, p.amount_rial)
                p.state = "refunded"
                self.emit("payment.late_refunded", {"booking_id": p.booking_id})
                return p
            p.state = "succeeded"                           # includes the re-acquire case when slot_free
            self.emit("booking.payment_succeeded", {"booking_id": p.booking_id, "receipt_ref": p.receipt_ref,
                                                    "reacquired": booking_state != "pending_payment"})
            return p


class FakeGateway(Gateway):
    def __init__(self):
        self.paid: dict[str, int] = {}
        self.refunds: list[tuple[str, int]] = []

    def request(self, payment_id, amount_rial):
        ref = "REF-" + payment_id
        self.paid[ref] = amount_rial
        return ref, f"https://gateway.test/pay/{ref}"

    def verify(self, gateway_ref):
        return VerifyResult(True, self.paid[gateway_ref], "RCPT-" + gateway_ref)

    def refund(self, receipt_ref, amount_rial):
        self.refunds.append((receipt_ref, amount_rial))
        return True


def _self_test():
    ev: list[tuple[str, dict]] = []
    gw = FakeGateway()
    svc = PaymentService(gw, lambda n, d: ev.append((n, d)))

    # 1. duplicate callback -> exactly one confirmation
    p, _ = svc.start("b1", 300_000, "pending_payment")
    svc.handle_callback(p.gateway_ref, True, "pending_payment", True)
    svc.handle_callback(p.gateway_ref, True, "pending_payment", True)
    assert [n for n, _ in ev].count("booking.payment_succeeded") == 1

    # 2. already paid booking cannot start another attempt
    try:
        svc.start("b1", 300_000, "pending_payment")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass

    # 3. amount mismatch -> refunded, no confirmation
    p2, _ = svc.start("b2", 300_000, "pending_payment")
    gw.paid[p2.gateway_ref] = 1                              # gateway reports a different amount
    r = svc.handle_callback(p2.gateway_ref, True, "pending_payment", True)
    assert r.state == "refunded" and gw.refunds

    # 4. late payment, slot still free -> re-acquired
    p3, _ = svc.start("b3", 300_000, "pending_payment")
    r = svc.handle_callback(p3.gateway_ref, True, "expired", True)
    assert r.state == "succeeded" and ev[-1][1]["reacquired"] is True

    # 5. late payment, slot taken -> refunded
    p4, _ = svc.start("b4", 300_000, "pending_payment")
    r = svc.handle_callback(p4.gateway_ref, True, "expired", False)
    assert r.state == "refunded" and ev[-1][0] == "payment.late_refunded"

    # 6. customer cancelled at gateway -> failed, retry allowed
    p5, _ = svc.start("b5", 300_000, "pending_payment")
    svc.handle_callback(p5.gateway_ref, False, "pending_payment", True)
    svc.start("b5", 300_000, "pending_payment")
    print("payment_service self-test: OK")


if __name__ == "__main__":
    _self_test()
