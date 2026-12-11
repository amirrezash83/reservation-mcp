---
name: reservation-google-integration
title: "Reservation Google Integration"
description: "Use this skill to connect a reservation system to Google services: Google Calendar sync (booking events to host calendar, host busy time into availability) and Google Meet links, including OAuth consent and scopes, token storage, idempotent event creation, push-notification channels, outbox retries, and graceful fallback when Google is unreachable. Produces a validated google.yaml cross-checked against workflow.yaml. Trigger on any request about Google Calendar, Meet, OAuth with Google, calendar sync or two-way availability for bookings, or when Reservation Builder MCP technical discovery sets google_calendar, even if phrased as 'گوگل کلندر', 'اتصال به گوگل', 'لینک Meet' or 'sync calendar'."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "google-calendar", "google-meet", "oauth", "sync", "outbox", "availability"]
---

## Overview
This skill designs and implements the Google side of a reservation system: mirroring confirmed bookings into the host's Google Calendar, optionally attaching a Meet link, and optionally reading the host's busy time so personal events block bookable slots. It outputs a validated `google.yaml` plus a reference sync skeleton. The booking system stays the source of truth; Google is an enhancement that must never be able to block or break a booking.

## Problem Statement
Google integrations tend to fail in the same ways: OAuth works for a week and then every token dies (consent screen left in Testing), a retry creates duplicate calendar events, a Google outage or rate limit blocks the booking request, a pending booking shows up as a real event, push channels silently expire, and customer details leak into event titles. The skill fixes these decisions up front and validates them against the booking workflow.

## Key Concepts
- **Booking system is the source of truth**: Google receives events derived from bookings; the host moving or deleting a Google event flags the host, it does not silently reschedule or cancel a customer's booking.
- **Outbound sync only on confirmed outcomes**: create or update the Google event on `booking.confirmed`, delete it on cancel or reschedule. Pending states never appear in a calendar, which also avoids showing slots that may expire.
- **Outbox, never inline**: Google calls run from a retry queue triggered by workflow effects (`sync_google_calendar`), so Google downtime, quotas or an expired token cannot fail a booking request.
- **Idempotent event ids**: the event id is derived from the booking id (base32hex characters, 5-1024 long), so a retry hits a 409 and becomes an update instead of a duplicate. The booking id is also stored in the event's private extended properties.
- **Per-host OAuth with least privilege**: each host connects their own calendar with offline access; request only the narrow Calendar scopes the enabled features need, and store refresh tokens encrypted outside the config file.
- **Consent screen status decides token lifetime**: for an External app in Testing status, refresh tokens expire after 7 days and the test-user cap is 100; a public app needs Production status and Google verification for sensitive scopes. Internal user type (Workspace org only) avoids both.
- **Inbound availability has two modes**: `freebusy_on_demand` (query busy time when computing slots, short cache; the MVP default) or `push_sync` (watch channel plus incremental sync; later). Push channels do not renew themselves, so a renewal job is part of the design.
- **Minimal event content**: title is a booking code, no phone, notes or reason; Google sends no emails (`sendUpdates: none`) because the system sends its own SMS.

## Implementation Guide

### Step 1: Read the project and check feasibility
Take `google_calendar` and related choices from the Reservation Builder MCP state or `technical` requirements if connected, and `workflow.yaml` for timezone and transitions. Before designing anything, raise the feasibility question: whether Google APIs are reachable from the deployment host and whether the host's Google account and Cloud project are eligible for the target country can depend on the region, so confirm it with the user (a quick test call from the server is the real answer). Whatever the result, the design must work with `fallback: booking_only`, and Google must stay optional. Ask at most 3 questions: which calendars services (Calendar only, or Meet too), whether host busy time must block slots, and whether the app is internal to a Workspace org or public.

