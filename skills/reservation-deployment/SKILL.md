---
name: reservation-deployment
title: "Reservation Deployment & Operations"
description: "Use this skill to design, validate, and execute the deployment of a generated reservation system: topology selection (managed cloud, single-VPS Docker Compose, existing VPS, or embedded integration), reverse proxy & TLS, secrets & environment generation (.env.example without hardcoded secrets), database backups & migrations, healthchecks, human-approval gating, and post-deploy verification checks. Produces a validated deploy.yaml cross-checked against workflow.yaml, sms.yaml, payment.yaml, and google.yaml, plus a reference deployment executor skeleton. Trigger on any request about deploying, hosting, Docker Compose, VPS setup, TLS/reverse proxy, secrets management, or when Reservation Builder MCP calls deploy_reservation_system or test_reservation_system, even if phrased as 'دیپلوی', 'استقرار', 'راه‌اندازی سرور', 'داکر' or 'deploy'."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "deployment", "docker", "vps", "tls", "secrets", "operations", "mcp"]
---

## Overview
This skill designs and validates the deployment and operational envelope of a reservation system: where and how the generated FastAPI backend, Celery/ARQ worker, PostgreSQL database, Redis queue, and Next.js frontend run. It outputs a validated `deploy.yaml` cross-checked against `workflow.yaml` and active integration specs (`sms.yaml`, `payment.yaml`, `google.yaml`), alongside a reference safe deployment executor skeleton.

## Problem Statement
Self-hosted and managed reservation deployments fail in predictable ways: secrets get written directly into `config.yaml` or `docker-compose.yml`, payment callbacks (`ZarinPal`, `Zibal`, `SnappPay`, `DigiPay`) and Google OAuth redirect URIs fail because TLS/domain routing is missing or still pointing to `localhost`, database migrations race against worker startup, containers run without healthchecks or restart policies, PostgreSQL has no automated backup schedule, and AI agents attempt destructive deploys or switch payment gateways from `sandbox` to `live` without explicit human approval.

## Key Concepts
- **Human-approval gate is non-negotiable**: generating `deploy.yaml`, `docker-compose.yml`, and `.env.example` is safe; executing `deploy_reservation_system`, mutating DNS/TLS, or flipping payment/SMS modes to `live` requires explicit `human_approved: true` confirmation.
- **Secrets stay in `.env`, never in specs**: `deploy.yaml` declares required secret variable names (`${DB_PASSWORD}`, `${KAVENEGAR_API_KEY}`, `${ZARINPAL_MERCHANT_ID}`, etc.) derived from active integrations, while `.env.example` provides placeholders with `chmod 600` guidance.
- **Topology matches user knowledge level**:
  - `non_technical` -> `managed_cloud` (PaaS / managed DB & Redis, automated TLS, zero SSH maintenance).
  - `developer` -> `docker_compose_vps` (single VPS, Docker Compose, Caddy/Nginx automatic HTTPS, guided runbook).
  - `system_expert` -> `custom_orchestrated` (existing VPS/Kubernetes, external managed PostgreSQL/Redis, custom reverse proxy, Prometheus/Sentry observability).
- **Public HTTPS is mandatory for callbacks**: whenever online payment (`payment != none`), Google Calendar OAuth, or external `n8n` webhooks are enabled, `domain` and `tls.enabled: true` are mandatory because payment gateways and Google OAuth reject plain HTTP or `localhost` callbacks.
- **Ordered startup & zero-downtime migrations**: `db` and `redis` must pass healthchecks before `migrate` (Alembic) runs to completion, and only then do `api`, `worker`, and `web` start.
- **Safe dry-run / sandbox first**: initial deployment defaults to `environment: staging` (or `sandbox` payment / `dry_run` SMS) until `test_reservation_system` passes synthetic booking, callback, and health checks.

## Implementation Guide
Reply in the user's language (usually Persian), keeping topology ids, service names, environment variable keys, and check ids in English `snake_case` / `UPPER_SNAKE_CASE`.

### Step 1: Collect inputs
Read `workflow.yaml`, `sms.yaml`, `payment.yaml`, `google.yaml`, and the `CostEstimate.server_spec` from Reservation Builder MCP (`tier`, `vcpu`, `ram_gb`, `disk_gb`) if present. Ask at most 3 focused questions only for missing operational decisions:

