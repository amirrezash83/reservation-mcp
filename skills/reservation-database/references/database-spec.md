# database.yaml schema

```yaml
database:
  project_id: "a1b2c3d4e5f6"         # optional; matches workflow.yaml
  engine: postgresql                 # postgresql (16+)
  orm: sqlalchemy_async              # sqlalchemy_async | sqlalchemy_sync
  migrations:
    tool: alembic
    auto_run_on_deploy: true
  tenancy: multi_tenant              # single_tenant | multi_tenant
  timezone_storage: UTC              # must always be UTC

  extensions:
    - btree_gist
    - pgcrypto

  concurrency:
    strategy: gist_exclusion         # gist_exclusion | row_lock_counter | hybrid
    hold_sweeper_interval_seconds: 30
    lock_timeout_ms: 3000

  outbox:
    enabled: true
    table: outbox_events
    dedupe_key_unique: true
    retention_days: 30

  privacy:
    encrypt_sensitive_columns: true  # national_id, clinical intake notes
    append_only_audit_log: true

  tables:
    core:
      - businesses
      - categories
      - services
      - service_questions
      - resources
      - resource_services
      - availability_rules
      - availability_exceptions
      - customers
      - bookings
      - booking_state_history
      - outbox_events
    conditional:
      - payment_transactions
      - operators
      - audit_logs

  booking_states:                    # must match workflow.yaml states[].id
    - pending_approval
    - pending_payment
    - confirmed
    - completed
    - cancelled
    - rejected
    - expired
    - no_show

  indexes:
    - ix_bookings_resource_agenda
    - ix_bookings_hold_expiry
    - ix_bookings_customer_history
    - ix_outbox_pending_poll
    - ix_audit_logs_booking

assumptions:
  - "PostgreSQL 16 with btree_gist exclusion constraint prevents overlapping 1:1 bookings"
  - "All timestamps stored as timestamptz in UTC; Jalali conversion happens in API/UI"
  - "Transactional outbox commits booking transitions and SMS/webhook events atomically"
```

## Field rules

- `database.engine` must be `postgresql` and `database.timezone_storage` must be `UTC`.
- If `concurrency.strategy` is `gist_exclusion` or `hybrid`, `btree_gist` must be listed in `extensions`.
- `database.booking_states` must match the exact state IDs in `workflow.yaml` when cross-checked.
- If `workflow.yaml` has `payment != none`, `payment_transactions` must appear in `tables.conditional`.
- If `workflow.yaml` has `seats_per_slot > 1` or `waitlist: true`, `session_slots` must appear in `tables.conditional` and `concurrency.strategy` must be `row_lock_counter` or `hybrid`.
