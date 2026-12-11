# Base booking lifecycle

## States

| State | Terminal | Meaning | Needs timeout |
|---|---|---|---|
| `pending_approval` | no | Slot held, waiting for host decision | yes -> `expired` |
| `pending_payment` | no | Slot held, waiting for deposit/payment | yes -> `expired` |
| `waitlisted` | no | No seat free; promoted when a seat opens | optional |
| `confirmed` | no | Slot is the customer's; reminders armed | no (ends at start time) |
| `completed` | yes | Appointment happened | - |
| `cancelled` | yes | Cancelled by customer or host (record `cancelled_by`) | - |
| `rejected` | yes | Host declined | - |
| `expired` | yes | Hold timed out; slot released | - |
| `no_show` | yes | Customer absent, marked by host | - |
| `rescheduled` | yes | Replaced by a new linked booking | - |

The initial state depends on the decisions:

| Approval | Payment | Order | Initial state | Path to `confirmed` |
|---|---|---|---|---|
| auto | none | - | `confirmed` | direct |
| auto | deposit | - | `pending_payment` | payment_succeeded |
| manual | none | - | `pending_approval` | approved |
| manual | deposit | approve_then_pay | `pending_approval` | approved -> `pending_payment` -> payment_succeeded |
| manual | deposit | pay_then_approve | `pending_payment` | payment_succeeded -> `pending_approval` -> approved |

## Events (stable names)

`booking.created`, `booking.pending_approval`, `booking.approved`, `booking.rejected`,
`booking.payment_pending`, `booking.payment_succeeded`, `booking.payment_failed`,
`booking.confirmed`, `booking.cancelled`, `booking.rescheduled`, `booking.expired`,
`booking.reminder_due`, `booking.completed`, `booking.no_show`, `booking.waitlist_promoted`.

Webhook payload minimum: `event`, `booking_id`, `project_id`, `occurred_at` (UTC ISO), `state`, `previous_state`, `customer` (id only unless the business opts in to PII), `slot` (start/end UTC), `idempotency_key`.

## Side effects per transition (attach as `effects`)

| Effect | Typical trigger |
|---|---|
| `hold_slot` / `release_slot` | entering a pending state / leaving it for cancelled, rejected, expired |
| `send_sms:<template>` | confirmed, cancelled, rejected, reminder_due |
| `schedule_reminders` / `cancel_reminders` | entering / leaving `confirmed` |
| `refund_deposit` | cancelled inside policy, rejected under `pay_then_approve` |
| `emit_webhook` | every transition |
| `promote_waitlist` | seat released |
| `notify_host` | pending_approval, cancelled by customer |

## Reschedule

Customer picks a new slot -> create a new booking (normal flow, may skip payment if the deposit is transferred) with `rescheduled_from = old_id` -> on the new one reaching `confirmed`, move the old one to `rescheduled` and release its slot. If the new booking fails, the old one stays `confirmed`.