| Decision | Options | Effect on `deploy.yaml` |
|---|---|---|
| Deployment topology | `managed_cloud` / `docker_compose_vps` / `existing_vps` / `embedded_app` | Selects runtime artifacts, proxy setup, and runbook depth |
| Domain & TLS | domain name + auto TLS (`caddy` / `nginx_certbot` / `managed`) | Configures public callback URLs for payments, OAuth, and webhooks |
| Data persistence & backup | local volume + daily pg_dump / managed DB | Sets backup cron, retention days, and off-site target |
| Worker & queue engine | `arq` (lightweight async) / `celery` | Configures worker container command and Redis broker settings |
| Go-live mode | `sandbox_staging` first / `production_live` (requires approval) | Sets initial integration safety flags and post-deploy smoke checks |

Record every unasked choice in `assumptions`.

### Step 2: Derive topology & required secrets
Use `references/topologies.md` to size containers and reverse proxy defaults from `server_spec` (`small` 1vCPU/2GB, `medium` 2vCPU/4GB, `large` 4vCPU/8GB). Use `references/secrets-and-callbacks.md` to automatically compute:
- Every required `${ENV_VAR}` placeholder from enabled integrations (Database, Redis, SMS provider, Payment/BNPL provider, Google OAuth, Webhook HMAC secret).
- Exact public callback URLs (`https://{domain}/api/v1/payments/callback/{provider}`, `https://{domain}/api/v1/integrations/google/callback`, `https://{domain}/api/v1/webhooks/inbound`).

### Step 3: Write `deploy.yaml`
Follow `references/deploy-spec.md` (`assets/example-deploy.yaml` is a complete valid example). Ensure:
- `human_approval.required: true` is preserved.
- Every service (`db`, `redis`, `migrate`, `api`, `worker`, `web`, `proxy`) defines healthchecks and restart policies.
- If `payment`, `google_calendar`, or `webhooks` are enabled, `network.domain` is non-empty and `network.tls.enabled` is `true`.

### Step 4: Validate
Run:
```bash
python scripts/validate_deploy_spec.py deploy.yaml --workflow workflow.yaml
```
(Optionally pass `--sms sms.yaml --payment payment.yaml --google google.yaml` to cross-check all required secret placeholders and callback URLs.) Fix every error (`exit code 1`). Warnings flag operational risks (such as `small` 2GB RAM tier running heavy Celery workers without swap, or `backups.enabled: false` in production).

### Step 5: Present & Gate Execution
Summarize: chosen topology & server tier, domain & callback URLs to whitelist in ZarinPal/Zibal/SnappPay/Google Console, list of `.env` keys the user must fill in, and "Assumptions to confirm". Ask for explicit approval (`human_approved=True`) before calling `deploy_reservation_system`, then verify with `test_reservation_system` and `get_deployment_status`.

## When to Use This Skill
- Choosing hosting/deployment strategy (`managed_cloud` vs `docker_compose_vps` vs `existing_vps`) during Technical Discovery
- Generating and validating `deploy.yaml`, `docker-compose.yml`, `.env.example`, and reverse-proxy/TLS settings
- Running pre-deploy sanity checks, human-approval gates, and post-deploy health/callback verification

## When NOT to Use This Skill
- Designing booking states, timeouts, or domain policies (use `reservation-workflow-designer`)
- Choosing SMS templates or panel APIs (use `reservation-sms-gateway`)
- Designing customer booking steps or admin RBAC rules (use `booking-wizard-ui` or `reservation-admin-panel`)

## Related Skills
- `reservation-workflow-designer`: supplies `workflow.yaml` (payment/approval policies that dictate callback and worker needs).
- `reservation-sms-gateway`, `payment`, `reservation-google-integration`: supply active provider blocks whose `${ENV_VAR}` secrets and callback URLs must be wired into `deploy.yaml`.
- `reservation-admin-panel`: defines audit log retention and admin routes served behind the reverse proxy.

## Implementation Resources
- Deployment topologies and resource sizing: [topologies.md](references/topologies.md)
- Secrets matrix, callback URLs, and backup rules: [secrets-and-callbacks.md](references/secrets-and-callbacks.md)
- Schema and validation rules: [deploy-spec.md](references/deploy-spec.md)
- Complete example config: [example-deploy.yaml](assets/example-deploy.yaml)
- Reference deployment & healthcheck executor skeleton: [deploy_executor.py](assets/deploy_executor.py)
- Spec validator: [validate_deploy_spec.py](scripts/validate_deploy_spec.py)

## Metrics & Success Criteria
- `validate_deploy_spec.py` exits with `0` errors across `deploy.yaml` and linked integration specs
- Zero hardcoded secrets in `deploy.yaml`, `config.yaml`, or `docker-compose.yml`
- Every active callback-based integration (IPG/BNPL, Google OAuth, inbound webhooks) has a valid HTTPS URL and healthcheck route
- `deploy_reservation_system` refuses execution unless `human_approved` is explicitly `true`
