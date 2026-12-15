---
name: reservation-database
title: "Reservation Database & Storage Architect"
description: "Use this skill to design, validate, and scaffold the PostgreSQL relational schema, SQLAlchemy/Alembic models, concurrency & slot-capacity locking, transactional outbox, payment idempotency records, and immutable audit logs for a reservation system. Produces a validated database.yaml cross-checked against workflow.yaml, payment.yaml, sms.yaml, google.yaml, and admin-panel.yaml, plus reference SQLAlchemy models and Alembic migration skeletons. Trigger on any request about database design, PostgreSQL schema, SQLAlchemy models, Alembic migrations, slot locking, double-booking prevention, or outbox tables during Reservation Builder MCP discovery and generation, even if phrased as 'دیتابیس', 'پایگاه داده', 'جداول رزرو', 'جلوگیری از رزرو هم‌زمان' or 'database schema'."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "database", "postgresql", "sqlalchemy", "alembic", "concurrency", "outbox", "schema"]
---

## Overview
This skill designs and validates the persistent storage layer of a reservation system on PostgreSQL (`16+`) with SQLAlchemy (`2.0+` async) and Alembic migrations. It turns domain archetypes (`A`–`E`), state-machine transitions (`workflow.yaml`), payment/BNPL lifecycles (`payment.yaml`), SMS/Google/Webhook outbox delivery, dynamic intake questions (`ServiceQuestion`), and RBAC audit trails (`admin-panel.yaml`) into a validated `database.yaml` and runnable model/migration skeletons.

## Problem Statement
Reservation databases fail in predictable ways when designed as simple CRUD tables: two concurrent requests book the last seat at the exact same millisecond (race conditions), abandoned `pending_payment` or `pending_approval` holds never release capacity, repeated gateway callbacks credit the same booking twice, rescheduling overwrites history instead of linking `rescheduled_from`, local Tehran timestamps mix with UTC in queries, outbox messages get lost when the API crashes right after committing a booking, and clinical/PII intake answers sit unencrypted or unindexed. Enforcing database-level invariants (row locks, exclusion/unique constraints, transactional outbox, and append-only audit logs) eliminates these failures before runtime code is written.

## Key Concepts
- **PostgreSQL 16 + UTC-everywhere storage**: all timestamps (`timestamptz`) are stored in UTC (`start_at_utc`, `end_at_utc`, `hold_expires_at_utc`, `created_at_utc`); conversion to `Asia/Tehran` and Jalali calendar rendering happens strictly at the API/UI presentation boundary.
- **Atomic capacity & slot concurrency control**:
  - For single-capacity resources (`seats_per_slot == 1`), enforce a PostgreSQL `EXCLUDE USING gist` constraint on `(resource_id WITH =, tstzrange(start_at_utc, end_at_utc, '[)') WITH &&)` filtered to active slot-holding states (`pending_approval`, `pending_payment`, `confirmed`).
  - For multi-seat group sessions (`seats_per_slot > 1`, Archetype `C`), lock the `session_slots` row with `SELECT ... FOR UPDATE` inside the booking transaction, verify `booked_seats + requested_seats <= capacity`, and increment atomically.
- **Database-backed holds & TTL expiry**: pending bookings store `hold_expires_at_utc`; a periodic sweeper queries an indexed partial index on `(hold_expires_at_utc) WHERE state IN ('pending_payment', 'pending_approval')` and transitions timed-out rows to `expired` while releasing seats or promoting `waitlisted` bookings.
- **Transactional Outbox (`outbox_events`)**: every state transition inserts the `bookings` update, `booking_state_history` row, and `outbox_events` row (`dedupe_key` unique constraint) in the **same database transaction**, guaranteeing zero lost SMS, Google Calendar, or `n8n` webhook events.
- **Idempotent Payment Ledger (`payment_transactions`)**: tracks `authority` / `track_id` / `idempotency_key` with unique constraints and row-level locking (`SELECT FOR UPDATE`) so duplicate IPG/BNPL callbacks are safe no-ops.
- **Append-only Audit Log (`audit_logs`)**: database triggers or repository guards forbid `UPDATE`/`DELETE` on `audit_logs`, preserving immutable `actor_id`, `actor_role`, `event`, `from_state`, `to_state`, `reason`, and `occurred_at_utc`.

## Implementation Guide
Reply in the user's language (usually Persian), keeping table names, column names, index names, constraint ids, and enum values in English `snake_case`.

### Step 1: Collect inputs
Read `workflow.yaml` and active integration specs (`payment.yaml`, `sms.yaml`, `google.yaml`, `admin-panel.yaml`, `deploy.yaml`) if present in the workspace. Ask at most 3 focused questions only if not already determined by the workflow and domain:

| Decision | Options | Effect on `database.yaml` |
|---|---|---|
| Tenancy model | `single_tenant` (per business deploy) / `multi_tenant` (`business_id` scoped) | Adds `businesses` root table and composite `(business_id, ...)` indexes |
| Resource & staff modeling | single host / multi-staff / staff + rooms/equipment | Enables `resources`, `resource_schedules`, and `resource_exceptions` tables |
| Group capacity & waitlist | 1:1 slots / N-seat sessions + waitlist | Adds `session_slots` capacity counters and `waitlist_position` indexing |
| Package & pipeline linking | standalone bookings / `package_id` or `pipeline_id` | Enables `booking_groups` (`package` / `pipeline`) and `rescheduled_from_id` FK |
| Intake answers & attachments | JSONB answers only / JSONB + external S3/object file refs | Configures `bookings.question_answers` (`jsonb`) and `booking_attachments` |
| PII & retention policy | standard / encrypted sensitive fields + archival | Enables pgcrypto/app-level encryption flags and audit/backup retention rules |

