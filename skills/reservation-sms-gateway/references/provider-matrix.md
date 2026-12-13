# Provider matrix

Compiled from the providers' public SDK/documentation pages while writing this skill. Endpoints, auth style, field names and phone formats change between API generations: treat this as a starting point and confirm against the panel's current docs before coding. Items marked (confirm) were not verified in detail.

| | Kavenegar | SMS.ir | Melipayamak | Faraz SMS (IPPanel) |
|---|---|---|---|---|
| Catalog id | `kavenegar` | `smsir` | `melipayamak` | `faraz` |
| Auth | API key | API key + line number (current v1 API; the old token API is retired) | Username + password (classic REST/SOAP) or a token (newer "Express" REST) | API key / token; generation-dependent header (see below) |
| Free text | send: sender, receptor(s), message; array send for different texts | bulk send: text, mobiles, optional scheduled time, line; like-to-like for different texts | simple send: from, to, text (REST); more options in SOAP | simple/webservice send with originator, recipients, text |
| Template mode | verify-lookup: template name + token, token2, token3 (+ token10, token20), type sms or call | verify send: templateId + list of name/value parameters | shared service line: bodyId + positional args (template created in the panel, e.g. `{0}`, `{1}`) | pattern: pattern code + named values (placeholders like `%name%`) |
| Message id | `messageid` per receptor | `messageId` (+ cost) | `recId` | bulk id / `message_outbox_ids` (generation-dependent) |
| Delivery status | status code per message id, lookup endpoint | delivery state via reports | `isDelivered(recId)` | reports API |
| Credit check | yes | yes | yes | yes |
| Scheduled send | (confirm) | yes (send date/time) | SOAP only | (confirm) |
| Phone format seen in docs | local `09...` | `9...` or `09...`/`+98...` (confirm) | local `09...` | Edge API: E.164; older REST: `98...` (confirm) |

## Per-provider notes

**Kavenegar.** Template variables are positional tokens (`token`, `token2`, `token3`), so map your named variables to that order. Token values commonly cannot contain spaces (confirm in the panel docs); keep values short and space-free, or use the extended token fields if the panel allows several words.

**SMS.ir.** Needs both the API key and a line number for free text; template sends use the template id. Parameters are named, so map by name. Responses carry message id and cost, which is useful for budget tracking.

**Melipayamak.** Two authentication modes exist, so the spec records which one is used. Template ("shared service line") messages take a template id and an ordered list of values, so variable order matters. REST has fewer methods than SOAP; scheduling is a SOAP feature, which is one more reason to schedule reminders yourself.

**Faraz SMS (IPPanel).** Several API generations coexist: the current Edge API (base `https://edge.ippanel.com/v1`, an `Authorization` header carrying the token or API key, a `sending_type` field such as `pattern`, recipients in E.164, pattern values keyed by placeholder name, response with `message_outbox_ids`), an older REST API with its own SDKs, and a `/ws/v1`-style API seen in third-party clients with an `Api-Key` header. Pin one generation in `sms.yaml` (`api_generation`) and confirm it against the account's panel.

## Choosing and switching

The provider is the user's choice. Compare on what they already have (existing sender line, registered templates, credit), price per segment, and the quality of delivery reports; do not pick for them. Switching provider means: new credentials, new template ids/codes (templates are per panel), possibly a new sender line, and a dry-run test. Workflow and message catalog stay unchanged.
