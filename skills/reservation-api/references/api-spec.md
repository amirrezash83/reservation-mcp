# api-spec.yaml schema

```yaml
api:
  project_id: "a1b2c3d4e5f6"         # optional; matches workflow.yaml
  framework: fastapi                 # fastapi
  prefix: "/api/v1"
  timezone: Asia/Tehran              # display/request localization timezone (storage is UTC)
  calendar: jalali                   # jalali | gregorian

  idempotency:
    header_name: "Idempotency-Key"
    ttl_hours: 24
    required_on_mutations: true

  endpoints:
    healthz: true
    booking_sessions: true
    availability: true
    create_reservation: true
    cancel_reservation: true
    reschedule_reservation: true
    payment_callback: true
    google_oauth_callback: false
    inbound_webhook: false

  security:
    customer_auth: none                # none | session_token | jwt
    admin_auth: jwt                    # jwt | api_key
    inbound_webhook_hmac: true

assumptions:
  - "FastAPI router served under /api/v1 with Idempotency-Key support"
  - "Timestamps stored in UTC and formatted in Asia/Tehran / Jalali for UI responses"
  - "Double-booking or invalid workflow transitions return HTTP 409 Conflict"
```

## Field rules

- `api.framework` must be `fastapi` and `api.prefix` must start with `/`.
- `api.idempotency.required_on_mutations` must be `true`.
- When cross-checked with `workflow.yaml`:
  - `workflow.payment != none` requires `api.endpoints.payment_callback: true`.
  - `workflow.reschedule.allowed == true` requires `api.endpoints.reschedule_reservation: true`.
  - `workflow.calendar` and `workflow.timezone` should match `api.calendar` and `api.timezone`.
- When cross-checked with `deploy.yaml`:
  - Enabled payment, Google OAuth, or inbound webhooks require matching callback routes under `api.prefix`.
