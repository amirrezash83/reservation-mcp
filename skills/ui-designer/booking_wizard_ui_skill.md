---
name: booking-wizard-ui
title: "Booking Wizard UI"
description: "Use this skill to design, specify, or generate the customer-facing multi-step booking UI and UX aligned with the React BookingApp architecture and reservation-workflow-designer state machine (workflow-spec.md, state-machine.md, domain-archetypes.md). Dynamically adapts wizard step count and active steps per domain archetype (A-E), covering Category, Service, Dynamic Questions, DateTime/Seats, Payment, and Confirmation, conditional step skipping, session persistence, Jalali date/time display over UTC storage, and workflow state alignment. Trigger on any request about booking frontend, customer booking UI, wizard steps, or UI/UX specification during Reservation Builder MCP discovery and generation."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "booking", "frontend", "ui-ux", "wizard", "rtl", "react", "mcp"]
---

## Overview

This skill defines the customer-facing frontend architecture, component contracts, and UI/UX specification for the reservation system. It bridges the backend state machine from `reservation-workflow-designer` (`workflow.yaml`, `state-machine.md`, `domain-archetypes.md`) with the React `BookingApp` wizard (`CategorySelection`, `ServiceSelection`, `QuestionStep`, `DateTimeSelection`, `PaymentSelection`, `ConfirmationStep`), **dynamically adjusting the number and sequence of wizard steps based on the domain archetype (`A..E`) and service policies**, and producing a structured `frontend-spec.yaml` consumable by `submit_business_requirements`, `generate_prd`, and frontend coding agents.

## Problem Statement

Customer booking interfaces break when a rigid, one-size-fits-all step count is forced onto every business model—or when UI flows drift from backend workflow rules: showing category/service pickers for a single-meeting-type executive calendar, showing date/time pickers for fixed-schedule events, forcing payment screens on free services or `approve_then_pay` flows, showing "Confirmed" when the booking is actually in `pending_approval` or `pending_payment`, losing session state on refresh, reading stale React state after async updates, or displaying raw UTC timestamps instead of localized Jalali dates. This skill standardizes archetype-driven wizard composition, conditional routing, dynamic form controls, and workflow status mappings before frontend code is generated.

## Key Concepts

* **Archetype-Driven Step Composition (`A..E`)**: The wizard does not hardcode a fixed 6-step count; `ProgressSteps` and active step routes scale dynamically from **3 to 6 steps** depending on the domain archetype (`domain-archetypes.md`), category/service structure, `fixed_date_time`, and `policies.payment`:
  * **Archetype A — One-to-One Professional** (`sales`, `customer_support`, `higher_education`, `human_resources`, `c_suite`, `professional_services`, `law`, `financial_services`, `software`): Typically **3–4 steps** (`Service/Topic` -> `DateTime` -> `Questions` -> `Confirmation`; adds `Payment` only for paid consultations like `law`/`financial_services`; skips `Category` when single-host/single-track).
  * **Archetype B — Clinical** (`healthcare`, `telehealth`): Typically **5–6 steps** (`Category/Specialty` -> `Service/Visit Type` -> `Intake Questions` -> `DateTime` -> optional `Deposit Payment` -> `Confirmation`, with privacy-safe summaries and deferred telehealth video links).
  * **Archetype C — Capacity / Group Sessions** (`marketing`, `tutoring`, `fitness`, `travel`): Typically **4–5 steps** (`Category/Program` -> `Session/Package` -> `Questions` -> `DateTime/Seats` [skipped when `fixed_date_time: true` for scheduled webinars/tours] -> `Payment` -> `Confirmation`, surfacing seat count and `waitlisted` status).
  * **Archetype D — Multi-Party / Pipeline Scheduling** (`talent_acquisition`, `hiring_marketplace`): Typically **3–4 steps** (`Stage/Role Selection` -> `Collective DateTime` -> `Candidate Questions` -> `Confirmation`; `Payment` is omitted, reschedule is first-class, and subsequent stages unlock after prior stage `completed`).
  * **Archetype E — On-Site / Resource-Based Services** (`beauty_wellness`, `real_estate`, `home_auto_services`): Typically **5–6 steps** (`Category` -> `Service/Resource` -> `Location & Intake Questions` -> `DateTime` -> optional `Deposit Payment` -> `Confirmation`, enforcing `"location"`/`"photo"` fields and `pending_approval` routing checks for on-site visits).
