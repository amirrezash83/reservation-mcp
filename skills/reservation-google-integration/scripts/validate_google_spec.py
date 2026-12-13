#!/usr/bin/env python3
"""Validate google.yaml, optionally cross-checking a workflow.yaml.

Usage: python validate_google_spec.py google.yaml [--workflow workflow.yaml]
Exit code 0 = valid, 1 = errors.
"""
import sys

import yaml

CAL = "https://www.googleapis.com/auth/calendar"
EVENTS, FREEBUSY = CAL + ".events", CAL + ".freebusy"
READONLY, EVENTS_RO = CAL + ".readonly", CAL + ".events.readonly"
KNOWN_SCOPES = {CAL, EVENTS, FREEBUSY, READONLY, EVENTS_RO, "openid", "email", "profile"}
UNCONFIRMED = {"booking.created", "booking.pending_approval", "booking.approved", "booking.payment_pending"}
ACTIONS = {"upsert_event", "delete_event", "none"}


def _placeholder(v) -> bool:
    return isinstance(v, str) and v.startswith("${") and v.endswith("}")


def validate(spec: dict, wf: dict | None = None) -> tuple[list[str], list[str]]:
    e, w = [], []
    g = spec.get("google", {})
    if not g.get("enabled"):
        return e, ["google.enabled is false: nothing to validate"]
    svc, oa, cal = g.get("services", {}), g.get("oauth", {}), g.get("calendar", {})
    av, meet, sync = g.get("availability", {}), g.get("meet", {}), g.get("sync", {})
    trig = g.get("triggers", {})
    scopes = set(oa.get("scopes", []))

    if not svc.get("calendar"):
        e.append("services.calendar must be true (Meet and sync both depend on Calendar)")
    if meet.get("create_link") and not svc.get("meet"):
        e.append("meet.create_link is true but services.meet is false")

    for k in ("client_id", "client_secret", "token_encryption_key"):
        if not _placeholder(oa.get(k)):
            e.append(f"oauth.{k} must be an ${{ENV_VAR}} placeholder")
    if oa.get("offline_access") is not True:
        e.append("oauth.offline_access must be true (refresh tokens are required)")
    uri = str(oa.get("redirect_uri", ""))
    if not (uri.startswith("https://") or uri.startswith("http://localhost")):
        e.append("oauth.redirect_uri must be https:// (http://localhost only for dev)")
    unknown = scopes - KNOWN_SCOPES
    if unknown:
        e.append(f"unknown scopes (not in the supported Calendar set): {sorted(unknown)}")
    if CAL in scopes:
        w.append("full 'calendar' scope requested: prefer calendar.events + calendar.freebusy (lighter consent and review)")

    needs_write = meet.get("create_link") or any(a in ("upsert_event", "delete_event") for a in trig.values())
    if needs_write and not scopes & {EVENTS, CAL}:
        e.append("event sync/Meet needs scope calendar.events (or calendar)")
    mode = av.get("mode")
    if mode not in ("freebusy_on_demand", "push_sync", "off"):
        e.append("availability.mode must be freebusy_on_demand | push_sync | off")
    if mode in ("freebusy_on_demand", "push_sync") and not scopes & {FREEBUSY, READONLY, CAL}:
        e.append("reading busy time needs scope calendar.freebusy (or calendar.readonly)")
    if mode == "push_sync" and not scopes & {EVENTS, EVENTS_RO, READONLY, CAL}:
        e.append("push_sync needs an events-readable scope for incremental sync")

    if oa.get("user_type") == "external" and oa.get("publishing_status") == "testing":
        if g.get("environment") == "production":
            e.append("External + Testing consent screen in production: refresh tokens expire after 7 days (publish and verify the app)")
        else:
            w.append("External + Testing: refresh tokens expire after 7 days and test users are capped; dev/demo only")
    if oa.get("user_type") == "external" and oa.get("publishing_status") == "production":
        w.append("External app in production: sensitive scopes need Google verification before wide use; plan the lead time")

    if cal.get("event_id_strategy") != "derived_from_booking":
        e.append("calendar.event_id_strategy must be derived_from_booking (random ids create duplicates on retry)")
    if cal.get("send_updates") not in (None, "none"):
        w.append("send_updates is not 'none': Google will email attendees in addition to your SMS")
    if cal.get("privacy") == "standard":
        w.append("privacy 'standard' puts customer names in the host calendar; confirm host consent")
    elif cal.get("privacy") != "minimal":
        e.append("calendar.privacy must be minimal | standard")

    if sync.get("via") != "outbox":
        e.append("sync.via must be 'outbox' (Google calls must never run inside the booking request)")
    if not (isinstance(sync.get("retry", {}).get("max"), int) and sync["retry"]["max"] >= 1):
        e.append("sync.retry.max must be an integer >= 1")
    if not g.get("fallback", {}).get("if_google_unreachable"):
        e.append("fallback.if_google_unreachable is required (use booking_only)")
    if not sync.get("on_reauth_needed"):
        e.append("sync.on_reauth_needed is required (pause_and_notify_host)")

    for ev, act in trig.items():
        if act not in ACTIONS:
            e.append(f"triggers.{ev}: action must be one of {sorted(ACTIONS)}")
        if ev in UNCONFIRMED and act == "upsert_event":
            e.append(f"triggers.{ev} -> upsert_event: unconfirmed bookings must not appear as calendar events")
    if not any(a == "upsert_event" for a in trig.values()):
        w.append("no trigger creates events; sync would never write to Google")

    if meet.get("create_link"):
        if meet.get("release") not in ("at_booking", "before_start"):
            e.append("meet.release must be at_booking | before_start")
        if meet.get("release") == "before_start" and not (isinstance(meet.get("release_minutes_before"), int) and 1 <= meet["release_minutes_before"] <= 1440):
            e.append("meet.release_minutes_before must be 1-1440 when release is before_start")

    push = av.get("push", {})
    if mode == "push_sync":
        if not push.get("enabled"):
            e.append("availability.mode push_sync requires push.enabled: true")
        if not str(push.get("webhook_url") or "").startswith("https://"):
            e.append("push.webhook_url must be https:// with a valid certificate")
        if not (isinstance(push.get("channel_renew_before_hours"), int) and push["channel_renew_before_hours"] >= 1):
            e.append("push.channel_renew_before_hours must be >= 1 (channels do not auto-renew)")
    elif push.get("enabled"):
        w.append("push.enabled is true but availability.mode is not push_sync")

    if wf:
        if not wf.get("workflow", {}).get("timezone"):
            e.append("workflow.yaml has no workflow.timezone; calendar events need an explicit timezone")
        transitions = wf.get("transitions", [])
        for ev, act in trig.items():
            if act == "none":
                continue
            # a trigger fires on the event itself OR on any transition entering the state it names
            # (e.g. booking.confirmed == entering 'confirmed', even when the event is booking.payment_succeeded)
            state = ev.split(".", 1)[-1]
            matching = [t for t in transitions if t.get("event") == ev or t.get("to") == state]
            if not matching:
                w.append(f"trigger '{ev}' matches no transition in workflow.yaml (no event or state '{state}')")
            elif not any("sync_google_calendar" in (t.get("effects") or []) for t in matching):
                w.append(f"no transition for '{ev}' carries effect sync_google_calendar; add it to the transition(s) into '{state}'")
    return e, w


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    spec = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
    wf = None
    if "--workflow" in sys.argv:
        wf = yaml.safe_load(open(sys.argv[sys.argv.index("--workflow") + 1], encoding="utf-8"))
    errors, warnings = validate(spec, wf)
    for x in warnings:
        print(f"WARN  {x}", file=sys.stderr)
    for x in errors:
        print(f"ERROR {x}", file=sys.stderr)
    print(f"{'INVALID' if errors else 'VALID'}: {len(errors)} errors, {len(warnings)} warnings", file=sys.stderr)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
