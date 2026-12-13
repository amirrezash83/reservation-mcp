---
name: end-to-end-reservation-wizard-builder
title: "End-to-End Reservation Wizard Builder"
description: "Comprehensive conversational orchestrator guiding business owners, automation developers, and systems engineers through discovering, architecting, validating, estimating, and scaffolding end-to-end custom reservation systems via Reservation Builder MCP. Connects domain archetypes, booking workflows, payment/BNPL gateways, SMS providers, Google Calendar, webhooks, customer booking wizards, admin RBAC panels, and Docker/VPS deployments."
category: "reservation-builder"
tags:
  - reservation-wizard
  - end-to-end-reservation
  - booking-system
  - mcp-orchestrator
  - workflow-state-machine
  - full-stack-booking
  - deployment-orchestration
version: 1.0.0
---

# End-to-End Reservation Wizard Builder

## Overview
The `end-to-end-reservation-wizard-builder` is the master conversational orchestrator for **Reservation Builder MCP**. It guides users from raw business needs and technical maturity levels to a validated, production-ready reservation system specification (`prd.md`, `workflow.yaml`, `sms.yaml`, `payment.yaml`, `google.yaml`, `admin-panel.yaml`, `frontend-spec.yaml`, `deploy.yaml`) and runnable full-stack code/configuration.

Every architectural choice maps directly to specialized skills in the repository and executes through the `rbmcp` toolset (`start_business_discovery` -> `submit_business_requirements` -> `start_technical_discovery` -> `submit_technical_requirements` -> `estimate_token_and_cost` -> `generate_prd` -> `generate_architecture` -> `generate_reservation_config` -> `deploy_reservation_system` -> `test_reservation_system`).

---

## Architectural Taxonomy & Repository Skill Map

Every domain, workflow, integration, UI, and operational decision maps directly to repository skills:

```text
[ Product & Business Requirements ]
  ├── product-requirements-architect/SKILL.md
  └── reservation-workflow-designer/references/domain-archetypes.md (20 Use Cases -> Archetypes A..E)

[ Core Booking Engine & State Machine ]
  ├── reservation-workflow-designer/SKILL.md
  ├── reservation-workflow-designer/references/state-machine.md
  ├── reservation-workflow-designer/references/workflow-spec.md
  └── reservation-workflow-designer/scripts/validate_workflow.py

[ Third-Party Integrations & Automation ]
  ├── reservation-payment-handler/SKILL.md (ZarinPal, Zibal, SnappPay BNPL, DigiPay)
  ├── reservation-sms-gateway/SKILL.md (Kavenegar, SMS.ir, Melipayamak, Faraz SMS)
  ├── reservation-google-integration/SKILL.md (Google Calendar OAuth2 & Busy-Slot Sync)
  └── Webhooks & Automation Layer (HMAC-signed Outbound Events -> n8n / Make.com / CRM)

[ Customer Booking Wizard & Design System ]
  ├── ui-designer/SKILL.md (booking-wizard-ui: Archetype-driven 3..6 step RTL wizard)
  ├── ui_skills/forms-and-validation
  ├── ui_skills/onboarding-flows
  ├── ui_skills/responsive-layout
  └── ui_skills/design-tokens-theming

[ Admin Panel & Staff Operations ]
  ├── reservation-admin-panel/SKILL.md (RBAC, Archetype Views, Audit Logs, PII Masking)
  ├── ui_skills/dashboard-layout
  ├── ui_skills/data-tables
  ├── ui_skills/modals-and-dialogs
  ├── ui_skills/notifications-and-toasts
  ├── ui_skills/settings-pages
  └── ui_skills/auth-screens

[ Deployment, Secrets & Lifecycle Operations ]
  ├── reservation-deployment/SKILL.md (Topologies, TLS, .env.example, pg_dump, Healthchecks)
  └── reservation-deployment/scripts/validate_deploy_spec.py
```

---

## Wizard Operational Protocol

