#!/usr/bin/env python3
"""Validate a workflow.yaml and optionally render a Mermaid stateDiagram.

Usage: python validate_workflow.py workflow.yaml [--mermaid]
Exit code 0 = valid, 1 = errors found.
"""
import sys
from collections import deque

import yaml

KNOWN_EVENTS = {
    "booking.created", "booking.pending_approval", "booking.approved", "booking.rejected",
    "booking.payment_pending", "booking.payment_succeeded", "booking.payment_failed",
    "booking.confirmed", "booking.cancelled", "booking.rescheduled", "booking.expired",
    "booking.reminder_due", "booking.completed", "booking.no_show", "booking.waitlist_promoted",
}


def validate(spec: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    pol = spec.get("policies", {})
    states = {s["id"]: s for s in spec.get("states", [])}
    trans = spec.get("transitions", [])
    initial = spec.get("initial_state")

    if initial not in states:
        errors.append(f"initial_state '{initial}' is not a defined state")
    for t in trans:
        for end in ("from", "to"):
            if t.get(end) not in states:
                errors.append(f"transition {t.get('from')}->{t.get('to')}: unknown state '{t.get(end)}'")
        if t.get("event") and t["event"] not in KNOWN_EVENTS:
            warnings.append(f"custom event '{t['event']}' (not in the standard list)")

    out = {s: [t for t in trans if t.get("from") == s] for s in states}
    for sid, s in states.items():
        if s.get("terminal"):
            if out[sid]:
                errors.append(f"terminal state '{sid}' has outgoing transitions")
        elif not out[sid]:
            errors.append(f"dead end: non-terminal state '{sid}' has no outgoing transition")
        if s.get("timeout_minutes") and not any(t.get("guard") == "timeout" for t in out[sid]):
            errors.append(f"state '{sid}' has timeout_minutes but no transition with guard: timeout")

    if initial in states:
        seen, q = {initial}, deque([initial])
        while q:
            cur = q.popleft()
            for t in out.get(cur, []):
                if t.get("to") in states and t["to"] not in seen:
                    seen.add(t["to"])
                    q.append(t["to"])
        for sid in states:
            if sid not in seen:
                errors.append(f"state '{sid}' is unreachable from initial_state")
        if not any(states[s].get("terminal") for s in seen):
            errors.append("no terminal state is reachable")

    approval, payment, order = pol.get("approval"), pol.get("payment"), pol.get("order")
    if payment not in (None, "none") and "pending_payment" not in states:
        errors.append("payment policy requires a 'pending_payment' state")
    if approval == "manual" and "pending_approval" not in states:
        errors.append("manual approval requires a 'pending_approval' state")
    if approval == "manual" and payment not in (None, "none") and order not in ("approve_then_pay", "pay_then_approve"):
        errors.append("manual approval + payment requires policies.order (approve_then_pay | pay_then_approve)")
    if not (approval == "manual" and payment not in (None, "none")) and order:
        warnings.append("policies.order is set but unused (needs manual approval AND payment)")
    if order == "pay_then_approve" and not any("refund_deposit" in (t.get("effects") or []) and t.get("to") == "rejected" for t in trans):
        errors.append("pay_then_approve: the rejection transition must include the refund_deposit effect")
    if "cancelled" in states and not pol.get("cancellation"):
        warnings.append("cancelled state exists but policies.cancellation is missing")
    if "confirmed" in states:
        if not any("schedule_reminders" in (t.get("effects") or []) for t in trans if t.get("to") == "confirmed"):
            warnings.append("no transition into 'confirmed' schedules reminders")
    return errors, warnings


def mermaid(spec: dict) -> str:
    lines = ["stateDiagram-v2", f"    [*] --> {spec['initial_state']}"]
    for t in spec["transitions"]:
        lines.append(f"    {t['from']} --> {t['to']}: {t.get('event', '')}")
    for s in spec["states"]:
        if s.get("terminal"):
            lines.append(f"    {s['id']} --> [*]")
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    spec = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
    if "--mermaid" in sys.argv:
        print(mermaid(spec))
    errors, warnings = validate(spec)
    for w in warnings:
        print(f"WARN  {w}", file=sys.stderr)
    for e in errors:
        print(f"ERROR {e}", file=sys.stderr)
    print(f"{'INVALID' if errors else 'VALID'}: {len(errors)} errors, {len(warnings)} warnings", file=sys.stderr)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
