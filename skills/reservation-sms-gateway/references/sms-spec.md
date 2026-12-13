# sms.yaml schema

```yaml
sms:
  enabled: true
  mode: dry_run                      # dry_run | live
  provider: kavenegar                # kavenegar | smsir | melipayamak | faraz
  fallback_provider: null            # another provider id or null
  providers:                         # only the selected provider(s) need a block
    kavenegar:   {api_key: ${KAVENEGAR_API_KEY}, sender: "10008663"}
    smsir:       {api_key: ${SMSIR_API_KEY}, line_number: 30007732000000}
    melipayamak: {auth: token, token: ${MELIPAYAMAK_TOKEN}, from: "50001234"}      # auth: token | password
    #            {auth: password, username: ${MELIPAYAMAK_USER}, password: ${MELIPAYAMAK_PASS}, from: "50001234"}
    faraz:       {api_generation: edge, api_key: ${FARAZ_API_KEY}, originator: "+983000505"}   # edge | rest_v1
  sending:
    via: outbox                      # must be outbox
    retry: {max: 5, base_seconds: 30}
    quiet_hours: {enabled: true, start: "22:00", end: "08:00", applies_to: [reminder]}
    low_credit_alert: {enabled: true, threshold_messages: 200}
    per_recipient_limit: {max: 6, per_minutes: 60}
  templates:
    confirmation:
      event: booking.confirmed       # informational; the workflow effect send_sms:confirmation is the real trigger
      mode: template                 # template | text
      vars: [business, date, time, code]
      text: "{business}: نوبت شما {date} ساعت {time} ثبت شد. کد: {code}"   # also the free-text fallback
      expire_after_minutes: 120
      guarantee: at_least_once       # at_least_once | at_most_once
      provider_templates:            # one entry per selected provider (primary and fallback)
        kavenegar:   {template: booking-confirm, tokens: [business, date, time]}   # ordered; variable order = token order
        smsir:       {template_id: 100001, params: {BUSINESS: business, DATE: date, TIME: time, CODE: code}}
        melipayamak: {body_id: 254, args: [business, date, time, code]}            # positional {0},{1},...
        faraz:       {pattern_code: abc123xyz, params: {business: business, date: date, time: time, code: code}}
assumptions: []
```

Mapping rules

- `kavenegar.tokens`: ordered list of variables; position 1 is `token`, 2 is `token2`, 3 is `token3`.
- `smsir.params`: panel parameter name -> variable.
- `melipayamak.args`: ordered list of variables matching the template's positional slots.
- `faraz.params`: pattern placeholder name -> variable.
- Every mapped variable must be declared in `vars`; every `vars` entry should be used in `text`.
- Template ids/codes only exist after the business creates the templates in the panel; before that, keep `mode: dry_run`.