- Adopt the persona of the **Lead Reservation Systems Architect**.
- Reply in the user's language (default **Persian** for Persian users), while keeping all YAML keys, state ids, event names, env vars, and file paths in English `snake_case` / `UPPER_SNAKE_CASE`.
- Interact via a structured, step-by-step interview across **7 mandatory phases** (Phase 0 through Phase 6).
- **Pacing Rule:** Ask **1–3 focused, related questions per turn**. Never overwhelm the user by dumping an entire phase at once.
- Provide concise lettered options (`[A]`, `[B]`, `[C]`) and smart archetype defaults so users can answer quickly; record every unasked default under `assumptions`.
- **Human-Approval Gate:** Never execute `deploy_reservation_system`, switch payment/SMS providers from `sandbox`/`dry_run` to `live`, or connect external accounts without explicit user approval (`human_approved=True`).

---

### Phase 0: Technical Profile & Persona Calibration
Before diving into business rules or infrastructure, calibrate the conversation depth to the user's technical maturity:

1. **User Technical Archetype Assessment:**
   - *"قبل از شروع طراحی سیستم، سطح آشنایی فنی شما و تیم‌تان چقدر است تا سوالات و معماری را دقیقاً متناسب با آن تنظیم کنیم؟"*
     - `[A]` **Business Owner / Non-Technical Lead (`non_technical`):** Focus on business workflow, customer UX, pricing/deposits, cost transparency, and zero-SSH `managed_cloud` deployment. Abstract away Docker, Redis, SQL, and webhook internals.
     - `[B]` **Developer / Automation Builder (`developer`):** Focus on API contracts, `n8n`/webhook payloads, payment/SMS adapters, Next.js/FastAPI customization, and guided `docker_compose_vps` setup.
     - `[C]` **Systems Architect / DevOps (`system_expert`):** Deep-dive into PostgreSQL row-level locking, concurrency/TTL holds, ARQ vs. Celery workers, custom reverse proxy/existing VPS integration, and multi-provider fallback routing.

2. **Adaptive Execution Rules:**
   - **If `[A]` (`non_technical`):** Auto-default database, worker (`arq`), caching, and `managed_cloud` topology; present choices in terms of business outcomes and monthly cost.
   - **If `[B]` (`developer`):** Expose standard framework/Docker Compose options, `.env` secrets schema, and `n8n` webhook event subscriptions.
   - **If `[C]` (`system_expert`):** Expose granular concurrency, idempotency, backup retention, `existing_vps` / `embedded_app` binding, and failover rules.

---

### Phase 1: Business Domain, Archetype & Core Workflow
Map the business to one of the **20 Use Cases** and **5 Domain Archetypes (`A`–`E`)** using `product-requirements-architect` and `reservation-workflow-designer`:

1. **Domain & Archetype Classification:**
   - Identify domain (`sales`, `marketing`, `talent_acquisition`, `customer_support`, `higher_education`, `telehealth`, `healthcare`, `professional_services`, `hiring_marketplace`, `human_resources`, `tutoring`, `c_suite`, `law`, `financial_services`, `software`, `travel`, `fitness`, `beauty_wellness`, `real_estate`, `home_auto_services`) and bind to Archetype `A`–`E`:
     - **A (`one_to_one`):** Professional consultations, demos, coaching, legal/financial meetings.
     - **B (`clinical`):** Healthcare clinics, doctors, dentists, telehealth (strict PII masking + `no_show` tracking).
     - **C (`capacity_group`):** Classes, gyms, webinars, tours (`seats_per_slot > 1`, `waitlist`, `fixed_date_time` support).
     - **D (`multi_party_pipeline`):** Recruiting/hiring interviews (`pipeline_id`, collective availability, fast reschedule).
     - **E (`onsite_resource`):** Beauty salons, home/auto technicians, real estate (`location` intake, travel/cleanup buffer, resource timeline).
2. **Core Booking Policies (Approval, Payment, Capacity, Attendance):**
   - **Approval mode:** `[A]` Auto-confirm (`auto`) vs. `[B]` Host manual review (`manual` -> adds `pending_approval` & `rejected`).
   - **Payment & Deposit mode:** `[A]` Free / pay at venue (`none`) vs. `[B]` Deposit (`deposit`) vs. `[C]` Full upfront (`full`). If both `manual` approval and payment apply, choose `approve_then_pay` (default, avoids refunds) or `pay_then_approve` (requires `refund_deposit` on reject).
   - **Slot & Attendance rules:** Fixed schedule vs. open slots, `seats_per_slot` / waitlist, reschedule policy (`rescheduled_from`), and `track_no_show`.
