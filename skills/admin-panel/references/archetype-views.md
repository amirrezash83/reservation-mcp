# Archetype Workspace & View Defaults

Map `workflow.archetype` (`A`–`E`) to default admin panel views, KPIs, and booking drawer sections.

## A. One-to-one professional meeting
Domains: `sales`, `customer_support`, `higher_education`, `human_resources`, `c_suite`, `professional_services`, `law`, `financial_services`, `software`
- **Primary view**: `calendar` (day/week practitioner grid) + secondary `table` (upcoming & past calls).
- **Top KPIs**: `today_bookings`, `pending_approval_count` (if manual), `cancellation_rate`, `no_show_rate`.
- **Drawer highlights**: intake topic/links, meeting URL status, reschedule (`rescheduled_from` link), internal notes.
- **Quick actions**: `approve`, `reject`, `reschedule`, `cancel`, `complete`, `mark_no_show`.

## B. Clinical
Domains: `healthcare`, `telehealth`
- **Primary view**: `calendar` (per-doctor column view) + `arrival_queue` (today's check-in board).
- **Top KPIs**: `today_patients`, `checked_in_count`, `no_show_rate`, `unpaid_deposits`.
- **Drawer highlights**: patient demographics, intake answers (masked for `receptionist`), telehealth link readiness, visit history.
- **Privacy rule**: never display diagnosis/reason in list columns or browser notifications; require `pii.reveal_audited` in the drawer.

## C. Capacity / group sessions
Domains: `marketing`, `tutoring`, `fitness`, `travel`
- **Primary view**: `session_roster` (sessions list with `booked_seats / seats_per_slot` progress bar) + `calendar`.
- **Top KPIs**: `seat_occupancy_percent`, `waitlist_count`, `today_sessions`, `revenue_collected`.
- **Drawer highlights**: attendee roster, waitlist queue with `promote_waitlist` button, `package_id` session series progress.

## D. Multi-party / pipeline scheduling
Domains: `talent_acquisition`, `hiring_marketplace`
- **Primary view**: `pipeline_board` (stages grouped by `pipeline_id`) + `calendar` (interviewer availability).
- **Top KPIs**: `active_pipelines`, `awaiting_scheduling`, `reschedule_count`, `stage_completion_rate`.
- **Drawer highlights**: panel attendees status, `pipeline_id` stage timeline, fast `reschedule` trigger.

## E. On-site / resource-based services
Domains: `beauty_wellness`, `real_estate`, `home_auto_services`
- **Primary view**: `resource_timeline` (horizontal lanes per staff/room/technician) + `dispatch_list` (for on-site addresses).
- **Top KPIs**: `resource_utilization`, `pending_approval_count`, `deposit_collected`, `no_show_rate`.
- **Drawer highlights**: assigned resource/staff, customer location/address (`location` question), travel/cleanup buffer indicator.
