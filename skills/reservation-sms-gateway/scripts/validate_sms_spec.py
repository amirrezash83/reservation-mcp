#!/usr/bin/env python3
"""Validate sms.yaml, optionally cross-checking a workflow.yaml.

Usage: python validate_sms_spec.py sms.yaml [--workflow workflow.yaml]
Exit code 0 = valid, 1 = errors.
"""
import math
import re
import sys

import yaml

PROVIDERS = {"kavenegar", "smsir", "melipayamak", "faraz"}
SENSITIVE = {"reason", "diagnosis", "symptoms", "notes", "note", "national_id", "address", "phone", "email"}
SAMPLE_LEN = {"business": 12, "date": 10, "time": 5, "code": 6, "minutes": 2}
SPECIAL_KEYS = {"reminder", "payment_request", "meet_link"}   # triggered by effects other than send_sms:<key>
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def segments(text: str) -> int:
    units = len(text.encode("utf-16-le")) // 2
    single, multi = (160, 153) if all(ord(c) < 128 for c in text) else (70, 67)
    return 0 if not units else (1 if units <= single else math.ceil(units / multi))


def _ph(v) -> bool:
    return isinstance(v, str) and v.startswith("${") and v.endswith("}")


def _check_provider_block(p: str, b: dict, e: list) -> None:
    if not isinstance(b, dict):
        e.append(f"providers.{p}: config block missing")
        return
    if p == "kavenegar":
        if not _ph(b.get("api_key")): e.append("providers.kavenegar.api_key must be an ${ENV_VAR} placeholder")
        if not b.get("sender"): e.append("providers.kavenegar.sender (sender line) is required")
    elif p == "smsir":
        if not _ph(b.get("api_key")): e.append("providers.smsir.api_key must be an ${ENV_VAR} placeholder")
        if not b.get("line_number"): e.append("providers.smsir.line_number is required")
    elif p == "melipayamak":
        if b.get("auth") == "token":
            if not _ph(b.get("token")): e.append("providers.melipayamak.token must be an ${ENV_VAR} placeholder")
        elif b.get("auth") == "password":
            for k in ("username", "password"):
                if not _ph(b.get(k)): e.append(f"providers.melipayamak.{k} must be an ${{ENV_VAR}} placeholder")
        else:
            e.append("providers.melipayamak.auth must be 'token' or 'password'")
        if not b.get("from"): e.append("providers.melipayamak.from (line) is required")
    elif p == "faraz":
        if b.get("api_generation") not in ("edge", "rest_v1"):
            e.append("providers.faraz.api_generation must be 'edge' or 'rest_v1' (several API generations exist; pin one)")
        if not _ph(b.get("api_key")): e.append("providers.faraz.api_key must be an ${ENV_VAR} placeholder")
        if not b.get("originator"): e.append("providers.faraz.originator is required")


def _check_mapping(p: str, key: str, m: dict, vars_: set, e: list, w: list) -> None:
    where = f"templates.{key}.provider_templates.{p}"
    if not isinstance(m, dict):
        e.append(f"{where}: missing (mode 'template' needs a mapping for every selected provider)")
        return
    if p == "kavenegar":
        if not m.get("template"): e.append(f"{where}.template (template name) is required")
        used = m.get("tokens")
        if not isinstance(used, list) or not used: e.append(f"{where}.tokens must be a non-empty ordered list")
        else:
            if len(used) > 3: w.append(f"{where}: more than 3 tokens; Kavenegar lookup commonly has token, token2, token3 (+ token10/token20); confirm in the panel")
    elif p == "smsir":
        if not isinstance(m.get("template_id"), int): e.append(f"{where}.template_id must be an integer")
        used = list((m.get("params") or {}).values())
        if not used: e.append(f"{where}.params must map parameter names to variables")
    elif p == "melipayamak":
        if not isinstance(m.get("body_id"), int): e.append(f"{where}.body_id must be an integer")
        used = m.get("args")
        if not isinstance(used, list) or not used: e.append(f"{where}.args must be a non-empty ordered list")
    else:
        if not m.get("pattern_code"): e.append(f"{where}.pattern_code is required")
        used = list((m.get("params") or {}).values())
        if not used: e.append(f"{where}.params must map placeholder names to variables")
    for v in (used if isinstance(used, list) else []):
        if v not in vars_:
            e.append(f"{where}: variable '{v}' is not declared in vars")


