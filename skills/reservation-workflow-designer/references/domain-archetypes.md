# Domain archetypes and defaults

Domain ids match `get_feature_catalog`. Defaults are starting points; state them as assumptions and let the user override.

## A. One-to-one professional meeting
Domains: `sales`, `customer_support`, `higher_education`, `human_resources`, `c_suite`, `professional_services`, `law`, `financial_services`, `software`

- Duration 30-60 min, buffer 5-15 min, capacity 1.
- Approval: auto for sales/support/HR; manual for c_suite, law, financial_services (conflict/qualification checks).
- Deposit: none, except paid consultations in law/financial_services (`approve_then_pay`).
- Reminders: 24h + 1h. Reschedule allowed. Cancellation cutoff 4-24h.
- Extras: booking form (topic, links), video link generation.

## B. Clinical
Domains: `healthcare`, `telehealth`

- Duration by service type (15-60 min), buffer for cleaning/notes, capacity 1 per practitioner.
- Approval: auto for follow-ups; manual for first visits when triage is needed.
- Deposit: optional, mainly to reduce no-shows (`pay_then_approve` is rarely right here; prefer auto-approve + deposit).
- Reminders: 24h + 2h; add a day-before confirmation for no-show-prone clinics.
- Track `no_show`. Intake form before the visit. Telehealth adds a video link released shortly before start, not at booking.
- Privacy: webhook payloads carry ids only; no diagnosis or reason text in SMS.

## C. Capacity / group sessions
Domains: `marketing`, `tutoring`, `fitness`, `travel`

- Capacity N seats, `waitlisted` state with `promote_waitlist`.
- Recurring sessions; packages (N sessions) for tutoring/fitness are a later layer: model each session as its own booking and link them with `package_id`.
- Deposit/full payment common for travel and paid webinars; hold TTL matters because seats are contested.
- Cancellation cutoff tied to seat resale (e.g. 12-24h); promotion window for waitlist (e.g. 30 min to accept).

## D. Multi-party / pipeline scheduling
Domains: `talent_acquisition`, `hiring_marketplace`

- Several attendees (candidate, interviewers, platform); a booking is valid only if all required attendees are free (collective event).
- Multi-stage: each stage is its own booking, linked by `pipeline_id`; a later stage may be bookable only after the earlier one is `completed`.
- Approval usually auto; no payment. Reschedule is frequent: make it first-class.
- Smart routing and round-robin are `later` in MVP: leave an `assignment: manual` field and a hook.

## E. On-site / resource-based services
Domains: `beauty_wellness`, `real_estate`, `home_auto_services`

- Resource = staff, room or technician; duration varies by selected service; buffer includes travel/cleanup (add travel buffer for on-site visits).
- Address or location captured in the form; for on-site visits the host confirms (`manual` approval) because routing feasibility matters.
- Deposit common for beauty/auto inspections; none for property viewings.
- Reminders: 24h + 2h; add "technician on the way" notification as a later enhancement.
- Track `no_show` (no-show wastes a travel trip).
