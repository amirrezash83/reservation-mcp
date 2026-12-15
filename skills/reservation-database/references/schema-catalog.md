# Core & Conditional Table Catalog

All tables use `uuid` primary keys (`gen_random_uuid()`), `created_at_utc` (`timestamptz`), and `updated_at_utc` (`timestamptz`). When `tenancy == multi_tenant`, every tenant-owned table includes `business_id` (`uuid NOT NULL REFERENCES businesses(id)`).

## 1. Core Tables (Always Included)

### `categories` & `services` & `service_questions`
Aligned directly with `BookingApp` (`ServiceConfig` and `ServiceQuestion`):
- `categories`: `id`, `business_id`, `name`, `slug`, `sort_order`, `is_active`.
- `services`: `id`, `business_id`, `category_id` (nullable), `name`, `description`, `price_irr` (`bigint`, `0` for free), `duration_minutes` (`int`), `buffer_before_minutes` (`int`), `buffer_after_minutes` (`int`), `seats_per_slot` (`int`, default `1`), `fixed_date_time` (`bool`), `fixed_dates` (`jsonb`), `fixed_time` (`varchar(10)`), `is_active` (`bool`).
- `service_questions`: `id`, `service_id`, `sort_order`, `text`, `type` (`text | textarea | options | select | photo | file | date | time | location`), `options` (`jsonb`), `is_required` (`bool`).

### `resources`, `availability_rules` & `availability_exceptions`
Supports Archetypes `A`–`E` (practitioners, consultants, rooms, technicians, vehicles):
- `resources`: `id`, `business_id`, `name`, `kind` (`staff | room | equipment | vehicle`), `timezone` (default `'Asia/Tehran'`), `is_active` (`bool`).
- `resource_services`: `resource_id`, `service_id` (many-to-many mapping).
- `availability_rules`: `id`, `resource_id`, `day_of_week` (`0..6`, Saturday=0 option or ISO weekday), `start_local_time` (`time`), `end_local_time` (`time`), `valid_from` (`date`, nullable), `valid_until` (`date`, nullable).
- `availability_exceptions`: `id`, `resource_id`, `start_at_utc` (`timestamptz`), `end_at_utc` (`timestamptz`), `kind` (`time_off | holiday | extra_shift`), `reason`.

### `customers` & `bookings`
- `customers`: `id`, `business_id`, `full_name`, `phone_e164` (`varchar(16)`, validated `^+989\d{9}$`), `email` (nullable), `national_id_encrypted` (nullable), `no_show_count` (`int`, default `0`). Unique on `(business_id, phone_e164)`.
- `bookings`:
  - `id` (`uuid`), `booking_code` (`varchar(12)`, unique human-friendly reference e.g. `RB-849201`), `business_id`, `service_id`, `resource_id` (nullable until assigned in Archetype `D`), `customer_id`.
  - `session_slot_id` (`uuid`, nullable; used when `seats_per_slot > 1`).
  - `state` (`varchar(32)` — exact enum from `workflow.yaml` `states[].id`).
  - `start_at_utc` (`timestamptz`), `end_at_utc` (`timestamptz`), `hold_expires_at_utc` (`timestamptz`, nullable).
  - `seats_reserved` (`int`, default `1`), `waitlist_position` (`int`, nullable).
  - `total_price_irr` (`bigint`), `deposit_amount_irr` (`bigint`), `payment_status` (`not_required | pending | deposit_paid | paid | refunded`).
  - `question_answers` (`jsonb` — stores `[{ "question": "...", "answer": "..." }]`).
  - `rescheduled_from_id` (`uuid`, nullable self-FK to `bookings(id)`).
  - `package_id` (`uuid`, nullable) & `pipeline_id` (`uuid`, nullable) for Archetypes `C` and `D`.
  - `cancelled_by` (`customer | host | system`, nullable), `cancel_reason` (`text`, nullable).

### `booking_state_history` & `outbox_events`
- `booking_state_history`: `id`, `booking_id`, `from_state` (nullable), `to_state`, `event`, `actor_type` (`customer | operator | system | gateway`), `actor_id` (nullable), `reason` (nullable), `occurred_at_utc` (`timestamptz`).
- `outbox_events`: `id`, `dedupe_key` (`varchar(160)`, `UNIQUE`), `booking_id` (nullable), `event_type` (`booking.confirmed`, `send_sms:confirmation`, etc.), `payload` (`jsonb`), `status` (`pending | processing | sent | failed | stale`), `attempts` (`int`, default `0`), `next_attempt_at_utc` (`timestamptz`), `expire_after_utc` (`timestamptz`, nullable), `last_error` (`text`, nullable).

## 2. Conditional Tables

| Feature / Spec trigger | Tables added | Key columns |
|---|---|---|
| `seats_per_slot > 1` or Archetype `C` | `session_slots` | `id`, `business_id`, `service_id`, `resource_id`, `start_at_utc`, `end_at_utc`, `capacity`, `booked_seats`, `waitlist_count` |
| `payment != none` (`payment.yaml`) | `payment_transactions` | `id`, `booking_id`, `provider` (`zarinpal | zibal | snapppay | digipay`), `kind` (`deposit | full | refund`), `amount_irr`, `authority`, `track_id`, `status` (`initiated | verified | failed | refunded`), `raw_callback` (`jsonb`) |
| `google_calendar == true` (`google.yaml`) | `oauth_tokens`, `calendar_sync_links` | `resource_id`, `encrypted_refresh_token`, `calendar_id`, `google_event_id`, `sync_status` |
| `webhooks.enabled == true` | `webhook_endpoints`, `webhook_deliveries` | `url`, `hmac_secret_ref`, `subscribed_events` (`jsonb`), `response_status`, `attempt_count` |
| `admin_panel` enabled | `operators`, `audit_logs` | `operators(id, business_id, role, email, password_hash, is_active)`; `audit_logs(id, actor_id, actor_role, event, booking_id, from_state, to_state, reason, meta, occurred_at_utc)` |
