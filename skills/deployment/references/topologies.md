# Deployment Topologies & Resource Sizing

## Supported Topologies

| Topology id | Best for (`knowledge_level`) | Runtime layout | TLS & Reverse Proxy | Maintenance model |
|---|---|---|---|---|
| `managed_cloud` | `non_technical` | Managed PaaS containers + managed PostgreSQL & Redis | Platform-managed automatic TLS | Zero-SSH; provider handles OS/DB patching |
| `docker_compose_vps` | `developer` | Single Linux VPS (Ubuntu 22.04/24.04) running `docker compose` | `caddy` (default, zero-config Let's Encrypt) or `nginx_certbot` | Guided CLI updates + automated `pg_dump` cron |
| `existing_vps` | `developer` / `system_expert` | Co-located on user's existing VPS alongside other services | Existing host Nginx/Traefik proxying to internal ports (`127.0.0.1:8000`, `127.0.0.1:3000`) | User manages host proxy; Compose binds localhost only |
| `embedded_app` | `developer` / `system_expert` | API + Worker containers deployed into an existing stack; frontend embedded via widget/iframe | Inherited from host application | Integrated into user's CI/CD |

## Server Tier Sizing (from `estimator.py`)

| Tier | Monthly bookings | Specs | Container memory budget guidance |
|---|---|---|---|
| `small` | <= 500 | 1 vCPU, 2 GB RAM, 20 GB disk | Prefer `arq` worker over `celery`; cap Postgres `shared_buffers=256MB`; enable 2 GB swap on VPS |
| `medium` | <= 5,000 | 2 vCPU, 4 GB RAM, 40 GB disk | `api` (1 GB), `worker` (768 MB), `web` (512 MB), `db` (1 GB), `redis` (256 MB) |
| `large` | > 5,000 | 4 vCPU, 8 GB RAM, 80 GB disk | Multiple `api`/`worker` replicas; consider external managed PostgreSQL with PITR |

## Startup & Dependency Ordering

1. `db` (`postgres:16-alpine`) + `redis` (`redis:7-alpine`) start with `service_healthy` checks (`pg_isready`, `redis-cli ping`).
2. `migrate` (one-shot container running `alembic upgrade head`) runs after `db` is healthy and exits `0`.
3. `api` (FastAPI/Uvicorn) and `worker` (ARQ/Celery) start after `migrate` completes (`service_completed_successfully`) and `redis` is healthy.
4. `web` (Next.js) starts after `api` passes `/healthz`.
5. `proxy` (Caddy/Nginx) routes `/` -> `web:3000` and `/api/*` -> `api:8000` over HTTPS.
