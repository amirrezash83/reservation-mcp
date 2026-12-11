# google.yaml schema

```yaml
google:
  enabled: true
  environment: production            # dev | production
  services: {calendar: true, meet: true}
  oauth:
    owner: host                      # host | business_account
    user_type: external              # internal | external
    publishing_status: production    # testing | production
    scopes:
      - https://www.googleapis.com/auth/calendar.events
      - https://www.googleapis.com/auth/calendar.freebusy
    redirect_uri: https://example.com/api/google/oauth/callback
    client_id: ${GOOGLE_CLIENT_ID}
    client_secret: ${GOOGLE_CLIENT_SECRET}
    token_encryption_key: ${TOKEN_ENCRYPTION_KEY}
    offline_access: true
  calendar:
    target: primary
    event_id_strategy: derived_from_booking
    send_updates: none               # none | all | externalOnly
    privacy: minimal                 # minimal | standard
    on_external_delete: flag_host    # flag_host | ignore
    on_external_move: flag_host      # flag_host | ignore
  availability:
    mode: freebusy_on_demand         # freebusy_on_demand | push_sync | off
    cache_seconds: 60
    push: {enabled: false, webhook_url: null, channel_renew_before_hours: 24}
  meet: {create_link: true, release: before_start, release_minutes_before: 15}   # release: at_booking | before_start
  triggers:                          # workflow event -> upsert_event | delete_event | none
    booking.confirmed: upsert_event
    booking.cancelled: delete_event
    booking.rescheduled: delete_event
  sync:
    via: outbox                      # must be outbox
    retry: {max: 8, base_seconds: 30}
    on_reauth_needed: pause_and_notify_host
  fallback: {if_google_unreachable: booking_only}
assumptions: []
```

Rules enforced by the validator: placeholders for secrets, least-privilege scopes that cover the enabled features, derived event ids, outbox-only sync, no events for unconfirmed states, no External+Testing in production, push mode only with a push config, and consistency with `workflow.yaml` (timezone present, effect `sync_google_calendar` on the triggering transitions).
