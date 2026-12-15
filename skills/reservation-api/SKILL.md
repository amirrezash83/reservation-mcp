---
name: reservation-api
title: "Reservation FastAPI Runtime & Contract Designer"
description: "Use this skill to design, validate, and scaffold the FastAPI HTTP/REST layer for a reservation system: booking session tracking, idempotent reservation creation, initial state & TTL resolution from workflow.yaml, slot/capacity locking handoff, cancellation/refund cutoff checks, linked rescheduling (rescheduled_from), payment/OAuth/webhook endpoints, and UTC-to-Jalali presentation formatting. Produces a validated api-spec.yaml cross-checked against workflow.yaml, database.yaml, payment.yaml, admin-panel.yaml, and deploy.yaml, plus a reference FastAPI router and validator script. Trigger on any request about FastAPI endpoints, reservation REST API, booking API contracts, cancel/reschedule endpoints, or when Reservation Builder MCP scaffolds the backend runtime, even if phrased as 'ای‌پی‌آی رزرو', 'اندپوینت رزرو', 'بک‌اند فست‌اپی' or 'reservation api'."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "fastapi", "rest-api", "idempotency", "workflow", "reschedule", "cancel", "mcp"]
---

## Overview
This skill designs and validates the HTTP/API layer of a reservation system built on FastAPI and Pydantic v2. It aligns the customer-facing booking wizard (`BookingApp`), workflow state machine (`workflow.yaml`), PostgreSQL locking/outbox layer (`database.yaml`), payment gateways (`payment.yaml`), admin panel RBAC (`admin-panel.yaml`), and deployment/callback paths (`deploy.yaml`) into a validated `api-spec.yaml` and a reference FastAPI router skeleton.

## Problem Statement
Reservation APIs fail in predictable ways when built without a strict contract: duplicate requests or double-clicks create multiple bookings or double-charge customers, initial booking states ignore `approval` + `payment` + `order` (`approve_then_pay` vs `pay_then_approve`), cancellations skip cutoff/refund policy rules, rescheduling mutates the old booking instead of creating a linked booking (`rescheduled_from_id`), callback URLs drift from what payment gateways or Google OAuth expect, and raw UTC timestamps leak into Persian UI responses without `Asia/Tehran` / Jalali formatting rules.

## Key Concepts
- **Idempotency via `Idempotency-Key` & `session_id`**: mutating endpoints (`POST /reservations`, `POST /reservations/{id}/cancel`, `POST /reservations/{id}/reschedule`, and gateway callbacks) honor `Idempotency-Key` (and `session_id` tracking) so retries never create duplicate holds, charges, or outbox rows.
- **Policy-driven initial state & hold TTL**: initial state (`confirmed`, `pending_payment`, `pending_approval`) and `hold_expires_at_utc` are computed from `workflow.yaml` (`approval`, `payment`, `order`, `hold_ttl_minutes`), never trusted from client input.
- **Transactional execution & outbox emission**: booking creation, cancellation, and rescheduling execute inside an atomic database transaction (`database.yaml`) that acquires slot/seat locks, updates state, writes `booking_state_history`, and enqueues `outbox_events`.
- **Linked reschedule semantics**: `POST /reservations/{id}/reschedule` creates a new booking linked via `rescheduled_from_id`; the prior booking moves to `rescheduled` and releases its slot only when the replacement booking reaches `confirmed`.
- **Canonical callback & webhook routes**: payment callbacks (`/api/v1/payments/callback/{provider}`), Google OAuth (`/api/v1/integrations/google/callback`), and inbound automation hooks (`/api/v1/webhooks/inbound`) match `deploy.yaml` and `secrets-and-callbacks.md`.
- **UTC storage, localized presentation**: internal queries, holds, and audit logs use UTC; localized Jalali/Gregorian strings (`Asia/Tehran`) are formatted consistently at the API response layer.

## Implementation Guide
Reply in the user's language (usually Persian), keeping HTTP methods, URL paths, schema field names, event names, and enum values in English `snake_case` / `kebab-case`.

### Step 1: Collect inputs
Read `workflow.yaml` and any existing `database.yaml`, `payment.yaml`, `admin-panel.yaml`, and `deploy.yaml` in the workspace. Ask at most 3 focused questions only if not already implied by those specs:

