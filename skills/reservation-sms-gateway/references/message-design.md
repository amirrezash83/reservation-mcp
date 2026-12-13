# Message design

## Catalog (derive it from workflow.yaml)

| Template key | Trigger | Typical variables | Mode | Expiry | Guarantee |
|---|---|---|---|---|---|
| `confirmation` | `send_sms:confirmation` on entering `confirmed` | business, date, time, code | template | 120 min | at_least_once |
| `reminder` | `schedule_reminders` (offsets from `policies.reminders_hours_before`) | business, date, time, code | template | 60 min | at_most_once |
| `cancellation` | `send_sms:cancellation` | business, date, time, code | template | 120 min | at_least_once |
| `rejection` | `send_sms:rejection` | business, code | template | 120 min | at_least_once |
| `payment_request` | `notify_customer_pay` after approval | business, code, minutes | template | = payment hold | at_least_once |
| `meet_link` (optional) | release of the Meet link before start | business, time, code (+ link rules below) | text/template | 30 min | at_most_once |

Rule: every `send_sms:<key>` effect in the workflow must have a template `<key>`, and every reminder policy needs a `reminder` template. The validator enforces both.

## Content rules

- Business name, date, time and booking code only. Never reason for visit, diagnosis, notes, national id or address.
- Show dates in the business calendar (Jalali for Persian users) and the business timezone; the adapter receives already formatted strings.
- Keep each message within one Unicode segment where possible (70 characters). Two segments is acceptable; more is a cost smell and the validator warns.
- Links are frequently filtered by operators and panels; prefer text without links, or a link on the business's own domain inside a registered template. Avoid public URL shorteners.
- Normalize text before sending: Arabic yeh/kaf to Persian yeh/kaf, trim, collapse spaces.

## Phone numbers

Store and pass around E.164 (`+989XXXXXXXXX`); validate Iranian mobile numbers with `^\+989\d{9}$` after normalizing input like `09123456789`, `9123456789`, `00989123456789`, Persian digits. Each adapter converts to the format its panel expects (see provider-matrix). Reject landlines and malformed numbers at booking time, not at send time.

## Timing

- **Reminders**: scheduled by the system at `start - offset`; cancelled or skipped when the booking leaves `confirmed` (check state at send time too, not only at scheduling time).
- **Quiet hours** (for example 22:00-08:00 local): reminders are deferred to the next allowed time unless that would be after the appointment starts, in which case they are dropped. Confirmations and cancellations are immediate.
- **Staleness**: a job past `expire_after_minutes` is skipped and logged, never sent late.

## Delivery guarantee and failure handling

| Failure | Meaning | Action |
|---|---|---|
| `invalid_number` | Panel rejected the receiver | fail, no retry, flag the booking contact |
| `auth`, `no_credit`, `line_blocked` | Panel will not accept anything now | switch to `fallback_provider` if configured, else fail and alert the operator |
| `transient` (429, 5xx, connection refused) | Definitely not accepted | exponential backoff, up to `retry.max` |
| `ambiguous` (timeout after sending) | May or may not have been sent | `at_least_once`: retry once; `at_most_once`: mark `unknown`, do not resend, resolve through delivery status |

Failover only on definite non-acceptance; failing over after an ambiguous result can double-send. The fallback provider needs its own registered templates.

## Delivery status and credit

Normalize provider statuses to `queued`, `sent`, `delivered`, `failed`, `unknown`. Use the provider's callback if it has one, otherwise poll the status endpoint for jobs stuck in `queued`/`sent` (reconciliation). Check credit on a schedule and alert when it drops below `low_credit_alert.threshold_messages`; running out of credit silently stops confirmations.

## Operations

- `mode: dry_run` logs the rendered call and sends nothing; use it in dev and before go-live.
- Log provider message ids and statuses, never full message bodies with personal data.
- Rate-limit per recipient (for example no more than N SMS per booking per hour) to contain bugs.
- Transactional messages only. Marketing needs consent and different lines and rules; out of scope.
