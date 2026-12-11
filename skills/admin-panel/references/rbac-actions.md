# RBAC & State-Bound Action Matrix

## Standard Roles

| Role id | Intended user | Default data scope | Typical capabilities |
|---|---|---|---|
| `owner` | Business founder / clinic director | `all` | Full access: settings, billing/refunds, staff roles, overrides, audit logs, unmasked PII |
| `admin` | Operations manager | `all` | Manage bookings, staff schedules, services, refunds, manual overrides, view audit logs |
| `receptionist` | Front desk / call center | `all` (or `assigned_branch`) | Create manual bookings, approve/reject, check-in, reschedule, cancel; masked clinical PII |
| `staff` | Doctor, stylist, consultant, teacher | `own` | View own calendar/roster, complete/no-show own sessions, manage own availability/time-off |

## Action-to-Workflow Mapping

Every admin action must map to a transition in `workflow.yaml`:

| Action id | Allowed `from_states` | `target_event` | Required workflow condition | Side-effect warnings |
|---|---|---|---|---|
| `approve` | `[pending_approval]` | `booking.approved` | `policies.approval == manual` | Triggers `payment_request` SMS if `approve_then_pay` |
| `reject` | `[pending_approval]` | `booking.rejected` | `policies.approval == manual` | If `order == pay_then_approve`, must trigger `refund_deposit` |
| `cancel` | `[pending_approval, pending_payment, confirmed, waitlisted]` | `booking.cancelled` | Always allowed | Checks `cancellation.cutoff_hours` for `refund_deposit` |
| `reschedule` | `[confirmed]` | `booking.rescheduled` | `policies.reschedule.allowed == true` | Creates linked booking (`rescheduled_from`), releases old slot |
| `complete` | `[confirmed]` | `booking.completed` | Always allowed | Marks session delivered (also settles BNPL if applicable) |
| `mark_no_show` | `[confirmed]` | `booking.no_show` | `policies.track_no_show == true` | Only allowed after slot start time |
| `promote_waitlist` | `[waitlisted]` | `booking.waitlist_promoted` | `policies.capacity.waitlist == true` | Requires available seat (`booked < seats_per_slot`) |
| `manual_book` | `[]` (creates booking) | `booking.created` | Always allowed | Enters `confirmed` or `pending_payment` per workflow rules |

## Non-State Operational Permissions

- `availability.manage_all` / `availability.manage_own`: edit working hours, breaks, and `out_of_office` blocks.
- `booking.override_capacity`: bypass seat/buffer limits on `manual_book` (restricted to `owner`, `admin`; always logged).
- `payment.mark_paid_offline`: record cash/POS deposit at desk (`owner`, `admin`, `receptionist`).
- `payment.refund`: trigger gateway/manual refund (`owner`, `admin` only).
- `pii.view_unmasked` / `pii.reveal_audited`: view sensitive intake fields (`diagnosis`, `reason`, `national_id`).
- `audit_log.read`: view immutable activity trail (`owner`, `admin`).
