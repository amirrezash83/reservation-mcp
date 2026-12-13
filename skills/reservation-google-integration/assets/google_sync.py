"""Reference skeleton for Google Calendar sync (stdlib only).

Shows the invariants, not a production client:
  - derived, idempotent event ids (retry -> 409 -> patch, never a duplicate)
  - minimal event payload, Meet request parameters
  - outbox processor: 401 refresh once, rate limits back off, invalid_grant pauses, 404/410 on delete = done
  - busy-interval check for availability
Replace FakeGoogle with the real Google client and the Job object with a persistent queue row.
"""
from __future__ import annotations

import base64
import random
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta


class GoogleError(Exception):
    def __init__(self, status: int, reason: str = ""):
        super().__init__(f"{status} {reason}")
        self.status, self.reason = status, reason


def derive_event_id(booking_id: str) -> str:
    """base32hex, lowercase: valid Calendar event id characters are a-v and 0-9, length 5-1024."""
    raw = base64.b32hexencode(("bk:" + booking_id).encode()).decode().lower().rstrip("=")
    assert 5 <= len(raw) <= 1024
    return raw


def build_event(b: dict, privacy: str = "minimal", meet: bool = False) -> dict:
    summary = f"Booking {b['code']}" if privacy == "minimal" else f"{b['service']} - {b['customer_name']}"
    ev = {
        "summary": summary,
        "start": {"dateTime": b["start"], "timeZone": b["timezone"]},
        "end": {"dateTime": b["end"], "timeZone": b["timezone"]},
        "extendedProperties": {"private": {"booking_id": b["id"]}},
    }
    if meet:
        ev["conferenceData"] = {"createRequest": {
            "requestId": str(uuid.uuid5(uuid.NAMESPACE_URL, "bk:" + b["id"])),
            "conferenceSolutionKey": {"type": "hangoutsMeet"}}}
    return ev


def request_params(meet: bool) -> dict:
    return {"conferenceDataVersion": 1 if meet else 0, "sendUpdates": "none"}


def is_slot_free(start: datetime, end: datetime, busy: list[tuple[datetime, datetime]], buffer_min: int = 0) -> bool:
    buf = timedelta(minutes=buffer_min)
    return not any(s < end + buf and e > start - buf for s, e in busy)


@dataclass
class Job:
    booking: dict
    action: str                      # upsert_event | delete_event
    attempts: int = 0
    state: str = "pending"           # pending | retry | synced | failed | needs_reauth
    delay_seconds: int = 0
    last_error: str = ""


def _retryable(e: GoogleError) -> bool:
    return e.status == 429 or e.status >= 500 or (e.status == 403 and e.reason in ("rateLimitExceeded", "userRateLimitExceeded"))


def _execute(job: Job, client, meet: bool, privacy: str) -> None:
    eid = derive_event_id(job.booking["id"])
    if job.action == "upsert_event":
        ev, params = build_event(job.booking, privacy, meet), request_params(meet)
        try:
            client.insert(eid, ev, params)
        except GoogleError as e:
            if e.status != 409:
                raise
            client.patch(eid, ev, params)          # id exists: already created, update instead
    else:
        try:
            client.delete(eid)
        except GoogleError as e:
            if e.status not in (404, 410):          # already gone is success
                raise


def process(job: Job, client, *, max_attempts: int = 8, base_seconds: int = 30, meet: bool = False,
            privacy: str = "minimal", jitter=random.random) -> Job:
    """One attempt. The worker re-queues the job after job.delay_seconds while state == 'retry'."""
    job.attempts += 1
    try:
        try:
            _execute(job, client, meet, privacy)
        except GoogleError as e:
            if e.status != 401:
                raise
            client.refresh_token()                  # may raise invalid_grant
            _execute(job, client, meet, privacy)
        job.state = "synced"
    except GoogleError as e:
        job.last_error = f"{e.status} {e.reason}"
        if e.reason == "invalid_grant" or e.status == 401:
            job.state = "needs_reauth"              # pause this host's sync, notify the host
        elif _retryable(e) and job.attempts < max_attempts:
            job.state = "retry"
            job.delay_seconds = int(min(3600, base_seconds * 2 ** (job.attempts - 1)) * (0.5 + 0.5 * jitter()))
        else:
            job.state = "failed"
    return job


