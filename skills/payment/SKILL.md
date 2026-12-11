---
name: reservation-payment-handler
title: "Reservation Payment Handler"
description: "Use this skill to design and implement payment handling for a reservation system: deposits and full payments through Iranian gateways (Zarinpal, Zibal) and BNPL (Snapp Pay, Digipay), payment record lifecycle, server-side verification, idempotent callbacks, late-payment races, refunds, and reconciliation, validated as payment.yaml and cross-checked against workflow.yaml. Trigger on any request about booking deposits, pay-to-confirm flows, payment callbacks, refunds on cancellation, or when Reservation Builder MCP generate_reservation_config needs a payment integration, even if phrased as 'پرداخت', 'بیعانه', 'درگاه', 'استرداد' or 'payment callback'."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "payment", "deposit", "zarinpal", "zibal", "bnpl", "refund", "idempotency"]
---

## Overview
This skill handles the money side of a reservation workflow: creating a payment for a booking, sending the customer to the gateway, verifying the result on the server, and turning that result into a booking event (`booking.payment_succeeded`, `booking.payment_failed`, `booking.expired`) or a refund. It outputs a validated `payment.yaml` and a reference adapter skeleton. It plugs into the state machine produced by [reservation-workflow-designer](../rag-agents/reservation-workflow-designer/SKILL.md).

## Problem Statement
Payment bugs in booking systems are expensive and mostly come from the same few mistakes: trusting the browser redirect as proof of payment, confirming twice on a repeated callback, losing a payment when the customer closes the tab before the callback, charging someone whose hold already expired, and mixing up Rial and Toman. A design that decides these cases up front, and a validator that checks it against the workflow, removes most of that risk.

## Key Concepts
- **Payment record separate from booking**: one booking has many payment attempts; each attempt is its own record with its own lifecycle (`created`, `pending`, `verifying`, `succeeded`, `failed`, `expired`, `refunded`, `refund_failed`). At most one attempt per booking may reach `succeeded`.
- **Server-side verification is the only proof**: the gateway redirect only says the customer came back. Mark success after calling the gateway's verify endpoint and comparing the verified amount with the amount you stored.
- **Server-computed amount**: the amount comes from service price and deposit rule at attempt creation, never from the request.
- **Idempotent callback**: the same callback delivered twice, or a callback racing a reconciliation run, must produce one confirmation, one SMS, one webhook.
- **Late payment**: the callback can arrive after the hold expired. The spec must say what happens: re-acquire the slot if still free, otherwise refund automatically.
- **Reconciliation**: Iranian gateways mostly rely on a browser callback, so a closed tab means no callback. A periodic job queries the gateway for attempts stuck in `pending` or `verifying`.
- **Money units**: store integer Rial, convert to the gateway's unit only inside the adapter, and declare the unit in the spec.
- **BNPL is not a plain gateway**: eligibility and credit limits, asynchronous confirmation, different refund rules. Treat it as a separate method; in the MVP scope it is a `later` item, so design the hook and do not build it yet.

## Implementation Guide

### Step 1: Read the workflow and collect payment decisions
Open `workflow.yaml` if it exists (from reservation-workflow-designer) and take `payment` mode, `hold_ttl_minutes.payment`, the cancellation cutoff and refund flags from it; do not ask the user again. Ask only what is still open, at most 3 questions: gateway provider, deposit amount rule (fixed, percent, per service), and whether refunds can be done through the gateway API or manually from its panel. If no workflow exists, say so and offer to design it first, because the payment timeout must match the hold TTL.

### Step 2: Choose the provider and method
Providers come from the catalog (`get_feature_catalog`): gateways `zarinpal`, `zibal` (MVP "should"), BNPL `snappay`, `digipay` (`later`). Details per kind are in `references/gateway-adapter.md`. Gateway request/verify field names and unit support change over time, so confirm them against the provider's current official documentation before writing the adapter, and tell the user that this check is pending if you cannot do it.

### Step 3: Define the payment lifecycle and its mapping
Use the payment states and the mapping to booking events in `references/payment-lifecycle.md`. The key mappings: verified success -> `booking.payment_succeeded`; user cancelled or gateway failed -> `booking.payment_failed` (booking stays `pending_payment` until retry or TTL); hold timeout -> `booking.expired` and any later success goes through the late-payment rule.

### Step 4: Write payment.yaml
Follow the schema in `references/payment-lifecycle.md` and copy from `assets/example-payment.yaml`. Every default you chose without asking goes into `assumptions`. Secrets (merchant id, API keys) appear only as `${ENV_VAR}` placeholders, matching the `.env.example` produced by `generate_reservation_config`.

### Step 5: Validate against the workflow
Run `python scripts/validate_payment_spec.py payment.yaml --workflow workflow.yaml`. It checks that verification is server-side, the unit is declared, attempts expire no later than the booking hold, the late-payment rule exists, reconciliation is on for callback-based gateways, and refund settings agree with the workflow's cancellation policy. Fix every error.

### Step 6: Implement from the adapter skeleton
`assets/payment_service.py` is a runnable skeleton with the gateway interface, attempt creation, an idempotent callback handler, the late-payment branch and refund. Run `python assets/payment_service.py` to see its self-test pass, then replace the fake gateway and the in-memory store with the real adapter and a database row lock (or unique constraint) in the generated system. Present the summary: provider, amount rule, lifecycle decisions, assumptions to confirm, and what still needs the provider's docs or sandbox credentials.

## When to Use This Skill
- A reservation flow takes a deposit or full payment before confirming
- Reviewing a payment callback handler for double confirmation, lost payments or expired-hold races
- Defining refund behaviour that must agree with the cancellation policy

## When NOT to Use This Skill
- Bookings with no payment (`payment: none`); the workflow designer alone is enough
- Card data handling or PCI scope: gateways here are redirect-based, so card data never touches your system, and storing it is out of scope
- Accounting, invoicing and tax reporting beyond the payment record and refund trail

## Related Skills
- [Reservation Workflow Designer](../rag-agents/reservation-workflow-designer/SKILL.md): produces the `workflow.yaml` whose `pending_payment` state, hold TTL and cancellation policy this skill depends on

## Implementation Resources
Gateway-kind notes and the adapter interface are in [gateway-adapter](references/gateway-adapter.md), the payment states, event mapping and YAML schema in [payment-lifecycle](references/payment-lifecycle.md), and a validated sample in [example-payment.yaml](assets/example-payment.yaml). The validator [validate_payment_spec.py](scripts/validate_payment_spec.py) needs only Python and PyYAML, and [payment_service.py](assets/payment_service.py) needs only the standard library.

## Metrics & Success Criteria
- `validate_payment_spec.py` reports 0 errors against the project's `workflow.yaml`
- The skeleton self-test passes: duplicate callback gives one confirmation, amount mismatch is rejected, late payment is re-acquired or refunded
- No path exists where a booking is `confirmed` without a verified payment (when payment is required)
- The user can say, in one sentence, what happens when a customer pays after the hold expired
