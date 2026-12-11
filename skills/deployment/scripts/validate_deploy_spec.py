#!/usr/bin/env python3
"""Validate deploy.yaml, optionally cross-checking workflow.yaml, sms.yaml, payment.yaml, and google.yaml.

Usage:
  python validate_deploy_spec.py deploy.yaml [--workflow workflow.yaml] [--sms sms.yaml] [--payment payment.yaml] [--google google.yaml]
Exit code 0 = valid, 1 = errors.
"""
import re
import sys
import yaml

VALID_ENVS = {"staging", "production"}
VALID_TOPOLOGIES = {"managed_cloud", "docker_compose_vps", "existing_vps", "embedded_app"}
VALID_TIERS = {"small", "medium", "large"}
VALID_PROXIES = {"caddy", "nginx_certbot", "managed", "external"}
VALID_WORKERS = {"arq", "celery"}
VALID_BACKUP_TARGETS = {"local_volume", "s3_compatible", "managed_pitr"}
ENV_VAR_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
PLACEHOLDER_RE = re.compile(r"\$\{([A-Z][A-Z0-9_]*)\}")


def _extract_placeholders(obj) -> set[str]:
    found: set[str] = set()
    if isinstance(obj, str):
        found.update(PLACEHOLDER_RE.findall(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            found.update(_extract_placeholders(v))
    elif isinstance(obj, list):
        for item in obj:
            found.update(_extract_placeholders(item))
    return found


def validate(
    spec: dict,
    workflow: dict | None = None,
    sms: dict | None = None,
    payment: dict | None = None,
    google: dict | None = None,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    cfg = spec.get("deploy")
    if not isinstance(cfg, dict):
        return ["Root 'deploy' mapping is required"], []

    env = cfg.get("environment")
    if env not in VALID_ENVS:
        errors.append(f"deploy.environment must be one of {sorted(VALID_ENVS)}")

    topology = cfg.get("topology")
    if topology not in VALID_TOPOLOGIES:
        errors.append(f"deploy.topology must be one of {sorted(VALID_TOPOLOGIES)}")

    tier = cfg.get("server_tier")
    if tier not in VALID_TIERS:
        errors.append(f"deploy.server_tier must be one of {sorted(VALID_TIERS)}")

    approval = cfg.get("human_approval")
    if not isinstance(approval, dict) or approval.get("required") is not True:
        errors.append("deploy.human_approval.required must be explicitly true")

    net = cfg.get("network")
    domain = ""
    tls_enabled = False
    if not isinstance(net, dict):
        errors.append("deploy.network block is required")
    else:
        domain = str(net.get("domain") or "").strip()
        proxy = net.get("proxy")
        if proxy not in VALID_PROXIES:
            errors.append(f"deploy.network.proxy must be one of {sorted(VALID_PROXIES)}")
        tls = net.get("tls", {})
        tls_enabled = bool(isinstance(tls, dict) and tls.get("enabled"))
        if tls_enabled and (not domain or domain in ("localhost", "127.0.0.1")):
            errors.append("deploy.network.domain must be a public non-localhost hostname when TLS is enabled")
        if topology == "existing_vps" and not net.get("bind_localhost_only"):
            warnings.append("topology 'existing_vps' usually sets bind_localhost_only: true to avoid port conflicts")

    services = cfg.get("services")
    if not isinstance(services, dict):
        errors.append("deploy.services block is required")
    else:
        for req_svc in ("db", "redis", "migrate", "api", "worker", "web"):
            if req_svc not in services:
                errors.append(f"deploy.services.{req_svc} is required")
        worker = services.get("worker", {})
        if isinstance(worker, dict):
            engine = worker.get("engine")
            if engine not in VALID_WORKERS:
                errors.append(f"deploy.services.worker.engine must be one of {sorted(VALID_WORKERS)}")
            if tier == "small" and engine == "celery":
                warnings.append("server_tier 'small' (2GB RAM) with Celery may face memory pressure; consider 'arq'")

    secrets = cfg.get("secrets")
    req_vars: list[str] = []
    if not isinstance(secrets, dict):
        errors.append("deploy.secrets block is required")
    else:
        req_vars = secrets.get("required_vars") or []
        if not isinstance(req_vars, list) or not req_vars:
            errors.append("deploy.secrets.required_vars must be a non-empty list")
        else:
            for v in req_vars:
                if not isinstance(v, str) or not ENV_VAR_RE.match(v):
                    errors.append(f"Invalid env var name in required_vars: {v!r}")
            for base_var in ("DB_PASSWORD", "SECRET_KEY"):
                if base_var not in req_vars:
                    errors.append(f"deploy.secrets.required_vars must include '{base_var}'")

    backups = cfg.get("backups", {})
    if not isinstance(backups, dict) or not backups.get("enabled"):
        if env == "production":
            errors.append("deploy.backups.enabled must be true in production")
        else:
            warnings.append("deploy.backups.enabled is false; enable automated pg_dump before going live")
    else:
        if backups.get("target") not in VALID_BACKUP_TARGETS:
            errors.append(f"deploy.backups.target must be one of {sorted(VALID_BACKUP_TARGETS)}")
        if int(backups.get("retention_days", 0)) < 7:
            warnings.append("deploy.backups.retention_days is under 7 days")

    # Cross-check workflow & integration specs
    needs_public_https = False
    if isinstance(workflow, dict):
        pol = workflow.get("policies", {})
        if pol.get("payment") and pol.get("payment") != "none":
            needs_public_https = True
        if workflow.get("workflow", {}).get("domain") in ("healthcare", "telehealth", "financial_services"):
            if isinstance(backups, dict) and backups.get("enabled") and int(backups.get("retention_days", 0)) < 30:
                warnings.append("Sensitive domain (healthcare/telehealth/financial_services) should keep backups >= 30 days")

    expected_placeholders: set[str] = set()
    for linked in (sms, payment, google):
        if isinstance(linked, dict):
            expected_placeholders.update(_extract_placeholders(linked))

    if isinstance(payment, dict) and payment.get("payment", {}).get("enabled"):
        needs_public_https = True
    if isinstance(google, dict) and google.get("google", {}).get("enabled"):
        needs_public_https = True

    if needs_public_https and (not domain or not tls_enabled):
        errors.append("Online payments or Google OAuth require a public deploy.network.domain with tls.enabled: true")

    for ph in sorted(expected_placeholders):
        if ph not in req_vars:
            errors.append(f"Secret placeholder '${{{ph}}}' from integration spec is missing in deploy.secrets.required_vars")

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
            "Usage: python validate_deploy_spec.py deploy.yaml [--workflow workflow.yaml] [--sms sms.yaml] [--payment payment.yaml] [--google google.yaml]",
            file=sys.stderr,
        )
        return 1
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    errors, warnings = validate(
        spec,
        workflow=_load_opt("--workflow"),
        sms=_load_opt("--sms"),
        payment=_load_opt("--payment"),
        google=_load_opt("--google"),
    )
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    if not errors:
        print("OK: deploy.yaml is valid.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