* **Conditional Step Skipping within an Archetype**:
  * Single-category businesses omit `CategorySelection` and start directly at `ServiceSelection`.
  * `fixed_date_time === true` pre-populates `selectedDate` (`fixed_dates[0]`) and `selectedTime` (`fixed_time`), omitting `DateTimeSelection`.
  * `policies.payment === "none"` or `(servicePrice ?? 0) <= 0` omits `PaymentSelection` and submits `createReservation` directly with `payment_method: "none"`.
  * Under `policies.approval === "manual"` and `policies.order === "approve_then_pay"`, initial state is `pending_approval`; `PaymentSelection` is deferred until host approval triggers `pending_payment`.
* **Session & Payload Resilience**: Persists `session_id` in `sessionStorage` (`booking_session_${businessId}`) via `createBookingSession`; passes fresh `answers` or `date`/`time` arguments directly into immediate API calls (`finalizeReservation` / `createReservation`) to avoid stale React `setState` closures.
* **Dynamic Service Questions (`ServiceQuestion`)**: Renders intake forms from service config supporting `"text"`, `"textarea"`, `"options"`, `"select"`, `"photo"`, `"file"`, `"date"`, `"time"`, and `"location"` with `options[]` and `required` validation, outputting `QuestionAnswer[]` (`{ question, answer }`).
* **Workflow & State Alignment (`state-machine.md` & `workflow-spec.md`)**:
  * `ConfirmationStep` reflects the exact initial state from `workflow.yaml`: `confirmed`, `pending_payment` (with `hold_ttl_minutes.payment` countdown), `pending_approval` (with `hold_ttl_minutes.approval` notice), or `waitlisted`.
  * Backend payloads exchange UTC ISO timestamps; frontend displays `calendar: jalali` (or `gregorian` per `workflow.yaml`) in `workflow.timezone` (`Asia/Tehran` default) with `week_start: saturday` and `weekend: [friday]`.
* **RTL & Styling Foundation**: Root `.booking-app` uses `dir="rtl"` and combines Bootstrap 5 (`bootstrap/dist/css/bootstrap.min.css`) with custom theme tokens (`index.css`).

## Implementation Guide

Reply in the user's language (usually Persian), keeping component names, TypeScript interfaces, state keys, workflow state ids, and YAML fields in English so they stay consistent with `BookingApp` and `workflow.yaml`.

### Step 1: Collect Inputs & Determine Archetype Step Blueprint

Read existing project context from Reservation Builder MCP (`business_requirements`, `get_feature_catalog`) and `workflow.yaml` (generated by `reservation-workflow-designer` using `workflow-spec.md`, `state-machine.md`, and `domain-archetypes.md`). Ask at most 3 focused UI/UX questions at once (branding/theme tokens, standalone vs. embed mode, custom intake question needs); assume sensible defaults for the rest and list them under "Assumptions to confirm".

| Archetype (`domain-archetypes.md`) | Typical Step Count | Default Active Steps | Key UI & Policy Rules |
| :--- | :--- | :--- | :--- |
| **A. One-to-One Professional** | 3–4 steps | `Service` -> `DateTime` -> `Questions` -> (`Payment`) -> `Confirmation` | Skip `Category` if single-track; include `Payment` only when `policies.payment != none` (`approve_then_pay` defers payment) |
| **B. Clinical** | 5–6 steps | `Category/Specialty` -> `Service` -> `Questions` -> `DateTime` -> (`Payment`) -> `Confirmation` | Pre-visit intake form; privacy-safe confirmation (no diagnosis/reason); telehealth video link shown near start time |
| **C. Capacity / Group** | 4–5 steps | (`Category`) -> `Session/Package` -> `Questions` -> (`DateTime/Seats`) -> (`Payment`) -> `Confirmation` | Skip `DateTime` when `fixed_date_time: true`; show remaining seats and `waitlisted` promotion window (`capacity.waitlist: true`) |
| **D. Multi-Party / Pipeline** | 3–4 steps | `Stage/Role` -> `Collective DateTime` -> `Questions` -> `Confirmation` | No `Payment` step; show multi-host availability; surface `reschedule` prominently and link `pipeline_id` stages |
| **E. On-Site / Resource** | 5–6 steps | `Category` -> `Service/Resource` -> `Questions (Location)` -> `DateTime` -> (`Payment`) -> `Confirmation` | Require `"location"`/`"photo"` questions for on-site visits; default to `pending_approval` confirmation state |