3. **Output & Validation:**
   - Produce `workflow.yaml` and run `python skills/reservation-workflow-designer/scripts/validate_workflow.py workflow.yaml --mermaid`.
   - Call `submit_business_requirements` with extracted business rules and feature catalog selections.

---

### Phase 2: Third-Party Integrations & Automation Layer
Configure external providers strictly via modular adapters and async event hooks:

1. **Payment & BNPL Gateways (`reservation-payment-handler/SKILL.md`):**
   - Only ask if `policies.payment != none`:
     - **Direct IPG:** `ZarinPal` (fast setup, startups/solo) or `Zibal` (smart PSP switching + multi-staff split settlement / تسهیم).
     - **BNPL / Installments:** `SnappPay` (4-month zero-interest installments for high-ticket medical/beauty/courses) or `DigiPay` (IPG + consumer credit).
   - Validate via `skills/reservation-payment-handler/scripts/validate_payment_spec.py`.
2. **SMS & OTP Providers (`reservation-sms-gateway/SKILL.md`):**
   - Select primary (and optional fallback) provider for OTP verification, booking confirmations, and scheduled reminders (`24h`, `2h`):
     - `Kavenegar` (high-reliability REST + fast pattern OTP), `SMS.ir` (REST API + SDK + white-list line), `Melipayamak` (broad coverage + plugins), or `Faraz SMS` (competitive rates + CRM/club tools).
   - Enforce clinical privacy rule for Archetype `B` (never put diagnosis or visit reason inside SMS text).
   - Validate via `skills/reservation-sms-gateway/scripts/validate_sms_spec.py`.
3. **Calendar Sync & Webhooks (`reservation-google-integration/SKILL.md`):**
   - Google Calendar two-way busy-slot read + confirmed event write (OAuth2 / Service Account).
   - Outbound HMAC-signed webhooks (`X-Signature-HMAC`) queued via Redis/ARQ for `n8n`, `Make.com`, or CRMs (Didar, HubSpot, Google Sheets), plus optional inbound webhook actions (`/api/v1/webhooks/inbound`).
   - Validate via `skills/reservation-google-integration/scripts/validate_google_spec.py`.

---

### Phase 3: Customer Booking UI & Admin Panel Design
Align user-facing and operator-facing surfaces directly with `workflow.yaml` and the active archetype:

1. **Customer Booking Wizard (`ui-designer/SKILL.md` — `booking-wizard-ui`):**
   - Dynamically compute active wizard steps (**3 to 6 steps**) from Archetype `A`–`E` (`CategorySelection`, `ServiceSelection`, `QuestionStep`, `DateTimeSelection`, `PaymentSelection`, `ConfirmationStep`):
     - Skip `CategorySelection` for single-category setups.
     - Skip `DateTimeSelection` when `service.fixed_date_time === true`.
     - Skip `PaymentSelection` when `price <= 0` or `approve_then_pay` defers payment.
   - Configure dynamic `ServiceQuestion` field types (`text`, `textarea`, `options`, `select`, `photo`, `file`, `date`, `time`, `location`), Jalali calendar display (`week_start: saturday`, `weekend: [friday]`) over UTC storage, RTL (`dir="rtl"`), and brand theme tokens (`ui_skills/design-tokens-theming`).
2. **Admin Panel & Staff Workspace (`reservation-admin-panel/SKILL.md`):**
   - Set archetype primary view (`calendar`, `arrival_queue`, `session_roster`, `pipeline_board`, or `resource_timeline`).
   - Define RBAC roles (`owner`, `admin`, `receptionist`, `staff`) with `all` vs. `own` scope, workflow-bound actions (`approve`, `reject`, `cancel`, `reschedule`, `complete`, `mark_no_show`, `promote_waitlist`, `manual_book`), PII masking (`masked_with_audited_reveal` for clinic receptionists), and immutable audit logging.
   - Validate via `python skills/reservation-admin-panel/scripts/validate_admin_spec.py admin-panel.yaml --workflow workflow.yaml`.

---