### Step 2: Decide OAuth setup
Follow `references/oauth-and-consent.md`: user type, publishing status, scopes, redirect URI, token storage and the re-authorization path. State clearly in the summary which publishing status the project will run in, because this is the most common cause of "worked for a week, then broke", and Google's verification can take time that should be planned.

### Step 3: Map workflow events to Google actions
Use the table in `references/calendar-sync-patterns.md`: `booking.confirmed` -> upsert event, `booking.cancelled` and `booking.rescheduled` -> delete event, everything else -> nothing. Add the `sync_google_calendar` effect to those transitions in `workflow.yaml`. Decide Meet behaviour (create with the event; release the link to the customer at booking or shortly before start) and the policy for host-side edits in Google (`flag_host` by default).

### Step 4: Choose the availability mode
Default to `freebusy_on_demand` with a short cache. Use `push_sync` only when polling volume or latency demands it, and then include channel renewal before expiry, a valid HTTPS certificate, and a full resync on a 410 from incremental sync. Details and the error table are in `references/calendar-sync-patterns.md`.

### Step 5: Write and validate google.yaml
Follow `references/google-spec.md` and copy from `assets/example-google.yaml`. Run `python scripts/validate_google_spec.py google.yaml --workflow workflow.yaml`. Fix every error. A warning that no transition carries `sync_google_calendar` means the workflow still needs that effect added, so make that edit rather than ignoring it. Secrets only as `${ENV_VAR}` placeholders.

### Step 6: Implement from the skeleton
`assets/google_sync.py` (stdlib only) has the derived event id, the minimal event payload, Meet request parameters, a busy-slot check and the outbox processor with 409, 401, rate-limit, `invalid_grant` and 404/410 handling. Run `python assets/google_sync.py` to see the self-test pass, then swap the fake client for the real Google client library and the in-memory job for a persistent queue. Present: services enabled, OAuth status chosen, mapping, availability mode, assumptions to confirm, and what still needs a live Google project to verify. Confirm scope names, parameters and quotas against the current official docs before shipping, since the skeleton was written from the API's documented behaviour, not from a live call.

## When to Use This Skill
- A host wants bookings to appear in their Google Calendar, or personal events to block slots
- Telehealth, tutoring or consulting bookings need a Meet link
- Debugging Google tokens dying, duplicate events, or sync that blocks bookings

## When NOT to Use This Skill
- Sheets, Gmail, Forms or Drive integrations (not part of the MVP scope; build on the same OAuth and outbox pattern when they are needed)
- Non-Google calendars (Outlook, iCal feeds)
- The booking lifecycle itself; use the workflow skill for that

## Related Skills
- [Reservation Workflow Designer](../rag-agents/reservation-workflow-designer/SKILL.md): owns the transitions and effects this skill hooks into
- [Reservation Payment Handler](../rag-agents/reservation-payment-handler/SKILL.md): confirmation often depends on payment, and `booking.confirmed` is what triggers the calendar event

## Implementation Resources
Google's own guides are the reference for current behaviour: [push notifications](https://developers.google.com/calendar/api/guides/push) for channel setup, expiry and renewal, and [OAuth production readiness](https://developers.google.com/identity/protocols/oauth2/production-readiness/overview) for publishing status, user types and verification. Bundled material: [oauth-and-consent](references/oauth-and-consent.md), [calendar-sync-patterns](references/calendar-sync-patterns.md), the schema in [google-spec](references/google-spec.md), the sample [example-google.yaml](assets/example-google.yaml), the validator [validate_google_spec.py](scripts/validate_google_spec.py) and the skeleton [google_sync.py](assets/google_sync.py).

## Metrics & Success Criteria
- `validate_google_spec.py` reports 0 errors against the project's `workflow.yaml`
- The skeleton self-test passes: no duplicate events on retry, rate limits back off, `invalid_grant` pauses sync instead of retrying forever
- A Google outage or expired token never changes the outcome of a booking request
- The user can say which consent-screen status the project runs in and what happens when a host's token is revoked