### Step 2: Map Dynamic Wizard Routing & Back-Navigation Rules

Compute the ordered `activeSteps` array dynamically from the archetype blueprint and service/policy flags (`hasCategories`, `fixedDateTime`, `requiresPayment`), and pass the resulting active step list and index to `ProgressSteps`:

* **Category Step (`CategorySelection`)**: Included only when `hasCategories === true`. Selecting a category resets downstream fields (`serviceId`, `serviceName`, `servicePrice`, `serviceDuration`, `service`, `questionAnswers: []`, `selectedDate`, `selectedTime`, `paymentMethod`, `fixedDateTime: false`), ensures a UUID `session_id` in `sessionStorage` (`booking_session_${businessId}`), calls `createBookingSession` (`current_step: "service_selection"`), and advances to the next active step.
* **Service Step (`ServiceSelection`)**: Sets `ServiceConfig`, derives `fixedDateTime = service.fixed_date_time === true` and `servicePrice = service.price ?? 0`. If `fixedDateTime`, pre-fills `selectedDate` (`fixed_dates[0]`) and `selectedTime` (`fixed_time`). Calls `createBookingSession` (`current_step: "questions"`), and advances to `QuestionStep` (or `DateTimeSelection` first in Archetype A/D when configured).
* **Questions Step (`QuestionStep`)**: Validates `Array.isArray(answers)` and stores `QuestionAnswer[]`.
  * If `DateTimeSelection` is inactive (`fixedDateTime === true`) and `PaymentSelection` is inactive (`servicePrice <= 0` or `approve_then_pay` deferred): calls `finalizeReservation("none", answers)` straight to `ConfirmationStep`.
  * If `DateTimeSelection` is inactive and `PaymentSelection` is active: advances directly to `PaymentSelection`.
  * Otherwise: advances to `DateTimeSelection`.
* **Date & Time Step (`DateTimeSelection`)**: Rendered only when `fixedDateTime !== true`. Displays localized Jalali/Gregorian dates (`week_start: saturday`, `weekend: [friday]`) and available slots (`capacity.seats_per_slot` / waitlist indicator).
  * If `PaymentSelection` is inactive (`servicePrice <= 0` or deferred): submits `createReservation` directly with `payment_method: "none"` and fresh `date`/`time`, then advances to `ConfirmationStep`.
  * Otherwise: advances to `PaymentSelection`.
* **Payment Step (`PaymentSelection`)**: Rendered only when `(servicePrice ?? 0) > 0` and payment is collected upfront (`auto` or `pay_then_approve`). Shows deposit vs. full amount (`policies.payment`), active providers (ZarinPal, Zibal, SnappPay, DigiPay), and `hold_ttl_minutes.payment` countdown. Invokes `finalizeReservation(paymentMethod)` -> `ConfirmationStep`.
* **Confirmation Step (`ConfirmationStep`)**: Rendered when `reservation` is present. Displays `Reservation` summary (`id`, `status`, `serviceName`, `customerName`, `date`, `time`, `questionAnswers`, `paymentStatus`, `paymentMethod`, `servicePrice`, `serviceDuration`) with state-accurate messaging (`confirmed`, `pending_approval`, `pending_payment`, or `waitlisted`). `onBookAnother` and `onHome` remove `booking_session_${businessId}` from `sessionStorage` and reset state to the first active step.
* **Back Transitions**: Always resolve `prevStep = activeSteps[currentIndex - 1]` so skipped steps (such as `CategorySelection` or `DateTimeSelection`) are never landed on when navigating backward.

### Step 3: Specify Dynamic Question Controls & Feedback States

For every `ServiceQuestion.type`, define the UI component, mobile input mode, and `required` validation rule:

