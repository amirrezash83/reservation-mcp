# deploy.yaml schema

```yaml
deploy:
  project_id: "a1b2c3d4e5f6"         # optional; matches workflow.yaml
  environment: staging               # staging | production
  topology: docker_compose_vps       # managed_cloud | docker_compose_vps | existing_vps | embedded_app
  server_tier: small                 # small | medium | large (from estimator)

  human_approval:
    required: true                   # must always be true
    approved: false                  # flipped to true only after explicit user confirmation
    approved_by: null

  network:
    domain: "booking.example.ir"     # required when payments, Google OAuth, or webhooks are enabled
    bind_localhost_only: false       # true for existing_vps behind host reverse proxy
    proxy: caddy                     # caddy | nginx_certbot | managed | external
    tls:
      enabled: true
      email: "ops@example.ir"

  services:
    db:
      image: "postgres:16-alpine"
      healthcheck: "pg_isready -U postgres"
    redis:
      image: "redis:7-alpine"
      healthcheck: "redis-cli ping"
    migrate:
      command: "alembic upgrade head"
      run_before: [api, worker]
    api:
      port: 8000
      workers: 2
      healthcheck_path: "/healthz"
    worker:
      engine: arq                    # arq | celery
      concurrency: 2
    web:
      port: 3000
      healthcheck_path: "/"

  secrets:
    env_file: ".env"
    required_vars:
      - DB_PASSWORD
      - SECRET_KEY
      - APP_BASE_URL
      - KAVENEGAR_API_KEY
      - ZARINPAL_MERCHANT_ID

  backups:
    enabled: true
    schedule_cron: "0 3 * * *"       # 03:00 Asia/Tehran daily
    retention_days: 14
    target: local_volume             # local_volume | s3_compatible | managed_pitr

  verification:
    checks:
      - healthz_api
      - tls_certificate
      - booking_dry_run
      - callback_reachability

assumptions:
  - "Single VPS Docker Compose with Caddy automatic HTTPS"
  - "ARQ async worker chosen to fit the small 2GB RAM server tier"
  - "Initial deploy stays in staging/sandbox until smoke checks pass"
```

## Field rules

- `deploy.human_approval.required` must be `true`.
- `deploy.environment == production` requires `backups.enabled: true`.
- If `network.tls.enabled` is `true`, `network.domain` must be a valid non-localhost hostname.
- `deploy.secrets.required_vars` must include `DB_PASSWORD`, `SECRET_KEY`, and every `${ENV_VAR}` referenced in linked `sms.yaml`, `payment.yaml`, or `google.yaml`.