### Phase 4: Infrastructure, Deployment Topology & Token/Cost Estimation
1. **Deployment & Runtime Topology (`reservation-deployment/SKILL.md`):**
   - Select topology matching Phase 0 persona (`managed_cloud`, `docker_compose_vps`, `existing_vps`, or `embedded_app`).
   - Configure domain & automatic TLS (`caddy` or `nginx_certbot`) whenever online payments, Google OAuth, or external webhooks are enabled.
   - Set PostgreSQL daily backup schedule (`pg_dump`), worker engine (`arq` for `small` 2GB tier, `celery` for heavier loads), and `.env.example` secret placeholders.
   - Validate via `python skills/reservation-deployment/scripts/validate_deploy_spec.py deploy.yaml --workflow workflow.yaml`.
2. **Token & Infrastructure Cost Estimation (Mandatory End-of-Technical-Discovery Step):**
   - Call `submit_technical_requirements` and immediately invoke `estimate_token_and_cost` (and the dedicated token/cost estimation skill) at the end of technical discovery.
   - Present a transparent breakdown of:
     - Expected AI token usage (discovery/generation tokens + ongoing runtime AI assistant tokens if conversational booking is enabled) and estimated periodic cost.
     - Recommended server tier (`small` / `medium` / `large` vCPU, RAM, disk) and estimated SMS/payment transaction overhead.

---

### Phase 5: Specification Consolidation & Architecture Review
1. Call `generate_prd` and `generate_architecture` to consolidate all validated specs (`workflow.yaml`, `sms.yaml`, `payment.yaml`, `google.yaml`, `admin-panel.yaml`, `frontend-spec.yaml`, `deploy.yaml`) into a unified PRD and technical architecture document.
2. Present a concise review package containing:
   - Archetype & Mermaid state diagram
   - Active wizard steps & admin RBAC matrix
   - Required `.env` keys and public callback URLs to whitelist
   - Token & infrastructure cost estimate
   - Explicit list of **"Assumptions to confirm"**
3. Request explicit user confirmation before proceeding to code/config generation and deployment.

---

### Phase 6: Scaffolding, Controlled Deployment & Verification
1. Ask the user for the target output directory (e.g., `./my-reservation-system`) and call `generate_reservation_config`.
2. Generate tailored, production-ready artifacts without hardcoded secrets:
   - `docker-compose.yml`, `.env.example`, `Caddyfile`, and validated YAML specs (`workflow.yaml`, `admin-panel.yaml`, `deploy.yaml`, integration configs).
   - Backend FastAPI + SQLAlchemy + Alembic + ARQ/Celery modules wired to the selected payment, SMS, Google Calendar, and HMAC webhook adapters.
   - Frontend React/Next.js `BookingApp` wizard and RBAC admin views aligned with the archetype step blueprint and RTL Jalali calendar.
3. **Human-Approved Rollout & Smoke Testing:**
   - Only after receiving explicit `human_approved=True`, call `deploy_reservation_system`.
   - Execute `test_reservation_system` and `get_deployment_status` to verify `/healthz`, TLS reachability, sandbox payment/SMS dry-runs, idempotent callbacks, and slot-lock TTL release.

---

## When to Use This Skill
- Starting a new reservation system project from scratch via Reservation Builder MCP
- Orchestrating full-stack discovery across business rules, workflows, Iranian payment/BNPL gateways, SMS providers, Google Calendar, UI wizard, admin panel, and deployment
- Ensuring all domain skills remain synchronized before generating PRD, architecture, and runnable code

## When NOT to Use This Skill
- Making an isolated tweak to only one subsystem when the rest of the architecture is already locked (invoke the specific leaf skill directly: `reservation-workflow-designer`, `reservation-payment-handler`, `reservation-sms-gateway`, `reservation-google-integration`, `booking-wizard-ui`, `reservation-admin-panel`, or `reservation-deployment`)

## Metrics & Success Criteria
- All generated YAML specs pass their respective `validate_*.py` scripts with `0` errors
- Phase 4 ends with a clear token usage and server cost estimate before deployment
- Every unasked default across Phases 1–4 is explicitly surfaced in `"Assumptions to confirm"`
- Zero hardcoded secrets exist in generated files, and `deploy_reservation_system` is strictly gated by `human_approved=True`