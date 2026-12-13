#!/usr/bin/env python3
"""Validate payment.yaml, optionally cross-checking a workflow.yaml.

Usage: python validate_payment_spec.py payment.yaml [--workflow workflow.yaml]
Exit code 0 = valid, 1 = errors.
"""
import sys

import yaml

PROVIDERS = {"zarinpal": "gateway", "zibal": "gateway", "snappay": "bnpl", "digipay": "bnpl"}


def validate(spec: dict, wf: dict | None = None) -> tuple[list[str], list[str]]:
    e, w = [], []
    p = spec.get("payment", {})
    amt, gw = p.get("amount", {}), p.get("gateway", {})

    if p.get("method") not in ("deposit", "full"):
        e.append("payment.method must be 'deposit' or 'full'")
    if amt.get("gateway_unit") not in ("rial", "toman"):
        e.append("amount.gateway_unit must be declared ('rial' or 'toman')")
    if amt.get("stored_as") != "integer_rial":
        e.append("amount.stored_as must be 'integer_rial' (store integers, convert only in the adapter)")
    rule, val = amt.get("rule"), amt.get("value")
    if rule not in ("fixed", "percent", "per_service"):
        e.append("amount.rule must be fixed | percent | per_service")
    elif rule == "percent" and not (isinstance(val, (int, float)) and 1 <= val <= 100):
        e.append("amount.value must be 1-100 for rule 'percent'")
    elif rule == "fixed" and not (isinstance(val, int) and val > 0):
        e.append("amount.value must be a positive integer for rule 'fixed'")
    if p.get("method") == "full" and rule == "percent" and val != 100:
        w.append("method 'full' with a percent rule other than 100")

    prov = gw.get("provider")
    if prov not in PROVIDERS:
        e.append(f"gateway.provider must be one of {sorted(PROVIDERS)}")
    else:
        if gw.get("kind") != PROVIDERS[prov]:
            e.append(f"provider '{prov}' is kind '{PROVIDERS[prov]}', spec says '{gw.get('kind')}'")
        if PROVIDERS[prov] == "bnpl":
            w.append("BNPL is 'later' in MVP scope: design the hook only, do not build it now")
    if gw.get("verify_server_side") is not True:
        e.append("gateway.verify_server_side must be true (the redirect is not proof of payment)")
    if gw.get("mode") not in ("sandbox", "production"):
        e.append("gateway.mode must be 'sandbox' or 'production'")
    url = str(gw.get("callback_url", ""))
    if gw.get("mode") == "production" and not url.startswith("https://"):
        e.append("callback_url must be https:// in production")
    if not url:
        e.append("gateway.callback_url is required")
    mid = str(gw.get("merchant_id", ""))
    if mid and not (mid.startswith("${") and mid.endswith("}")):
        e.append("merchant_id must be an ${ENV_VAR} placeholder, not a literal secret")
    if gw.get("refund_mode") not in ("api", "manual"):
        e.append("gateway.refund_mode must be 'api' or 'manual'")

    att = p.get("attempts", {})
    if not (isinstance(att.get("max"), int) and att["max"] >= 1):
        e.append("attempts.max must be an integer >= 1")
    if not (isinstance(att.get("ttl_minutes"), int) and att["ttl_minutes"] >= 1):
        e.append("attempts.ttl_minutes must be an integer >= 1")
    idem = p.get("idempotency", {})
    if not idem.get("unique_on") or idem.get("single_success_per_booking") is not True:
        e.append("idempotency needs unique_on and single_success_per_booking: true")
    if p.get("late_payment") not in ("reacquire_or_refund", "refund"):
        e.append("late_payment must be reacquire_or_refund | refund")
    rec = p.get("reconciliation", {})
    if PROVIDERS.get(prov) == "gateway" and not rec.get("enabled"):
        e.append("reconciliation must be enabled for redirect gateways (callbacks can be lost)")
    if rec.get("enabled") and rec.get("pending_older_than_minutes", 0) < att.get("ttl_minutes", 0):
        w.append("reconciliation checks attempts younger than the attempt TTL; raise pending_older_than_minutes")

    if wf:
        pol = wf.get("policies", {})
        wpay = pol.get("payment", "none")
        if wpay in (None, "none"):
            e.append("workflow.yaml has payment: none but a payment spec exists")
        elif wpay != p.get("method"):
            e.append(f"payment.method '{p.get('method')}' differs from workflow policies.payment '{wpay}'")
        hold = pol.get("hold_ttl_minutes", {}).get("payment")
        if hold and att.get("ttl_minutes", 0) > hold:
            e.append(f"attempts.ttl_minutes ({att.get('ttl_minutes')}) exceeds the workflow payment hold ({hold}); the slot would be released while the attempt is open")
        canc = pol.get("cancellation", {})
        refund = p.get("refund", {})
        if canc.get("deposit_refund_before_cutoff") and refund.get("before_cutoff") == "none":
            e.append("workflow refunds before the cutoff but payment.refund.before_cutoff is 'none'")
        if not canc.get("deposit_refund_after_cutoff") and refund.get("after_cutoff") not in ("none", None):
            e.append("workflow does not refund after the cutoff but payment.refund.after_cutoff is not 'none'")
        if pol.get("order") == "pay_then_approve" and gw.get("refund_mode") == "manual":
            w.append("pay_then_approve rejects need refunds; manual refund mode means operator work on every rejection")
    return e, w


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    spec = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
    wf = None
    if "--workflow" in sys.argv:
        wf = yaml.safe_load(open(sys.argv[sys.argv.index("--workflow") + 1], encoding="utf-8"))
    errors, warnings = validate(spec, wf)
    for x in warnings:
        print(f"WARN  {x}", file=sys.stderr)
    for x in errors:
        print(f"ERROR {x}", file=sys.stderr)
    print(f"{'INVALID' if errors else 'VALID'}: {len(errors)} errors, {len(warnings)} warnings", file=sys.stderr)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
