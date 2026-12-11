# workflow.yaml schema

```yaml
workflow:
  project_id: "a1b2c3d4e5f6"        # optional; from Builder MCP
  domain: healthcare                 # domain id from the catalog
  archetype: B                       # A-E from domain-archetypes.md
  timezone: Asia/Tehran
  calendar: jalali                   # jalali | gregorian (display only; storage is UTC)
  week_start: saturday
  weekend: [friday]

policies:
  approval: auto                     # auto | manual
  payment: deposit                   # none | deposit | full
  order: null                        # approve_then_pay | pay_then_approve | null (only when approval=manual and payment!=none)
  capacity: {seats_per_slot: 1, waitlist: false}
  buffer_minutes: 10
  hold_ttl_minutes: {payment: 15, approval: 720}
  cancellation: {cutoff_hours: 12, deposit_refund_before_cutoff: true, deposit_refund_after_cutoff: false}
  reschedule: {allowed: true, cutoff_hours: 6}
  track_no_show: true
  reminders_hours_before: [24, 2]

states:                              # id, terminal, optional timeout_minutes
  - {id: pending_payment, timeout_minutes: 15}
  - {id: confirmed}
  - {id: completed, terminal: true}

initial_state: pending_payment

transitions:                         # from, to, event, optional effects, optional guard
  - {from: pending_payment, to: confirmed, event: booking.payment_succeeded,
     effects: [send_sms:confirmation, schedule_reminders, emit_webhook]}
  - {from: pending_payment, to: expired, event: booking.expired,
     guard: timeout, effects: [release_slot, emit_webhook]}

assumptions:                         # defaults chosen without asking the user
  - "Reminders at 24h and 2h"
```

## Field rules

- `states[].terminal: true` for states with no outgoing transitions; all others must have at least one.
- A state with `timeout_minutes` must have a transition with `guard: timeout`.
- `policies.order` is required when `approval: manual` and `payment` is not `none`, and must be null otherwise.
- `payment != none` requires a state `pending_payment`; `approval: manual` requires `pending_approval`.
- `events` use the names in state-machine.md. An unknown event name is a warning, not an error, so custom events are possible.
- `effects` entries are free strings but should come from the effect table in state-machine.md.
