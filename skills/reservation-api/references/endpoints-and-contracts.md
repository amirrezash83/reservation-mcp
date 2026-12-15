# Endpoints, Schemas & Workflow Mapping

Default prefix: `/api/v1` (configurable in `api-spec.yaml`).

## Core Endpoints

| Method & Path | Purpose | Key inputs | Primary response / workflow effect |
|---|---|---|---|
| `GET /healthz` | Liveness & DB/Redis readiness probe | None | `200 OK` (`{"status": "ok"}`) for `deploy.yaml` healthchecks |
| `POST /booking-sessions` | Track customer wizard step & session | `session_id`, `business_id`, `category_id?`, `service_id?`, `current_step` | `200 OK` session state acknowledgment |
| `GET /availability` | Compute open slots or session seats | `business_id`, `service_id`, `date` (Jalali or ISO), `resource_id?` | Available slots/seats respecting buffers, exceptions, and `seats_per_slot` |
| `POST /reservations` | Create booking & hold slot if pending | `session_id`, `business_id`, `service_id`, `service_price`, `date?`, `time?`, `question_answers[]`, `payment_method`, customer info | `201 Created` (`{"reservation": ...}`); initial state per `workflow.yaml` |
| `POST /reservations/{id}/cancel` | Cancel booking & apply cutoff/refund policy | `cancelled_by` (`customer | host | system`), `reason?` | `200 OK` (`status: "cancelled"`); releases slot, checks `cutoff_hours` & `refund_deposit` |
| `POST /reservations/{id}/reschedule` | Create linked booking for a new slot | `new_date`, `new_time` | `201 Created` new booking (`rescheduled_from_id`); old booking becomes `rescheduled` when confirmed |

## Integration & Callback Endpoints

| Method & Path | Purpose | Security & Idempotency |
|---|---|---|
| `POST /payments/callback/{provider}` (also supports `GET` redirect callback per gateway) | Verify IPG/BNPL callback (`zarinpal`, `zibal`, `snapppay`, `digipay`) | Row lock on `payment_transactions`; idempotent `200 OK` if already verified |
| `GET /integrations/google/callback` | Complete host Google Calendar OAuth consent | Validates `state` nonce & exchanges auth code for refresh token |
| `POST /webhooks/inbound` | Receive external automation actions (`n8n`, CRM) | Verifies `X-Signature-HMAC` timestamp/signature + `Idempotency-Key` |

## Initial State Resolution Rules (`state-machine.md`)

Given `service_price > 0` and `payment_method != "none"`:
1. `approval == auto` and not paid -> `confirmed` (no hold TTL).
2. `approval == manual` and not paid -> `pending_approval` (`hold_expires_at_utc = now + hold_ttl_minutes.approval`).
3. `approval == auto` and paid -> `pending_payment` (`hold_expires_at_utc = now + hold_ttl_minutes.payment`) + `payment_redirect_url`.
4. `approval == manual` and paid:
   - `order == approve_then_pay` -> `pending_approval` first; payment link/step unlocks after approval.
   - `order == pay_then_approve` -> `pending_payment` first; moves to `pending_approval` after payment verification (and refunds if rejected).
