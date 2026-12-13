# Payment record lifecycle

## States

| State | Terminal | Meaning |
|---|---|---|
| `created` | no | Attempt stored, gateway not yet called |
| `pending` | no | Gateway session open; customer redirected |
| `verifying` | no | Callback received; verify call in progress |
| `succeeded` | no* | Verified, amount matches. *Can still move to a refund state |
| `failed` | yes | Cancelled by customer, gateway failure, or verification failed |
| `expired` | yes | Attempt TTL passed with no callback and reconciliation found no payment |
| `refund_pending` | no | Refund requested, awaiting result |
| `refunded` | yes | Full or partial refund completed (record `refunded_amount_rial`) |
| `refund_failed` | no | Refund call failed; needs retry or manual action, alert the operator |

Rule: at most one attempt per booking reaches `succeeded` (enforce with a unique partial index or an equivalent check inside the same lock/transaction).

## Mapping to booking events (workflow.yaml)

| Payment outcome | Booking event | Booking effect |
|---|---|---|
| verified success while booking is `pending_payment` | `booking.payment_succeeded` | -> `confirmed` |
| customer cancelled / gateway failed | `booking.payment_failed` | stays `pending_payment`; retry allowed until attempts or TTL run out |
| hold TTL reached | `booking.expired` | slot released; later success follows `late_payment` |
| verified success but booking no longer `pending_payment` | none directly | `late_payment` rule: `reacquire_or_refund` or `refund` |
| booking cancelled inside refund policy | effect `refund_deposit` | payment -> `refund_pending` -> `refunded` |
| rejected under `pay_then_approve` | effect `refund_deposit` | same as above |

## Callback handling order (all gateways)

1. Look up the attempt by the gateway reference (unique). Unknown reference: log, return 404-style, never create state.
2. Take the lock for that attempt. If already `succeeded`/`refunded`/`failed`, return the stored outcome and stop (idempotent).
3. If the callback says the customer cancelled: mark `failed`, emit `booking.payment_failed`.
4. Otherwise mark `verifying`, call the gateway verify, compare verified amount with the stored amount.
5. Mismatch or verify failure: `failed`; if money was actually taken, refund and raise an operator alert.
6. Check the booking state, apply `late_payment` if it is no longer `pending_payment`.
7. Mark `succeeded`, emit `booking.payment_succeeded` exactly once, store the gateway's receipt/reference for the SMS.

## payment.yaml schema

```yaml
payment:
  method: deposit                   # deposit | full
  amount:
    rule: percent                   # fixed | percent | per_service
    value: 30                       # rial for fixed; 1-100 for percent; ignored for per_service
    stored_as: integer_rial
    gateway_unit: rial              # rial | toman  (conversion happens only in the adapter)
  gateway:
    provider: zarinpal              # catalog id
    kind: gateway                   # gateway | bnpl
    mode: sandbox                   # sandbox | production
    verify_server_side: true        # must be true
    callback_url: https://example.com/api/payments/callback
    merchant_id: ${PAYMENT_MERCHANT_ID}
    refund_mode: api                # api | manual
  attempts: {max: 3, ttl_minutes: 15}
  idempotency: {unique_on: [provider, gateway_ref], single_success_per_booking: true}
  late_payment: reacquire_or_refund # reacquire_or_refund | refund
  refund:
    before_cutoff: full             # full | partial | none
    after_cutoff: none
  reconciliation: {enabled: true, interval_minutes: 10, pending_older_than_minutes: 20}
assumptions: []
```
