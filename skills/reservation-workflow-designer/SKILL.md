---
name: reservation-workflow-designer
title: "Reservation Workflow Designer"
description: "Use this skill to design the core booking workflow of a reservation system: state machine, slot/capacity holds, approval-vs-payment order, cancellation/reschedule/no-show policy, reminders and webhook events, validated as workflow.yaml with a Mermaid diagram. Trigger on any request about reservation, appointment, booking or queue flow design, or when working through Reservation Builder MCP discovery and generation, even if phrased as 'ورک‌فلو رزرو', 'نوبت‌دهی' or 'booking state machine'."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "booking", "workflow", "state-machine", "scheduling", "mcp"]
---

## Overview
This skill designs the workflow core of a reservation system: the states a booking moves through, the events that trigger each move, and the side effects (payment, SMS, webhooks) that fire. It outputs a validated `workflow.yaml` plus a Mermaid diagram that the Reservation Builder MCP can consume in `generate_prd` and `generate_reservation_config`. The workflow is the costliest part to change later, because schema, notifications and payment logic all hang off it.

## Problem Statement
Booking systems fail in predictable ways: bookings stuck forever in a waiting state, slots held by abandoned payments, double booking under concurrency, payments confirmed twice by a repeated callback, and refund paths nobody designed. Designing the workflow ad hoc, per business, reproduces these bugs. The skill replaces that with archetype defaults, an explicit decision table, and a validator that catches the structural mistakes before any code exists.

## Key Concepts
- **State machine with terminal states**: every non-terminal state needs an exit, including a timeout path; otherwise a booking (and its slot) is stuck forever.
- **Policies as data**: approval mode, payment mode, cancellation cutoff, reminder offsets and capacity live in the spec, not in code, so one engine serves all 20 domains.
- **Approval vs payment order**: `approve_then_pay` (default; the customer never pays for a rejected booking, so no refunds) or `pay_then_approve` (only when slots are scarce and no-shows costly; the reject path must refund).
- **Temporary slot holds**: a pending state holds the slot with a TTL (about 10-15 min for payment, host-defined for approval) and capacity is decremented atomically at hold time, which prevents double booking.
- **Events as the integration surface**: every transition emits a stable event (`booking.confirmed`, ...); SMS, audit log and n8n webhooks subscribe to events instead of being called inline.
- **Reschedule creates a linked booking** (`rescheduled_from`) rather than mutating the old one, keeping history and payments auditable.
- **Time handling**: store UTC, display in the business timezone; for Persian users show Jalali dates, week starts Saturday, weekend configurable (Friday by default); use tz data, not hardcoded offsets.

## Implementation Guide
Reply in the user's language (usually Persian), but keep ids, state names and event names in English snake_case so they stay stable in code.

### Step 1: Collect inputs
Take what is already known: domain id, business requirements, feature ids from `get_feature_catalog`. If the Reservation Builder MCP is connected, read the project state instead of asking again. Ask only about decisions that change the workflow, at most 3 questions at once; pick defaults for the rest and record each as an assumption. The decisions, in order, each adding or removing states:

| Decision | Options | Effect |
|---|---|---|
| Approval | auto / manual | manual adds `pending_approval`, `rejected` |
| Payment | none / deposit / full | adds `pending_payment`, `expired`, refund rules |
| Order | approve_then_pay / pay_then_approve | only when manual approval and payment both apply |
| Capacity | 1 / N seats / waitlist | seat counter; waitlist adds `waitlisted` |
| Reschedule | no / linked new booking | adds `rescheduled` |
| Attendance | tracked / not | adds `no_show` |

### Step 2: Pick the archetype
Map the domain to one of 5 archetypes (one-to-one professional, clinical, capacity/group, multi-party pipeline, on-site/resource) using `references/domain-archetypes.md`. It supplies defaults for duration, buffer, approval, deposit, reminders and special states, so most questions can be answered by assumption instead of by interrogating the user.

### Step 3: Compose the state machine
Start from the base lifecycle in `references/state-machine.md`, which also holds the initial-state table, the event names and the effect catalog. Add or remove states according to Step 1. Do not add a state that no feature needs: each is extra code, tests and another place for bookings to get stuck. Features marked `later` in the MVP scope (smart routing, multi-branch) get a hook only, no states.

### Step 4: Write the spec
Write `workflow.yaml` following `references/workflow-spec.md`; `assets/example-clinic.yaml` is a complete valid example to copy from. Reminders are scheduled relative to start time and cancelled when the booking leaves `confirmed`. Payment success is marked only after server-side verification with the gateway, and the callback is idempotent.

### Step 5: Validate
Run `python scripts/validate_workflow.py workflow.yaml --mermaid`. Fix every error; warnings are judgment calls to mention to the user. The validator checks dead ends, unreachable states, timeouts without a timeout transition, policy-to-state consistency, and the refund effect on the `pay_then_approve` reject path.

### Step 6: Present
Give a short summary: archetype, the decisions made, the Mermaid diagram, and a list titled "Assumptions to confirm" with every default chosen without asking. If the MCP is connected, offer to feed the result into `submit_business_requirements` and `generate_prd`.

## When to Use This Skill
- Designing or reviewing how reservations, appointments or bookings flow end to end
- Turning a business description into booking states, policies and events before generating a PRD or config
- Debugging a booking system where bookings get stuck, slots leak, or payments confirm twice

## When NOT to Use This Skill
- UI/UX design of the booking pages or admin panel (this skill stops at the workflow)
- Wiring a specific SMS or payment provider's API (this skill only decides where those effects fire)
- Calendar availability computation (working hours, exceptions) beyond the capacity and hold rules defined here

## Related Skills
No sibling skills exist in this repository yet. Natural neighbours to add and link here later: payment-gateway integration, SMS reminder templates, and webhook/n8n contract design.

## Implementation Resources
The archetype defaults are in [domain-archetypes](references/domain-archetypes.md), the lifecycle and event catalog in [state-machine](references/state-machine.md), and the exact schema in [workflow-spec](references/workflow-spec.md). Validation and diagram rendering run through [validate_workflow.py](scripts/validate_workflow.py), which needs only Python and PyYAML.

## Metrics & Success Criteria
- `validate_workflow.py` reports 0 errors on the produced spec
- Every default chosen without asking appears in "Assumptions to confirm"
- No state in the spec exists without a feature or policy that requires it
- The user can state, in one sentence, what happens to a booking that is never approved or never paid
