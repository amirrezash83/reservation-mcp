"""Reference skeleton for provider-neutral SMS sending (stdlib only).

Shows the invariants, not real HTTP clients:
  - phone/text normalization and Persian-aware segment counting
  - one template mapping per provider (kavenegar / smsir / melipayamak / faraz) as pure data
  - outbox processor: dedupe key, staleness, applicability, quiet hours, retry, failover only on
    definite non-acceptance, ambiguous-failure policy, dry-run
Replace FakeSms with real clients (one per panel, same .send(call) interface).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timedelta

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
PHONE_STYLE = {"kavenegar": "local", "smsir": "local", "melipayamak": "local", "faraz": "e164"}  # confirm per panel/API generation


def normalize_phone(raw: str) -> str:
    """-> +989XXXXXXXXX or ValueError. Accepts 0912..., 912..., +98912..., 0098912..., Persian digits."""
    s = re.sub(r"[\s\-()]", "", raw.translate(_DIGITS))
    if s.startswith("+98"): s = s[3:]
    elif s.startswith("0098"): s = s[4:]
    elif s.startswith("98") and len(s) == 12: s = s[2:]
    elif s.startswith("0"): s = s[1:]
    if not re.fullmatch(r"9\d{9}", s):
        raise ValueError("not an Iranian mobile number")
    return "+98" + s


def format_phone(provider: str, e164: str) -> str:
    style = PHONE_STYLE[provider]
    return "0" + e164[3:] if style == "local" else e164 if style == "e164" else e164[1:]


def normalize_text(t: str) -> str:
    return re.sub(r"\s+", " ", t.replace("ي", "ی").replace("ك", "ک")).strip()


def count_segments(text: str) -> int:
    units = len(text.encode("utf-16-le")) // 2
    single, multi = (160, 153) if all(ord(c) < 128 for c in text) else (70, 67)
    return 0 if not units else (1 if units <= single else math.ceil(units / multi))


def render_text(tmpl: dict, variables: dict) -> str:
    return normalize_text(tmpl["text"].format(**variables))


def build_call(provider: str, tmpl: dict, variables: dict, e164: str) -> dict:
    """Provider-neutral description of the call; the real client turns it into HTTP."""
    to = format_phone(provider, e164)
    if tmpl["mode"] == "text":
        return {"method": "send_text", "to": to, "text": render_text(tmpl, variables)}
    pt = tmpl["provider_templates"][provider]
    if provider == "kavenegar":
        if len(pt["tokens"]) > 3:
            raise ValueError("kavenegar lookup: use at most 3 plain tokens here")
        call = {"method": "verify_lookup", "receptor": to, "template": pt["template"]}
        for i, v in enumerate(pt["tokens"]):
            call["token" if i == 0 else f"token{i + 1}"] = str(variables[v])
        return call
    if provider == "smsir":
        return {"method": "verify", "mobile": to, "templateId": pt["template_id"],
                "parameters": [{"name": k, "value": str(variables[v])} for k, v in pt["params"].items()]}
    if provider == "melipayamak":
        return {"method": "shared", "to": to, "bodyId": pt["body_id"], "args": [str(variables[v]) for v in pt["args"]]}
    if provider == "faraz":
        return {"method": "pattern", "recipient": to, "pattern_code": pt["pattern_code"],
                "params": {k: str(variables[v]) for k, v in pt["params"].items()}}
    raise ValueError(provider)


def next_allowed(now: datetime, start: str, end: str) -> datetime:
    """Return `now` if outside quiet hours, else the end of the quiet window."""
    s, e = (dtime(*map(int, x.split(":"))) for x in (start, end))
    t = now.time()
    if s > e:                                   # window crosses midnight, e.g. 22:00-08:00
        if t >= s: return datetime.combine(now.date() + timedelta(days=1), e)
        if t < e: return datetime.combine(now.date(), e)
    elif s <= t < e:
        return datetime.combine(now.date(), e)
    return now


class SmsError(Exception):
    """kind: invalid_number | auth | no_credit | line_blocked | transient | ambiguous"""
    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind} {detail}")
        self.kind = kind


TERMINAL = {"sent", "dry_run", "failed", "unknown", "needs_operator", "skipped_stale", "skipped_not_applicable"}


@dataclass
class Job:
    key: str
    booking_id: str
    template_key: str
    to: str                          # E.164
    variables: dict
    expire_at: datetime
    guarantee: str
    attempts: int = 0
    state: str = "pending"           # pending | retry | deferred | terminal states above
    next_at: datetime | None = None
    provider_used: str | None = None
    provider_msg_id: str | None = None
    last_error: str = ""
    ambiguous_retried: bool = False


class SmsService:
    def __init__(self, clients: dict, primary: str, templates: dict, fallback: str | None = None,
                 quiet: dict | None = None, max_attempts: int = 5, base_seconds: int = 30, dry_run: bool = False):
        self.clients, self.primary, self.fallback = clients, primary, fallback
        self.templates, self.quiet = templates, quiet or {"enabled": False}
        self.max_attempts, self.base_seconds, self.dry_run = max_attempts, base_seconds, dry_run
        self.jobs: dict[str, Job] = {}
        self.alerts: list[str] = []
        self.dry_log: list[dict] = []

    def enqueue(self, booking_id: str, template_key: str, event_id: str, phone: str, variables: dict,
                now: datetime, expire_minutes: int, guarantee: str = "at_least_once") -> Job:
        key = f"{booking_id}:{template_key}:{event_id}"
        if key in self.jobs:
            return self.jobs[key]                       # idempotent: same event never queues twice
        job = Job(key, booking_id, template_key, normalize_phone(phone), variables,
                  now + timedelta(minutes=expire_minutes), guarantee)
        self.jobs[key] = job
        return job

    def _retry(self, job: Job, now: datetime) -> Job:
        if job.attempts >= self.max_attempts:
            job.state = "failed"
        else:
            job.state, job.next_at = "retry", now + timedelta(seconds=self.base_seconds * 2 ** (job.attempts - 1))
        return job

    def process(self, job: Job, now: datetime, booking_state: str) -> Job:
        if job.state in TERMINAL:
            return job
        if now > job.expire_at:
            job.state = "skipped_stale"
            return job
        if job.template_key == "reminder" and booking_state != "confirmed":
            job.state = "skipped_not_applicable"
            return job
        if self.quiet.get("enabled") and job.template_key in self.quiet.get("applies_to", []):
            nxt = next_allowed(now, self.quiet["start"], self.quiet["end"])
            if nxt > now:
                if nxt > job.expire_at:
                    job.state = "skipped_stale"         # would go out after it stopped being useful
                else:
                    job.state, job.next_at = "deferred", nxt
                return job

        job.attempts += 1
        tmpl = self.templates[job.template_key]
        order = [self.primary] + ([self.fallback] if self.fallback else [])
        for i, provider in enumerate(order):
            call = build_call(provider, tmpl, job.variables, job.to)
            if self.dry_run:
                self.dry_log.append({"provider": provider, **call})
                job.state, job.provider_used = "dry_run", provider
                return job
            try:
                job.provider_msg_id = self.clients[provider].send(call)
                job.provider_used, job.state = provider, "sent"
                return job
            except SmsError as e:
                job.last_error = f"{provider}:{e.kind}"
                if e.kind in ("auth", "no_credit", "line_blocked"):
                    self.alerts.append(f"{provider}: {e.kind}")
                    if i + 1 < len(order):
                        continue                        # definite non-acceptance: safe to fail over
                    job.state = "needs_operator"
                    return job
                if e.kind == "invalid_number":
                    job.state = "failed"
                    return job
                if e.kind == "ambiguous":
                    if job.guarantee == "at_most_once" or job.ambiguous_retried:
                        job.state = "unknown"           # resolve via delivery status, never blind-resend
                        return job
                    job.ambiguous_retried = True
                return self._retry(job, now)            # transient, or first ambiguous of an at_least_once job
        return job


class FakeSms:
    def __init__(self, *errors: SmsError):
        self.errors, self.calls = list(errors), []

    def send(self, call: dict) -> str:
        self.calls.append(call)
        if self.errors:
            raise self.errors.pop(0)
        return f"msg-{len(self.calls)}"


def _self_test():
    # 1. phones and text
    for raw in ("09123456789", "9123456789", "+989123456789", "00989123456789", "۰۹۱۲۳۴۵۶۷۸۹", "98 912 345 6789"):
        assert normalize_phone(raw) == "+989123456789", raw
    for bad in ("02112345678", "0912345", "abc"):
        try:
            normalize_phone(bad); raise AssertionError(bad)
        except ValueError:
            pass
    assert format_phone("kavenegar", "+989123456789") == "09123456789" and format_phone("faraz", "+989123456789") == "+989123456789"
    assert normalize_text("كتاب  يك") == "کتاب یک"
    assert count_segments("ا" * 70) == 1 and count_segments("ا" * 71) == 2 and count_segments("a" * 160) == 1 and count_segments("a" * 161) == 2

    tm = {"confirmation": {"mode": "template", "text": "{business}: {date} {time} {code}", "provider_templates": {
              "kavenegar": {"template": "t1", "tokens": ["business", "date", "time"]},
              "smsir": {"template_id": 7, "params": {"BUSINESS": "business", "DATE": "date", "TIME": "time", "CODE": "code"}},
              "melipayamak": {"body_id": 254, "args": ["business", "date", "time", "code"]},
              "faraz": {"pattern_code": "abc", "params": {"business": "business", "code": "code"}}}},
          "reminder": {"mode": "text", "text": "{business}: یادآوری {date} {time}"}}
    v = {"business": "Clinic", "date": "1405/09/20", "time": "10:30", "code": "K7Q2"}

    # 2. one mapping per provider
    e164 = "+989123456789"
    assert build_call("kavenegar", tm["confirmation"], v, e164) == {"method": "verify_lookup", "receptor": "09123456789", "template": "t1", "token": "Clinic", "token2": "1405/09/20", "token3": "10:30"}
    assert build_call("smsir", tm["confirmation"], v, e164)["parameters"][3] == {"name": "CODE", "value": "K7Q2"}
    assert build_call("melipayamak", tm["confirmation"], v, e164)["args"] == ["Clinic", "1405/09/20", "10:30", "K7Q2"]
    assert build_call("faraz", tm["confirmation"], v, e164)["params"] == {"business": "Clinic", "code": "K7Q2"} and build_call("faraz", tm["confirmation"], v, e164)["recipient"] == e164

    now = datetime(2026, 12, 20, 12, 0)
    mk = lambda *a, **k: SmsService({"kavenegar": FakeSms(), "smsir": FakeSms(), **k.pop("clients", {})}, "kavenegar", tm, **k)

    # 3. dedupe + success
    svc = mk()
    j1 = svc.enqueue("b1", "confirmation", "evt1", "0912 345 6789", v, now, 120)
    assert svc.enqueue("b1", "confirmation", "evt1", "09123456789", v, now, 120) is j1 and len(svc.jobs) == 1
    svc.process(j1, now, "confirmed"); svc.process(j1, now, "confirmed")
    assert j1.state == "sent" and len(svc.clients["kavenegar"].calls) == 1

    # 4. stale and cancelled-booking reminders are skipped without any call
    svc = mk(); j = svc.enqueue("b2", "confirmation", "e", "09123456789", v, now, 10)
    assert svc.process(j, now + timedelta(minutes=11), "confirmed").state == "skipped_stale"
    j = svc.enqueue("b2", "reminder", "e", "09123456789", v, now, 60)
    assert svc.process(j, now, "cancelled").state == "skipped_not_applicable" and not svc.clients["kavenegar"].calls

    # 5. quiet hours: reminder deferred to 08:00, confirmation immediate, too-short expiry dropped
    q = {"enabled": True, "start": "22:00", "end": "08:00", "applies_to": ["reminder"]}
    night = datetime(2026, 12, 20, 23, 30)
    svc = mk(quiet=q)
    j = svc.enqueue("b3", "reminder", "e", "09123456789", v, night, 600)
    assert svc.process(j, night, "confirmed").state == "deferred" and j.next_at == datetime(2026, 12, 21, 8, 0)
    assert svc.process(j, j.next_at, "confirmed").state == "sent"
    assert svc.process(svc.enqueue("b3", "confirmation", "e", "09123456789", v, night, 120), night, "confirmed").state == "sent"
    assert svc.process(svc.enqueue("b4", "reminder", "e", "09123456789", v, night, 60), night, "confirmed").state == "skipped_stale"

    # 6. transient x2 then success: backoff 30s, 60s
    svc = mk(clients={"kavenegar": FakeSms(SmsError("transient"), SmsError("transient"))})
    j = svc.enqueue("b5", "confirmation", "e", "09123456789", v, now, 120); delays, t = [], now
    while j.state in ("pending", "retry"):
        svc.process(j, t, "confirmed")
        if j.state == "retry":
            delays.append(int((j.next_at - t).total_seconds())); t = j.next_at
    assert j.state == "sent" and delays == [30, 60]

    # 7. definite failure on primary -> fallback; both fail -> operator alert; invalid number -> no fallback
    svc = mk(fallback="smsir", clients={"kavenegar": FakeSms(SmsError("no_credit"))})
    j = svc.process(svc.enqueue("b6", "confirmation", "e", "09123456789", v, now, 120), now, "confirmed")
    assert j.state == "sent" and j.provider_used == "smsir" and svc.alerts == ["kavenegar: no_credit"]
    svc = mk(fallback="smsir", clients={"kavenegar": FakeSms(SmsError("auth")), "smsir": FakeSms(SmsError("auth"))})
    assert svc.process(svc.enqueue("b7", "confirmation", "e", "09123456789", v, now, 120), now, "confirmed").state == "needs_operator"
    svc = mk(fallback="smsir", clients={"kavenegar": FakeSms(SmsError("invalid_number"))})
    assert svc.process(svc.enqueue("b8", "confirmation", "e", "09123456789", v, now, 120), now, "confirmed").state == "failed" and not svc.clients["smsir"].calls

    # 8. ambiguous: at_most_once -> unknown, no resend, no failover; at_least_once -> one retry
    svc = mk(fallback="smsir", clients={"kavenegar": FakeSms(SmsError("ambiguous"))})
    j = svc.process(svc.enqueue("b9", "reminder", "e", "09123456789", v, now, 60, "at_most_once"), now, "confirmed")
    assert j.state == "unknown" and len(svc.clients["kavenegar"].calls) == 1 and not svc.clients["smsir"].calls
    svc = mk(clients={"kavenegar": FakeSms(SmsError("ambiguous"))})
    j = svc.enqueue("b10", "confirmation", "e", "09123456789", v, now, 120)
    assert svc.process(j, now, "confirmed").state == "retry" and svc.process(j, j.next_at, "confirmed").state == "sent"

    # 9. dry run sends nothing
    svc = mk(dry_run=True)
    assert svc.process(svc.enqueue("b11", "confirmation", "e", "09123456789", v, now, 120), now, "confirmed").state == "dry_run"
    assert not svc.clients["kavenegar"].calls and svc.dry_log[0]["method"] == "verify_lookup"
    print("sms_gateway self-test: OK")


if __name__ == "__main__":
    _self_test()
