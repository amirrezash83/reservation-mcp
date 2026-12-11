---
name: reservation-admin-panel
title: "Reservation Admin Panel Designer"
description: "Use this skill to design and validate the operator/admin panel and staff workspace for a reservation system: role-based access control (owner, manager, staff, receptionist), state-driven booking actions aligned with workflow.yaml (approve, reject, check-in, no-show, cancel, reschedule, manual booking), calendar & table views, availability/exception overrides, Jalali/Tehran time handling, audit logging, and PII masking. Produces a validated admin-panel.yaml cross-checked against workflow.yaml plus a reference RBAC/action engine skeleton. Trigger on any request about admin dashboard, operator panel, staff schedule management, booking approval/no-show actions, or when Reservation Builder MCP discovery sets admin panel requirements, even if phrased as 'پنل ادمین', 'داشبورد مدیریت', 'مدیریت نوبت‌ها' or 'admin dashboard'."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "admin-panel", "rbac", "dashboard", "calendar", "audit-log", "workflow"]
---

## Overview
This skill designs and validates the administrative and staff management surface of a reservation system: who can see what, which state transitions each role can trigger, how calendar/table views behave across the 5 domain archetypes (`A`–`E`), how staff schedules and overrides work, and how PII and audit logs are enforced. It outputs a validated `admin-panel.yaml` cross-checked against `workflow.yaml` along with a reference RBAC/action skeleton.

## Problem Statement
Admin panels fail in predictable ways when designed ad hoc: buttons appear for invalid transitions (e.g., marking `no_show` on an unconfirmed booking, or rejecting under `pay_then_approve` without triggering a deposit refund), staff members see or edit other practitioners' private medical/intake notes, manual walk-in bookings bypass capacity or buffer rules, Jalali/UTC date boundaries misalign daily agendas, and destructive actions (cancellations, refunds, schedule overrides) leave no audit trail. Defining roles, views, permissions, and state-action guards as validated data eliminates these bugs before UI generation.

## Key Concepts
- **State-driven actions (single source of truth)**: every admin action (`approve`, `reject`, `cancel`, `reschedule`, `complete`, `mark_no_show`, `manual_book`, `promote_waitlist`) maps directly to a valid transition in `workflow.yaml` and runs through the same state machine and side effects (`release_slot`, `refund_deposit`, `send_sms:*`, `emit_webhook`).
- **Role-Based Access Control (RBAC) with ownership scope**: roles (`owner`, `admin`, `receptionist`, `staff`) separate tenant-wide configuration from day-to-day desk operations and own-schedule visibility (`scope: all | own | assigned_branch`).
- **Archetype-adapted primary views**: `A` (1:1 professional) and `B` (clinical) default to practitioner day/week calendar + arrival queue; `C` (capacity/group) defaults to session roster + seat/waitlist counter; `D` (multi-party pipeline) defaults to candidate pipeline board + interview slots; `E` (on-site/resource) defaults to resource/technician timeline + dispatch map/address list.
- **Privacy & PII masking by role**: clinical or sensitive intake answers (`reason`, `diagnosis`, `national_id`) are masked (`***`) for front-desk `receptionist` roles unless explicitly permitted, and every reveal is audit-logged.
- **Manual bookings obey engine invariants**: desk/phone bookings created by admins still check capacity, buffers, and hold rules (with an explicit, audited `allow_override` flag only for `owner`/`admin`).
- **Immutable audit log**: every state transition, refund trigger, PII reveal, manual override, and availability change records `actor_id`, `actor_role`, `booking_id`, `action`, `from_state`, `to_state`, `reason`, and UTC timestamp.
- **Calendar & timezone consistency**: UI renders Jalali (`Asia/Tehran`, week starting Saturday, Friday weekend) when `workflow.calendar == jalali`, while all API payloads and audit records store UTC ISO timestamps.

## Implementation Guide
Reply in the user's language (usually Persian), keeping role ids, view ids, action ids, and permission keys in English `snake_case`.

### Step 1: Collect inputs
Read `workflow.yaml` (if present) and what is already known from Reservation Builder MCP discovery (`domain`, `archetype`, `approval`, `payment`, `order`, `capacity`, `track_no_show`, multi-staff vs. solo). Ask at most 3 focused questions only for decisions not already implied by the workflow:

| Decision | Options | Effect on `admin-panel.yaml` |
|---|---|---|
| Operator structure | solo / desk + staff / multi-role team | Enables `receptionist` & `staff` roles and `own` vs `all` scoping |
| Primary workspace view | calendar / table / roster / kanban | Sets default view and bulk-action layout per archetype |
| Staff self-management | view-only / manage own hours & time-off | Grants `availability.manage_own` and `out_of_office` overrides |
| Manual & override booking | standard rules / audited overbooking | Enables `booking.manual_create` and optional `booking.override_capacity` |
| PII & intake visibility | full / masked for front desk | Enables `pii.mask_sensitive` and `pii.reveal_audited` |
| Reporting & audit depth | basic KPIs / full analytics + audit log | Configures `insights` widgets and `audit_log` retention |

Record every unasked choice in `assumptions`.

### Step 2: Apply archetype & workflow defaults
Use `references/archetype-views.md` to select default navigation, KPI cards, list columns, and detail drawer tabs for archetype `A`–`E`. Derive the exact action matrix from `workflow.yaml` using `references/rbac-actions.md`:
- If `policies.approval == manual`, expose `approve` and `reject` on `pending_approval`.
- If `policies.order == pay_then_approve`, bind `reject` confirmation modal to a mandatory refund warning (`refund_deposit`).
- If `policies.track_no_show == true`, expose `mark_no_show` on `confirmed` bookings past start time.
- If `policies.capacity.waitlist == true`, expose `promote_waitlist` and seat counter controls.

### Step 3: Write `admin-panel.yaml`
Follow `references/admin-spec.md` (`assets/example-admin.yaml` is a complete valid example). Ensure:
- Every action in `actions` references a valid `from_states` list and `target_event` present in `workflow.yaml`.
- Roles follow least privilege (`staff` defaults to `scope: own` unless collaborative).
- RTL (`dir: rtl`) and `jalali` calendar settings match `workflow.yaml`.

### Step 4: Validate
Run:
```bash
python scripts/validate_admin_spec.py admin-panel.yaml --workflow workflow.yaml
```
Fix every error (`exit code 1`). Warnings highlight UX or security trade-offs (e.g., `receptionist` viewing unmasked clinical intake notes, or `staff` allowed to issue refunds) to confirm with the user.

### Step 5: Present
Summarize: selected archetype workspace, active roles & permissions matrix, state-action transitions exposed in the UI, and "Assumptions to confirm". Offer to pass the validated spec into `submit_business_requirements` and `generate_prd` / `generate_architecture`.

## When to Use This Skill
- Designing the admin dashboard, receptionist desk view, or practitioner/staff portal for a reservation system
- Defining role permissions, booking action buttons, availability overrides, and audit logging rules
- Cross-checking admin UI capabilities against `workflow.yaml` states and policies before generating frontend/backend code

## When NOT to Use This Skill
- Customer-facing multi-step booking wizard UX (use `booking-wizard-ui`)
- Core state machine transitions, TTLs, or domain policy invention (use `reservation-workflow-designer`)
- SMS template formatting or provider API wiring (use `reservation-sms-gateway`)

## Related Skills
- `reservation-workflow-designer`: supplies `workflow.yaml` states, events, approval/payment order, and domain archetype (`A`–`E`).
- `booking-wizard-ui`: customer-facing counterpart whose submitted `questionAnswers`, `fixedDateTime`, and `paymentStatus` surface in the admin booking drawer.
- `reservation-sms-gateway`: consumes `send_sms:*` effects triggered by admin actions (`approve`, `reject`, `cancel`, `manual_book`).

## Implementation Resources
- Workspace layouts and archetype defaults: [archetype-views.md](references/archetype-views.md)
- Role matrix and workflow-bound actions: [rbac-actions.md](references/rbac-actions.md)
- Schema and validation rules: [admin-spec.md](references/admin-spec.md)
- Complete example config: [example-admin.yaml](assets/example-admin.yaml)
- Reference RBAC & action guard skeleton: [admin_guard.py](assets/admin_guard.py)
- Spec validator: [validate_admin_spec.py](scripts/validate_admin_spec.py)

## Metrics & Success Criteria
- `validate_admin_spec.py` exits with `0` errors when cross-checked against `workflow.yaml`
- Zero orphan UI actions: every state-changing button maps to a legal `workflow.yaml` transition
- Every sensitive field (`diagnosis`, `reason`, `national_id`, `phone`) has an explicit visibility/masking rule per role
- All unasked defaults are explicitly listed under `assumptions`