* `"text"` & `"textarea"`: Single-line and multi-line RTL inputs.
* `"options"` & `"select"`: Radio/pill selection cards or dropdown populated from `options[]`.
* `"photo"` & `"file"`: Upload controls with preview, allowed MIME types, and file size feedback.
* `"date"` & `"time"`: Localized Jalali/Gregorian date picker and time picker.
* `"location"`: Address text + map/pin input (critical for Archetype E on-site services).

Define standard UI feedback states:

* **Error Banner**: `.alert.alert-danger` (`role="alert"`) cleared on step transitions and `handleBookAnother`.
* **Loading Overlay**: `.booking-loading` (`role="status"`) with `.spinner-border` (`aria-hidden="true"`) and `.visually-hidden` (`"در حال پردازش..."`).
* **Async State Guardrail**: Always pass fresh `answers` or `date`/`time` arguments explicitly to immediate submission handlers (`finalizeReservation` / `createReservation`) rather than reading stale `booking` state right after `updateBooking`.

### Step 4: Output the Frontend & Design Specification

Produce a structured specification (`frontend-spec.yaml` + component/UI summary) covering:

1. Selected archetype (`A..E`), computed `activeSteps` list, total step count, skip conditions (`hasCategories`, `fixed_date_time`, `price <= 0`, `approve_then_pay`), `ProgressSteps` configuration, and `activeSteps`-based back-navigation map.
2. Theme tokens, RTL layout (`dir="rtl"`), Bootstrap 5 + custom CSS (`index.css`) overrides, and standalone vs. embed responsive breakpoints.
3. Question field catalog (`ServiceQuestion.type`) and Confirmation status/UI mapping aligned with `state-machine.md`.

### Step 5: Present & Sync with MCP

Present a concise summary of the archetype-specific wizard steps, UI/UX architecture, visual direction, and "Assumptions to confirm". Offer to feed the specification into `submit_business_requirements`, `generate_prd`, and `generate_reservation_config`.

## When to Use This Skill

* Designing or specifying the customer-facing booking UI/UX during Reservation Builder MCP discovery
* Adapting the wizard step count and step sequence to a specific business archetype (`domain-archetypes.md`)
* Aligning frontend wizard steps, payment screens, Jalali date pickers, and confirmation states with `workflow.yaml` and `state-machine.md`

## When NOT to Use This Skill

* Designing backend booking state machines, slot locking concurrency, or refund rules (use `reservation-workflow-designer`)
* Admin dashboard layouts, calendar/table management views, or staff permission UIs
* Implementing backend payment gateway webhooks or SMS provider adapters

## Related Skills

* [reservation-workflow-designer](../reservation-workflow-designer/SKILL.md): Defines the backend state machine (`state-machine.md`), domain archetype defaults (`domain-archetypes.md`), approval-vs-payment order, slot hold TTLs, and `workflow.yaml` schema (`workflow-spec.md`) that this wizard consumes.

## Implementation Resources

* Reference Wizard Architecture: React `BookingApp` (`CategorySelection`, `ServiceSelection`, `QuestionStep`, `DateTimeSelection`, `PaymentSelection`, `ConfirmationStep`, `ProgressSteps`)
* Booking API Client: `createBookingSession` and `createReservation` (`../api/booking`)
* Workflow Contracts: `workflow-spec.md`, `state-machine.md`, and `domain-archetypes.md` from `reservation-workflow-designer`
* Styling Foundation: RTL Bootstrap 5 (`bootstrap/dist/css/bootstrap.min.css`) + custom theme layer (`index.css`)

## Metrics & Success Criteria

* Active step count and `ProgressSteps` match the domain archetype (`A..E`) and policy flags with zero dead or unreachable steps
* Every conditional branch (`hasCategories`, `fixed_date_time`, `price <= 0`, `approve_then_pay`, `pay_then_approve`) resolves forward and backward via `activeSteps` without dead ends
* All 9 `ServiceQuestion.type` variants are accounted for in the UI specification
* Confirmation states and payment/TTL indicators match `state-machine.md` and `workflow.yaml` with zero conflicting states
* Every default UI/UX choice made without asking is listed under "Assumptions to confirm"