#!/usr/bin/env python3
"""Validate database.yaml, optionally cross-checking workflow.yaml, payment.yaml, sms.yaml, google.yaml, and admin-panel.yaml.

Usage:
  python validate_database_spec.py database.yaml [--workflow workflow.yaml] [--payment payment.yaml] [--sms sms.yaml] [--google google.yaml] [--admin admin-panel.yaml]
Exit code 0 = valid, 1 = errors.
"""
import sys
import yaml

VALID_ENGINES = {"postgresql"}
VALID_ORMS = {"sqlalchemy_async", "sqlalchemy_sync"}
VALID_TENANCIES = {"single_tenant", "multi_tenant"}
VALID_STRATEGIES = {"gist_exclusion", "row_lock_counter", "hybrid"}

REQUIRED_CORE_TABLES = {
    "categories",
    "services",
    "service_questions",
    "resources",
    "availability_rules",
    "availability_exceptions",
    "customers",
    "bookings",
    "booking_state_history",
    "outbox_events",
}


def validate(
    spec: dict,
    workflow: dict | None = None,
    payment: dict | None = None,
    sms: dict | None = None,
    google: dict | None = None,
    admin: dict | None = None,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    cfg = spec.get("database")
    if not isinstance(cfg, dict):
        return ["Root 'database' mapping is required"], []

    if cfg.get("engine") not in VALID_ENGINES:
        errors.append(f"database.engine must be one of {sorted(VALID_ENGINES)}")

    if cfg.get("orm") not in VALID_ORMS:
        errors.append(f"database.orm must be one of {sorted(VALID_ORMS)}")

    tenancy = cfg.get("tenancy")
    if tenancy not in VALID_TENANCIES:
        errors.append(f"database.tenancy must be one of {sorted(VALID_TENANCIES)}")

    if cfg.get("timezone_storage") != "UTC":
        errors.append("database.timezone_storage must be 'UTC' (display conversion happens at API/UI boundary)")

    mig = cfg.get("migrations", {})
    if not isinstance(mig, dict) or mig.get("tool") != "alembic":
        errors.append("database.migrations.tool must be 'alembic'")

    extensions = set(cfg.get("extensions") or [])
    conc = cfg.get("concurrency")
    strategy = None
    if not isinstance(conc, dict):
        errors.append("database.concurrency block is required")
    else:
        strategy = conc.get("strategy")
        if strategy not in VALID_STRATEGIES:
            errors.append(f"database.concurrency.strategy must be one of {sorted(VALID_STRATEGIES)}")
        if strategy in ("gist_exclusion", "hybrid") and "btree_gist" not in extensions:
            errors.append("database.extensions must include 'btree_gist' when concurrency.strategy uses gist_exclusion")

    tables = cfg.get("tables")
    core_tables: set[str] = set()
    cond_tables: set[str] = set()
    if not isinstance(tables, dict):
        errors.append("database.tables block is required")
    else:
        core_tables = set(tables.get("core") or [])
        cond_tables = set(tables.get("conditional") or [])
        missing_core = sorted(REQUIRED_CORE_TABLES - core_tables)
        if missing_core:
            errors.append(f"database.tables.core is missing required tables: {missing_core}")
        if tenancy == "multi_tenant" and "businesses" not in core_tables:
            errors.append("database.tenancy is 'multi_tenant', so 'businesses' must be in database.tables.core")
        if strategy in ("row_lock_counter", "hybrid") and "session_slots" not in cond_tables:
            errors.append("concurrency.strategy uses 'row_lock_counter', so 'session_slots' must be in tables.conditional")

    all_tables = core_tables | cond_tables

    outbox = cfg.get("outbox", {})
    if not isinstance(outbox, dict) or not outbox.get("enabled"):
        warnings.append("database.outbox.enabled is false; SMS, calendar sync, and webhooks risk message loss on crash")
    elif not outbox.get("dedupe_key_unique"):
        errors.append("database.outbox.dedupe_key_unique must be true to prevent duplicate side effects")

    privacy = cfg.get("privacy", {})
    if isinstance(privacy, dict) and privacy.get("append_only_audit_log") and "audit_logs" not in all_tables:
        warnings.append("privacy.append_only_audit_log is true, but 'audit_logs' table is not listed")

    indexes = set(cfg.get("indexes") or [])
    if "ix_bookings_hold_expiry" not in indexes:
        warnings.append("Missing 'ix_bookings_hold_expiry' partial index; TTL expiration sweeper may scan full bookings table")

    db_states = set(cfg.get("booking_states") or [])
    if not db_states:
        errors.append("database.booking_states must list valid booking state enums")

    # Cross-check against workflow.yaml
    if isinstance(workflow, dict):
        wf = workflow.get("workflow", {})
        pol = workflow.get("policies", {})
        wf_states = {s["id"] for s in workflow.get("states", []) if isinstance(s, dict) and "id" in s}

        if wf_states and db_states != wf_states:
            missing_in_db = sorted(wf_states - db_states)
            extra_in_db = sorted(db_states - wf_states)
            if missing_in_db:
                errors.append(f"database.booking_states is missing workflow states: {missing_in_db}")
            if extra_in_db:
                warnings.append(f"database.booking_states has states not present in workflow.yaml: {extra_in_db}")

        if pol.get("payment") and pol.get("payment") != "none" and "payment_transactions" not in cond_tables:
            errors.append("workflow policies.payment != 'none', so 'payment_transactions' must be in tables.conditional")

        cap = pol.get("capacity", {})
        if isinstance(cap, dict):
            seats = int(cap.get("seats_per_slot", 1))
            waitlist = bool(cap.get("waitlist", False))
            if (seats > 1 or waitlist) and "session_slots" not in cond_tables:
                errors.append("workflow capacity > 1 or waitlist enabled requires 'session_slots' in tables.conditional")
            if seats > 1 and strategy == "gist_exclusion":
                errors.append("workflow seats_per_slot > 1 cannot use pure 'gist_exclusion'; use 'row_lock_counter' or 'hybrid'")

        if wf.get("domain") in ("healthcare", "telehealth", "financial_services"):
            if not (isinstance(privacy, dict) and privacy.get("encrypt_sensitive_columns")):
                warnings.append("Sensitive domain (healthcare/telehealth/financial_services) should enable privacy.encrypt_sensitive_columns")

    # Cross-check integration specs
    if isinstance(payment, dict) and payment.get("payment", {}).get("enabled") and "payment_transactions" not in cond_tables:
        errors.append("payment.yaml is enabled, so 'payment_transactions' must be in database.tables.conditional")

    if isinstance(google, dict) and google.get("google", {}).get("enabled"):
        for req_g in ("oauth_tokens", "calendar_sync_links"):
            if req_g not in cond_tables:
                errors.append(f"google.yaml is enabled, so '{req_g}' must be in database.tables.conditional")

    if isinstance(admin, dict) and admin.get("admin_panel"):
        for req_a in ("operators", "audit_logs"):
            if req_a not in cond_tables:
                errors.append(f"admin-panel.yaml is configured, so '{req_a}' must be in database.tables.conditional")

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
            "Usage: python validate_database_spec.py database.yaml [--workflow workflow.yaml] [--payment payment.yaml] [--sms sms.yaml] [--google google.yaml] [--admin admin-panel.yaml]",
            file=sys.stderr,
        )
        return 1
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    errors, warnings = validate(
        spec,
        workflow=_load_opt("--workflow"),
        payment=_load_opt("--payment"),
        sms=_load_opt("--sms"),
        google=_load_opt("--google"),
        admin=_load_opt("--admin"),
    )
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    if not errors:
        print("OK: database.yaml is valid.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
