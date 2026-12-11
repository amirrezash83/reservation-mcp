# Gateway adapter notes

Provider API details (endpoints, field names, supported units, sandbox hosts) change. Treat everything provider-specific below as a pattern to confirm against the provider's current official docs and sandbox before coding.

## Adapter interface (one implementation per provider)

```
request(payment)  -> (gateway_ref, redirect_url)     # open a session
verify(gateway_ref, expected_amount_rial) -> VerifyResult(ok, amount_rial, receipt_ref)
refund(receipt_ref, amount_rial) -> bool             # only if refund_mode = api
status(gateway_ref) -> pending | paid | failed       # used by reconciliation, if the provider offers it
```

The adapter alone knows the provider's unit (Rial/Toman), field names and error codes. The rest of the system speaks integer Rial and the payment states.

## Redirect gateways (`zarinpal`, `zibal`)

Common flow: server creates a session and gets a reference -> customer is redirected to the gateway page -> gateway redirects the browser back to `callback_url` with the reference and a success/cancel flag -> server calls verify.

- The callback flag is a hint only; verify decides.
- The callback is browser-based, so it can be lost: reconciliation is required, not optional.
- Callback URL must be HTTPS in production and must not carry secrets; identify the attempt through the gateway reference, not through a guessable id.
- Sandbox and production use different credentials and hosts: keep `mode` explicit and refuse to start in production with sandbox values.
- Some providers support refunds through an API, others only from a merchant panel or on request: record `refund_mode` honestly; for `manual`, a refund creates an operator task and the payment sits in `refund_pending`.

## BNPL (`snappay`, `digipay`)

Marked `later` in the MVP scope. Design only the hook: a separate `kind: bnpl`, an eligibility check before offering the method, confirmation that may arrive asynchronously, and refund/cancel calls that differ from card gateways. Do not add BNPL states to the booking workflow now; reuse `pending_payment`.

## Security checklist

- Secrets only from environment, never in `config.yaml` or logs.
- Log gateway references and payment ids, never full responses with personal data.
- Rate-limit the callback endpoint and return the same response for already-processed callbacks.
- Receipts sent by SMS contain the booking code and receipt reference only, no card or personal data.