Record every unasked choice in `assumptions`.

### Step 2: Derive tables, constraints & indexes
Use `references/schema-catalog.md` to assemble the required core and feature tables based on archetype (`A`–`E`) and workflow policies:
- **Core tables (always included)**: `businesses` (if multi-tenant), `categories`, `services`, `service_questions`, `resources`, `availability_rules`, `availability_exceptions`, `customers`, `bookings`, `booking_state_history`, `outbox_events`.
- **Conditional tables (enabled by workflow/integrations)**:
  - `session_slots`: when `policies.capacity.seats_per_slot > 1` or Archetype `C`.
  - `payment_transactions`: when `policies.payment != none` (`deposit` or `full`).
  - `oauth_tokens` & `calendar_sync_links`: when `google_calendar` is enabled.
  - `webhook_endpoints` & `webhook_deliveries`: when `webhooks` / `n8n` is enabled.
  - `operators` & `audit_logs`: when `admin_panel` is enabled.

Use `references/concurrency-and-integrity.md` to attach exact `EXCLUDE`, `UNIQUE`, `CHECK`, and partial indexes.

### Step 3: Write `database.yaml`
Follow `references/database-spec.md` (`assets/example-database.yaml` is a complete valid example). Ensure:
- Every state in `bookings.state` matches `workflow.yaml` `states[].id`.
- `concurrency.strategy` matches `seats_per_slot` (`gist_exclusion` for 1:1, `row_lock_counter` for N-seat capacity).
- `outbox.enabled: true` whenever SMS, Google Calendar, or webhooks are active.
- `migrations.tool: alembic` and `extensions` include `btree_gist` (when `gist_exclusion` is used) and `pgcrypto`.

### Step 4: Validate
Run:
```bash
python scripts/validate_database_spec.py database.yaml --workflow workflow.yaml
```
(Optionally pass `--payment payment.yaml --sms sms.yaml --google google.yaml --admin admin-panel.yaml` to cross-check tables, columns, and state enums.) Fix every error (`exit code 1`). Warnings flag performance or data-integrity trade-offs (such as missing partial index on `hold_expires_at_utc` or unencrypted clinical intake answers).

### Step 5: Present & Handoff
Summarize: active tables & relationships, concurrency/double-booking lock strategy, partial indexes & outbox guarantees, and "Assumptions to confirm". Offer to feed the validated `database.yaml` into `generate_architecture`, `generate_reservation_config`, and runtime SQLAlchemy/Alembic code generation.

## When to Use This Skill
- Designing the PostgreSQL schema, indexes, and constraints for a reservation system
- Generating SQLAlchemy 2.0 models and Alembic initial migrations from `workflow.yaml`
- Solving concurrency/double-booking bugs, slot hold expirations, payment callback idempotency, or outbox reliability

## When NOT to Use This Skill
- Designing state machine transitions or domain policies from scratch (use `reservation-workflow-designer`)
- Choosing SMS providers/templates or payment gateway credentials (use `reservation-sms-gateway` or `reservation-payment-handler`)
- Designing frontend wizard steps or admin panel layouts (use `booking-wizard-ui` or `reservation-admin-panel`)

## Related Skills
- `reservation-workflow-designer`: supplies `workflow.yaml` states, capacity policy, hold TTLs, and reschedule rules (`rescheduled_from`).
- `reservation-payment-handler`: supplies gateway/BNPL fields (`authority`, `track_id`, `deposit_amount`, `refund_status`) for `payment_transactions`.
- `reservation-sms-gateway` & `reservation-google-integration`: consume `outbox_events` and store external message/event IDs.
- `reservation-admin-panel`: maps RBAC roles (`operators`) and immutable `audit_logs` retention.
- `reservation-deployment`: runs `alembic upgrade head` in the `migrate` container and schedules `pg_dump` backups.

## Implementation Resources
- Core & conditional table catalog: [schema-catalog.md](references/schema-catalog.md)
- Concurrency locks, constraints, and indexing rules: [concurrency-and-integrity.md](references/concurrency-and-integrity.md)
- Schema and validation rules: [database-spec.md](references/database-spec.md)
- Complete example config: [example-database.yaml](assets/example-database.yaml)
- Reference SQLAlchemy 2.0 models & transactional booking repository skeleton: [models_and_repo.py](assets/models_and_repo.py)
- Spec validator: [validate_database_spec.py](scripts/validate_database_spec.py)

## Metrics & Success Criteria
- `validate_database_spec.py` exits with `0` errors when cross-checked against `workflow.yaml` and active integration specs
- Zero double-booking window: concurrent transactions on the same resource/slot serialize cleanly via `EXCLUDE USING gist` or `SELECT FOR UPDATE`
- Atomic state + outbox writes: no state transition commits without its corresponding `booking_state_history` and `outbox_events` records
- All timestamps stored as `timestamptz` in UTC, with clear separation from Jalali display formatting
