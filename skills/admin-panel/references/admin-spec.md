# admin-panel.yaml schema

```yaml
admin_panel:
  project_id: "a1b2c3d4e5f6"         # optional; matches workflow.yaml
  domain: healthcare                 # matches workflow.yaml domain
  archetype: B                       # A-E; matches workflow.yaml archetype
  ui:
    dir: rtl                         # rtl | ltr
    calendar: jalali                 # jalali | gregorian (matches workflow.yaml)
    timezone: Asia/Tehran
    primary_view: calendar           # calendar | table | arrival_queue | session_roster | pipeline_board | resource_timeline
    secondary_views: [table, arrival_queue]
    kpis: [today_patients, checked_in_count, no_show_rate, unpaid_deposits]

  roles:
    owner:
      scope: all                     # all | own | assigned_branch
      pii_access: full               # full | masked | masked_with_audited_reveal
      actions: [approve, reject, cancel, reschedule, complete, mark_no_show, manual_book]
      permissions:
        - availability.manage_all
        - booking.override_capacity
        - payment.mark_paid_offline
        - payment.refund
        - audit_log.read
        - settings.manage
    admin:
      scope: all
      pii_access: full
      actions: [approve, reject, cancel, reschedule, complete, mark_no_show, manual_book]
      permissions:
        - availability.manage_all
        - booking.override_capacity
        - payment.mark_paid_offline
        - payment.refund
        - audit_log.read
    receptionist:
      scope: all
      pii_access: masked_with_audited_reveal
      actions: [approve, reject, cancel, reschedule, manual_book]
      permissions:
        - availability.manage_all
        - payment.mark_paid_offline
    staff:
      scope: own
      pii_access: full
      actions: [complete, mark_no_show]
      permissions:
        - availability.manage_own

  actions:
    approve:
      from_states: [pending_approval]
      target_event: booking.approved
      confirm_dialog: false
    reject:
      from_states: [pending_approval]
      target_event: booking.rejected
      confirm_dialog: true
      require_reason: true
    cancel:
      from_states: [pending_approval, pending_payment, confirmed]
      target_event: booking.cancelled
      confirm_dialog: true
      require_reason: true
    reschedule:
      from_states: [confirmed]
      target_event: booking.rescheduled
      confirm_dialog: false
    complete:
      from_states: [confirmed]
      target_event: booking.completed
      confirm_dialog: false
    mark_no_show:
      from_states: [confirmed]
      target_event: booking.no_show
      confirm_dialog: true
      require_past_start: true
    manual_book:
      from_states: []
      target_event: booking.created
      allow_offline_payment: true

  privacy:
    masked_fields: [diagnosis, reason, national_id]
    list_view_hide_fields: [diagnosis, reason, national_id, notes]
    audit_pii_reveal: true

  audit_log:
    enabled: true
    retention_days: 365
    tracked_events:
      - booking.state_changed
      - booking.manual_created
      - booking.capacity_overridden
      - payment.refunded
      - payment.offline_marked
      - availability.updated
      - pii.revealed

assumptions:
  - "Receptionist sees masked clinical intake notes with audited reveal"
  - "Staff manage their own working hours and time-off blocks"
