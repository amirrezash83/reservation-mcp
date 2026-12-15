#!/usr/bin/env python3
"""Validate api-spec.yaml, optionally cross-checking workflow.yaml, database.yaml, payment.yaml, and deploy.yaml.

Usage:
  python validate_api_spec.py api-spec.yaml [--workflow workflow.yaml] [--database database.yaml] [--payment payment.yaml] [--deploy deploy.yaml]
Exit code 0 = valid, 1 = errors.
"""
import sys
import yaml

VALID_FRAMEWORKS = {"fastapi"}
VALID_CALENDARS = {"jalali", "gregorian"}
VALID_CUSTOMER_AUTH = {"none", "session_token", "jwt"}
VALID_ADMIN_AUTH = {"jwt", "api_key"}


def validate(
    spec: dict,
    workflow: dict | None = None,
    database: dict | None = None,
    payment: dict | None = None,
    deploy: dict | None = None,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    cfg = spec.get("api")
    if not isinstance(cfg, dict):
        return ["Root 'api' mapping is required"], []

    if cfg.get("framework") not in VALID_FRAMEWORKS:
        errors.append(f"api.framework must be one of {sorted(VALID_FRAMEWORKS)}")

    prefix = str(cfg.get("prefix") or "")
    if not prefix.startswith("/"):
        errors.append("api.prefix must start with '/' (e.g. '/api/v1')")

    if not cfg.get("timezone"):
        errors.append("api.timezone is required")

    cal = cfg.get("calendar")
    if cal not in VALID_CALENDARS:
        errors.append(f"api.calendar must be one of {sorted(VALID_CALENDARS)}")

    idem = cfg.get("idempotency", {})
    if not isinstance(idem, dict) or not idem.get("required_on_mutations"):
        errors.append("api.idempotency.required_on_mutations must be true")
    if not idem.get("header_name"):
        warnings.append("api.idempotency.header_name is empty; defaulting to 'Idempotency-Key'")

    endpoints = cfg.get("endpoints")
    if not isinstance(endpoints, dict):
        errors.append("api.endpoints block is required")
        endpoints = {}
    else:
        for req_ep in ("healthz", "booking_sessions", "create_reservation", "cancel_reservation"):
            if not endpoints.get(req_ep):
                errors.append(f"api.endpoints.{req_ep} must be enabled")

    sec = cfg.get("security", {})
    if isinstance(sec, dict):
        if sec.get("customer_auth") not in VALID_CUSTOMER_AUTH:
            errors.append(f"api.security.customer_auth must be one of {sorted(VALID_CUSTOMER_AUTH)}")
        if sec.get("admin_auth") not in VALID_ADMIN_AUTH:
            errors.append(f"api.security.admin_auth must be one of {sorted(VALID_ADMIN_AUTH)}")
        if endpoints.get("inbound_webhook") and not sec.get("inbound_webhook_hmac"):
            warnings.append("inbound_webhook is enabled without inbound_webhook_hmac verification")

    # Cross-check workflow.yaml
    if isinstance(workflow, dict):
        wf = workflow.get("workflow", {})
        pol = workflow.get("policies", {})
        if wf.get("calendar") and cal and wf["calendar"] != cal:
            errors.append(f"Calendar mismatch: api-spec has '{cal}', workflow.yaml has '{wf['calendar']}'")
        if wf.get("timezone") and cfg.get("timezone") and wf["timezone"] != cfg.get("timezone"):
            warnings.append(f"Timezone mismatch: api-spec has '{cfg.get('timezone')}', workflow.yaml has '{wf['timezone']}'")
        if pol.get("payment") and pol.get("payment") != "none" and not endpoints.get("payment_callback"):
            errors.append("workflow policies.payment != 'none', so api.endpoints.payment_callback must be true")
        resch = pol.get("reschedule", {})
        if isinstance(resch, dict) and resch.get("allowed") and not endpoints.get("reschedule_reservation"):
            errors.append("workflow policies.reschedule.allowed is true, so api.endpoints.reschedule_reservation must be true")

    # Cross-check database.yaml
    if isinstance(database, dict):
        db = database.get("database", {})
        if db.get("timezone_storage") and db["timezone_storage"] != "UTC":
            errors.append("database.timezone_storage must be 'UTC' while api.timezone handles display/localization")

    # Cross-check payment.yaml
    if isinstance(payment, dict) and payment.get("payment", {}).get("enabled") and not endpoints.get("payment_callback"):
        errors.append("payment.yaml is enabled, so api.endpoints.payment_callback must be true")

    # Cross-check deploy.yaml
    if isinstance(deploy, dict):
        dep_svc = deploy.get("deploy", {}).get("services", {}).get("api", {})
        hc_path = dep_svc.get("healthcheck_path")
        if hc_path and hc_path != f"{prefix}/healthz" and hc_path != "/healthz":
            warnings.append(f"deploy.yaml healthcheck_path '{hc_path}' differs from '{prefix}/healthz' or '/healthz'")

    return errors, warnings


def _load_opt(flag: str) -> dict | None:
    if flag in sys.argv:
        idx = sys.argv.index(flag)
        if idx + 1 < len(sys.argv):
            with open(sys.argv[idx + 1], "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
    return None


def main() -> int:
    if len(sys.argv) < 2:
        print(
            "Usage: python validate_api_spec.py api-spec.yaml [--workflow workflow.yaml] [--database database.yaml] [--payment payment.yaml] [--deploy deploy.yaml]",
            file=sys.stderr,
        )
        return 1
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    errors, warnings = validate(
        spec,
        workflow=_load_opt("--workflow"),
        database=_load_opt("--database"),
        payment=_load_opt("--payment"),
        deploy=_load_opt("--deploy"),
    )
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    if not errors:
        print("OK: api-spec.yaml is valid.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