| Decision | Options | Effect on `api-spec.yaml` |
|---|---|---|
| API prefix & auth mode | `/api/v1` + public session / JWT / API key | Sets route prefix, rate-limiting, and auth requirements per endpoint group |
| Availability & slot endpoint | enabled (`GET /availability`) / external calendar | Configures slot calculation with buffers, exceptions, and `seats_per_slot` |
| Cancel & reschedule policy enforcement | strict cutoff + refund rules / host-assisted | Configures `/cancel` cutoff check and `/reschedule` linked booking behavior |
| Callback & webhook exposure | payment callbacks + Google OAuth + inbound n8n/CRM | Enables exact callback/webhook routes and HMAC signature verification |
| Localization & date format | UTC ISO + Jalali (`Asia/Tehran`) display fields | Sets timezone/calendar formatting rules on API responses |

Record every unasked choice in `assumptions`.

### Step 2: Derive routes, contracts & guards
Use `references/endpoints-and-contracts.md` to map required routes (`booking-sessions`, `availability`, `reservations`, `cancel`, `reschedule`, `payments/callback/{provider}`, `integrations/google/callback`, `webhooks/inbound`, `healthz`) and request/response schemas. Use `references/idempotency-and-errors.md` to attach idempotency keys, concurrency conflict handling (`409 Conflict` on double-booking / invalid state transition), cutoff/refund rules, and error envelopes.

### Step 3: Write `api-spec.yaml`
Follow `references/api-spec.md` (`assets/example-api.yaml` is a complete valid example). Ensure:
- `api.prefix` and `api.timezone` / `api.calendar` align with `workflow.yaml` and `deploy.yaml`.
- Every enabled workflow capability (`payment != none`, `reschedule.allowed`, `google_calendar`, `webhooks`, `admin_panel`) has its corresponding route and guard enabled.
- All mutating routes declare `idempotency_required` or `idempotency_header`.

### Step 4: Validate
Run:
```bash
python scripts/validate_api_spec.py api-spec.yaml --workflow workflow.yaml
```
(Optionally pass `--database database.yaml --payment payment.yaml --deploy deploy.yaml` to cross-check routes, states, callback paths, and timezone/calendar settings.) Fix every error (`exit code 1`). Warnings flag missing idempotency headers, unauthenticated admin/webhook endpoints, or callback URL mismatches.

### Step 5: Present & Handoff
Summarize: exposed API endpoints & request/response contracts, initial-state & cancellation/reschedule rules, callback/webhook routes, and "Assumptions to confirm". Offer to wire the generated FastAPI router into the runtime service (`reservation-database` repository and `reservation-deployment` container).

## When to Use This Skill
- Designing or reviewing FastAPI endpoints, Pydantic schemas, or HTTP status/error contracts for a reservation system
- Aligning backend booking routes with `BookingApp` (`createBookingSession`, `createReservation`) and `workflow.yaml`
- Specifying idempotency keys, double-booking conflict responses (`409`), cancellation cutoffs, rescheduling, or payment callbacks

## When NOT to Use This Skill
- Defining core state machine transitions, TTL policies, or domain archetypes from scratch (use `reservation-workflow-designer`)
- Designing PostgreSQL tables, exclusion constraints, or SQLAlchemy models (use `reservation-database`)
- Designing customer wizard UI steps or admin RBAC layouts (use `booking-wizard-ui` or `reservation-admin-panel`)

## Related Skills
- `reservation-workflow-designer`: supplies `workflow.yaml` states, approval/payment order, hold TTLs, and cancellation/reschedule cutoffs.
- `reservation-database`: provides SQLAlchemy models, `EXCLUDE USING gist` / row locks, and atomic `outbox_events` writes invoked by API handlers.
- `reservation-payment-handler` & `reservation-deployment`: define gateway callback paths (`https://{domain}/api/v1/payments/callback/{provider}`), OAuth redirects, and `/healthz`.
- `booking-wizard-ui` & `reservation-admin-panel`: consume these REST endpoints from the customer wizard and operator dashboard.

## Implementation Resources
- Endpoints, schemas, and workflow mapping: [endpoints-and-contracts.md](references/endpoints-and-contracts.md)
- Idempotency, conflict codes, and error handling: [idempotency-and-errors.md](references/idempotency-and-errors.md)
- Schema and validation rules: [api-spec.md](references/api-spec.md)
- Complete example config: [example-api.yaml](assets/example-api.yaml)
- Reference FastAPI router skeleton: [reservation_router.py](assets/reservation_router.py)
- Spec validator: [validate_api_spec.py](scripts/validate_api_spec.py)

## Metrics & Success Criteria
- `validate_api_spec.py` exits with `0` errors when cross-checked against `workflow.yaml` and active specs
- Every mutating endpoint (`POST /reservations`, `/cancel`, `/reschedule`, and gateway callbacks) defines idempotency and conflict (`409`) handling
- Initial booking states and hold expirations derive strictly from `workflow.yaml` policies
- Callback and OAuth route paths match `secrets-and-callbacks.md` / `deploy.yaml`