class FakeGoogle:
    """Scripted failures: queue[method] = list of GoogleError to raise (in order) before succeeding."""
    def __init__(self, **queue):
        self.queue = {k: list(v) for k, v in queue.items()}
        self.calls: list[str] = []

    def _go(self, name):
        self.calls.append(name)
        if self.queue.get(name):
            raise self.queue[name].pop(0)

    def insert(self, eid, ev, params): self._go("insert")
    def patch(self, eid, ev, params): self._go("patch")
    def delete(self, eid): self._go("delete")
    def refresh_token(self): self._go("refresh_token")


BOOKING = {"id": "b1", "code": "K7Q2", "service": "Visit", "customer_name": "Ali", "timezone": "Asia/Tehran",
           "start": "2026-12-20T10:00:00+03:30", "end": "2026-12-20T10:30:00+03:30"}


def _self_test():
    # 1. event id: valid charset, deterministic
    eid = derive_event_id("b1")
    assert re.fullmatch(r"[a-v0-9]{5,1024}", eid) and eid == derive_event_id("b1") and eid != derive_event_id("b2")

    # 2. plain success
    g = FakeGoogle()
    assert process(Job(BOOKING, "upsert_event"), g).state == "synced" and g.calls == ["insert"]

    # 3. retry after a lost response: 409 -> patch, no duplicate
    g = FakeGoogle(insert=[GoogleError(409, "duplicate")])
    assert process(Job(BOOKING, "upsert_event"), g).state == "synced" and g.calls == ["insert", "patch"]

    # 4. rate limit twice then success: exponential backoff 30s, 60s (jitter fixed at 1.0)
    g, job, delays = FakeGoogle(insert=[GoogleError(429), GoogleError(403, "rateLimitExceeded")]), Job(BOOKING, "upsert_event"), []
    while job.state in ("pending", "retry"):
        process(job, g, jitter=lambda: 1.0)
        if job.state == "retry":
            delays.append(job.delay_seconds)
    assert job.state == "synced" and delays == [30, 60] and job.attempts == 3

    # 5. 401 then refresh ok -> synced; refresh invalid_grant -> needs_reauth, no retry
    g = FakeGoogle(insert=[GoogleError(401)])
    assert process(Job(BOOKING, "upsert_event"), g).state == "synced" and "refresh_token" in g.calls
    g = FakeGoogle(insert=[GoogleError(401)], refresh_token=[GoogleError(400, "invalid_grant")])
    j = process(Job(BOOKING, "upsert_event"), g)
    assert j.state == "needs_reauth" and j.delay_seconds == 0

    # 6. delete of an already-removed event is success
    assert process(Job(BOOKING, "delete_event"), FakeGoogle(delete=[GoogleError(410)])).state == "synced"

    # 7. persistent 503 ends as failed after max attempts
    g, job = FakeGoogle(insert=[GoogleError(503)] * 10), Job(BOOKING, "upsert_event")
    while job.state in ("pending", "retry"):
        process(job, g, max_attempts=3)
    assert job.state == "failed" and job.attempts == 3

    # 8. minimal privacy hides the customer; Meet adds conference data
    ev = build_event(BOOKING, "minimal", meet=True)
    assert "Ali" not in str(ev) and ev["conferenceData"]["createRequest"]["conferenceSolutionKey"]["type"] == "hangoutsMeet"
    assert request_params(True)["conferenceDataVersion"] == 1 and request_params(True)["sendUpdates"] == "none"

    # 9. busy-time check with buffer
    t = datetime(2026, 12, 20, 10, 0)
    busy = [(datetime(2026, 12, 20, 10, 30), datetime(2026, 12, 20, 11, 0))]
    assert is_slot_free(t, t + timedelta(minutes=30), busy, 0) and not is_slot_free(t, t + timedelta(minutes=30), busy, 10)
    print("google_sync self-test: OK")


if __name__ == "__main__":
    _self_test()
