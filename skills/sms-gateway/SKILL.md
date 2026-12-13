---
name: reservation-sms-gateway
title: "Reservation SMS Gateway"
description: "Use this skill to connect a reservation system to the SMS panel the user chooses (Kavenegar, SMS.ir, Melipayamak, Faraz SMS) behind one provider-neutral adapter: message catalog tied to workflow events, template/pattern mapping per provider, Iranian phone normalization, Persian segment counting, outbox with retry, quiet hours, stale-message skipping, delivery status, credit alerts and optional fallback provider. Produces a validated sms.yaml cross-checked against workflow.yaml. Trigger on any request about booking confirmations, reminders, SMS notifications, choosing or switching SMS providers, or when Reservation Builder MCP technical discovery sets sms_provider, even if phrased as 'پیامک', 'یادآور', 'کاوه‌نگار', 'ملی پیامک', 'فراز اس‌ام‌اس' or 'SMS.ir'."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "sms", "kavenegar", "smsir", "melipayamak", "faraz", "reminders", "outbox"]
---

## Overview
This skill designs and implements transactional SMS for a reservation system: confirmations, cancellations, payment requests and reminders, sent through whichever panel the user picked, without the rest of the system knowing which one it is. It outputs a validated `sms.yaml` plus a reference gateway skeleton. The same message catalog and workflow hooks work for all four providers; only the adapter and the provider's template registry differ.

## Problem Statement
SMS integrations break in quiet ways: the four panels use different template styles (positional, named, token-based), phone formats and API generations; a retried send double-texts a customer; a reminder goes out after the booking was cancelled; a night-time reminder wakes someone up; Persian text silently costs three segments instead of one; credit runs out and nobody notices until customers stop getting confirmations. Deciding these once, behind an adapter, and validating the catalog against the workflow removes most of it.

## Key Concepts
- **Provider-neutral message catalog**: messages are named templates (`confirmation`, `reminder`, ...) with named variables; adapters translate to each panel's format. The workflow only says `send_sms:<template>`.
- **Template mode first**: all four panels support pre-registered templates (Kavenegar verify-lookup, SMS.ir verify, Melipayamak shared service line, Faraz pattern). Prefer them for transactional booking messages; keep free text as a fallback path. Templates must be created in the panel by the business before go-live.
- **Own scheduler for reminders**: reminders are scheduled by the system, not by the provider's scheduled-send, so reschedule and cancel can reliably withdraw them.
- **Outbox with dedupe key**: `booking_id : template : event_id` makes enqueueing idempotent; SMS APIs generally have no idempotency key, so the outbox is what prevents double sends.
- **Failure kinds drive behaviour**: invalid number (fail, no retry), auth/credit/line problems (fail over or alert), transient (backoff retry), ambiguous such as a timeout after the request was sent (retry once for confirmations, never blind-retry for at-most-once messages).
- **Staleness and applicability**: every message has `expire_after_minutes`, and reminders are skipped if the booking is no longer `confirmed`.
- **Quiet hours**: reminders are deferred to the next allowed time; confirmations go immediately.
- **Minimal content**: business name, date, time and booking code only; never reason for visit, diagnosis or notes.
- **Cost awareness**: Persian text is Unicode, so segments are shorter (70 characters single, 67 per part when split); the validator estimates segments per template.

## Implementation Guide

### Step 1: Read the project and choose the provider
Take the provider from the Reservation Builder MCP state (`technical.sms_provider`, catalog ids `kavenegar`, `smsir`, `melipayamak`, `faraz`) and read `workflow.yaml` for the events and `send_sms:` effects. If no provider is chosen, present the four with the short comparison in `references/provider-matrix.md` and let the user pick; do not choose for them. Ask at most 3 questions: provider (and optional fallback), whether the business already has a sender line and registered templates, and quiet hours preference.

### Step 2: Build the message catalog from the workflow
Use `references/message-design.md`. Every `send_sms:<key>` effect in the workflow becomes a template `<key>`; `schedule_reminders` requires a `reminder` template; a `notify_customer_pay` effect needs a `payment_request` template. Per message define the triggering event, variables, fallback text, expiry and delivery guarantee.

### Step 3: Map each message to the provider's template format
Template parameters differ per panel (positional list, named parameters, ordered tokens, named pattern variables); the mapping fields are in `references/sms-spec.md`. Output a "panel setup checklist" for the user: each template's text with its ordered variable list, to be created in the chosen panel before launch. Say clearly that the business must do this and that the template ids/codes then go back into `sms.yaml`.

### Step 4: Write sms.yaml
Follow `references/sms-spec.md` and copy from `assets/example-sms.yaml`. Secrets only as `${ENV_VAR}` placeholders; start with `mode: dry_run` and switch to `live` only after a real test. Record every default chosen without asking in `assumptions`.

### Step 5: Validate against the workflow
Run `python scripts/validate_sms_spec.py sms.yaml --workflow workflow.yaml`. It checks provider blocks and secrets, template mapping completeness for the primary and fallback providers, variable consistency, segment cost, sensitive variables, quiet hours, and that every `send_sms:` effect in the workflow has a template. Fix every error.

### Step 6: Implement from the skeleton
`assets/sms_gateway.py` (stdlib only) has phone normalization, Persian text normalization and segment counting, the per-provider template call mapping, and the outbox processor (dedupe, staleness, quiet hours, retry, failover, ambiguous failures). Run `python assets/sms_gateway.py` to see the self-test pass, then implement the four HTTP clients behind the same interface. Provider endpoints, auth style and field names change (Faraz alone has several API generations), so confirm them against the panel's current documentation and test with a real account before going live. Present: provider, catalog, assumptions to confirm, and the panel setup checklist.

## When to Use This Skill
- A reservation flow sends confirmations, reminders or payment requests by SMS
- The user wants to pick or switch between the four panels without changing workflow code
- Debugging duplicate, late, missing or expensive SMS

## When NOT to Use This Skill
- Marketing or bulk promotional SMS (separate consent, lines and sending rules)
- OTP login for end users (different security needs; this skill covers booking notifications)
- Email, push or WhatsApp channels

## Related Skills
- [Reservation Workflow Designer](../rag-agents/reservation-workflow-designer/SKILL.md): owns the `send_sms:` effects and reminder offsets this skill implements
- [Reservation Payment Handler](../rag-agents/reservation-payment-handler/SKILL.md): payment requests and receipts are SMS messages in this catalog
- [Reservation Google Integration](../rag-agents/reservation-google-integration/SKILL.md): the Meet link release can be sent as an SMS message

## Implementation Resources
The comparison of the four panels is in [provider-matrix](references/provider-matrix.md), message and delivery rules in [message-design](references/message-design.md), the schema in [sms-spec](references/sms-spec.md), a validated sample in [example-sms.yaml](assets/example-sms.yaml), the validator [validate_sms_spec.py](scripts/validate_sms_spec.py) and the skeleton [sms_gateway.py](assets/sms_gateway.py). Each provider's own current documentation is the authority for endpoints and fields.

## Metrics & Success Criteria
- `validate_sms_spec.py` reports 0 errors against the project's `workflow.yaml`
- The skeleton self-test passes: duplicate enqueue sends once, stale and cancelled-booking reminders are skipped, quiet hours defer, fallback works only on definite failures
- Switching provider changes only `sms.provider` and the provider template ids, never workflow or message code
- The user can say what happens when the primary panel runs out of credit