def validate(spec: dict, wf: dict | None = None) -> tuple[list[str], list[str]]:
    e, w = [], []
    s = spec.get("sms", {})
    if not s.get("enabled"):
        return e, ["sms.enabled is false: nothing to validate"]
    if s.get("mode") not in ("dry_run", "live"):
        e.append("sms.mode must be dry_run | live")

    prov, fb = s.get("provider"), s.get("fallback_provider")
    if prov not in PROVIDERS:
        e.append(f"sms.provider must be one of {sorted(PROVIDERS)}")
    if fb is not None:
        if fb not in PROVIDERS: e.append(f"sms.fallback_provider must be one of {sorted(PROVIDERS)} or null")
        elif fb == prov: e.append("fallback_provider must differ from provider")
    selected = [p for p in (prov, fb) if p in PROVIDERS]
    blocks = s.get("providers", {}) or {}
    for p in selected:
        _check_provider_block(p, blocks.get(p), e)

    snd = s.get("sending", {})
    templates = s.get("templates", {}) or {}
    if snd.get("via") != "outbox":
        e.append("sending.via must be 'outbox' (SMS calls must never run inside the booking request)")
    if not (isinstance(snd.get("retry", {}).get("max"), int) and snd["retry"]["max"] >= 1):
        e.append("sending.retry.max must be an integer >= 1")
    qh = snd.get("quiet_hours", {})
    if qh.get("enabled"):
        for k in ("start", "end"):
            if not HHMM.match(str(qh.get(k, ""))): e.append(f"quiet_hours.{k} must be HH:MM")
        for k in qh.get("applies_to", []):
            if k not in templates: e.append(f"quiet_hours.applies_to references unknown template '{k}'")
        if "confirmation" in qh.get("applies_to", []):
            w.append("quiet hours apply to 'confirmation': customers will not get an immediate confirmation at night")
    lc = snd.get("low_credit_alert", {})
    if lc.get("enabled") and not (isinstance(lc.get("threshold_messages"), int) and lc["threshold_messages"] >= 1):
        e.append("low_credit_alert.threshold_messages must be an integer >= 1")
    if not lc.get("enabled"):
        w.append("low_credit_alert is off: running out of credit silently stops confirmations")

    if not templates:
        e.append("sms.templates is empty")
    for key, t in templates.items():
        vars_ = t.get("vars", [])
        if t.get("mode") not in ("template", "text"): e.append(f"templates.{key}.mode must be template | text")
        if t.get("guarantee") not in ("at_least_once", "at_most_once"): e.append(f"templates.{key}.guarantee must be at_least_once | at_most_once")
        if not (isinstance(t.get("expire_after_minutes"), int) and t["expire_after_minutes"] >= 1):
            e.append(f"templates.{key}.expire_after_minutes is required (stale messages must not be sent late)")
        text = t.get("text", "")
        if not text: e.append(f"templates.{key}.text is required (also the free-text fallback)")
        placeholders = set(re.findall(r"\{(\w+)\}", text))
        for ph in placeholders - set(vars_):
            e.append(f"templates.{key}.text uses {{{ph}}} which is not in vars")
        for v in set(vars_) - placeholders:
            w.append(f"templates.{key}: variable '{v}' is declared but not used in text")
        bad = {v.lower() for v in vars_} & SENSITIVE
        if bad:
            e.append(f"templates.{key}: sensitive variable(s) {sorted(bad)} must not be sent by SMS")
        sample = re.sub(r"\{(\w+)\}", lambda m: "x" * SAMPLE_LEN.get(m.group(1), 8), text)
        n = segments(sample)
        if n > 2: w.append(f"templates.{key}: about {n} SMS segments per message (Persian text: 70 chars first, 67 after); shorten to save cost")
        if re.search(r"https?://|www\.", text): w.append(f"templates.{key}: link in text; links are often filtered, prefer a registered template or no link")
        if t.get("mode") == "template":
            pts = t.get("provider_templates", {}) or {}
            for p in selected:
                _check_mapping(p, key, pts.get(p), set(vars_), e, w)

    if wf:
        trans = wf.get("transitions", [])
        effects = [x for tr in trans for x in (tr.get("effects") or [])]
        wf_keys = {x.split(":", 1)[1] for x in effects if x.startswith("send_sms:")}
        for k in sorted(wf_keys - set(templates)):
            e.append(f"workflow effect send_sms:{k} has no template '{k}' in sms.yaml")
        if "schedule_reminders" in effects and "reminder" not in templates:
            e.append("workflow schedules reminders but sms.yaml has no 'reminder' template")
        if "notify_customer_pay" in effects and "payment_request" not in templates:
            w.append("workflow has notify_customer_pay but sms.yaml has no 'payment_request' template")
        for k in templates:
            if k not in wf_keys and k not in SPECIAL_KEYS:
                w.append(f"template '{k}' is never triggered by a send_sms:{k} effect in workflow.yaml")
        if "payment_request" in templates and wf.get("policies", {}).get("payment") in (None, "none"):
            w.append("payment_request template exists but the workflow has no payment")
        if wf.get("policies", {}).get("reminders_hours_before") and qh.get("enabled") and "reminder" not in qh.get("applies_to", []):
            w.append("quiet hours are on but do not apply to 'reminder'; reminders may go out at night")
    return e, w


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    spec = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
    wf = None
    if "--workflow" in sys.argv:
        wf = yaml.safe_load(open(sys.argv[sys.argv.index("--workflow") + 1], encoding="utf-8"))
    errors, warnings = validate(spec, wf)
    for x in warnings: print(f"WARN  {x}", file=sys.stderr)
    for x in errors: print(f"ERROR {x}", file=sys.stderr)
    print(f"{'INVALID' if errors else 'VALID'}: {len(errors)} errors, {len(warnings)} warnings", file=sys.stderr)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
