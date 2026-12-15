"""Planning estimate of what it costs to BUILD the project: tokens + money, plus SMS volume and server size.

Everything here is a transparent heuristic, not a quote. The component sizes below are rough
defaults (unvalidated against real runs); each assumption is returned so the user sees what drove the number.
"""
from __future__ import annotations

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path

import yaml

from . import skills
from .models import BusinessRequirements, CostEstimate, TechnicalRequirements

CHARS_PER_TOKEN = 3.5          # conservative for markdown/yaml
BASE_CONTEXT = 8_000           # system prompt + tool definitions per component session
SHARED_NOTES = 2_000           # summaries of earlier artifacts carried forward
REFERENCE_ALLOWANCE = 3_000    # references/examples read besides SKILL.md
FALLBACK_SKILL_TOKENS = 3_000
RANGE_LOW, RANGE_HIGH = 0.6, 2.5   # rework, retries and validator fix loops are the main uncertainty
OVERHEAD = 1.25                # debugging / integration turns on top of per-component work

# name: (skill, base output tokens, per-feature output tokens, validated by a skill validator)
COMPONENTS = {
    "prd": (None, 4_000, 300),
    "architecture": (None, 3_000, 100),
    "config": (None, 2_500, 0),
    "workflow": ("reservation-workflow-designer", 2_000, 200),
    "database": ("reservation-database", 6_000, 400),
    "api": ("reservation-api", 10_000, 800),
    "admin_panel": ("reservation-admin-panel", 7_000, 500),
    "booking_ui": ("booking-wizard-ui", 9_000, 600),
    "deployment": ("reservation-deployment", 3_500, 0),
}


def _server_spec(bookings: int) -> dict:
    if bookings <= 500:
        return {"tier": "small", "vcpu": 1, "ram_gb": 2, "disk_gb": 20}
    if bookings <= 5_000:
        return {"tier": "medium", "vcpu": 2, "ram_gb": 4, "disk_gb": 40}
    return {"tier": "large", "vcpu": 4, "ram_gb": 8, "disk_gb": 80}


@lru_cache
def load_pricing() -> dict:
    path = Path(os.environ.get("RB_PRICING_FILE") or Path(__file__).with_name("pricing.yaml"))
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _skill_tokens(name: str | None) -> int:
    if not name:
        return 0
    try:
        main = skills.index()[name]["main"]
        return int(len(main.read_text(encoding="utf-8")) / CHARS_PER_TOKEN) + REFERENCE_ALLOWANCE
    except (skills.SkillError, KeyError, OSError):
        return FALLBACK_SKILL_TOKENS


def _components(biz: BusinessRequirements, tech: TechnicalRequirements) -> dict[str, tuple[str | None, int]]:
    """name -> (skill, output tokens) for every part that will be built for this project."""
    n = len(biz.features)
    out = {k: (skill, base + n * per) for k, (skill, base, per) in COMPONENTS.items()}
    extra_langs = max(0, len(biz.languages) - 1)
    skill, o = out["booking_ui"]
    out["booking_ui"] = (skill, o + extra_langs * 1_000)
    if tech.sms_provider:
        out["sms"] = ("reservation-sms-gateway", 3_000 + (1_000 if biz.manual_approval else 0))
    if tech.payment_provider:
        out["payment"] = ("reservation-payment-handler", 5_000 + (1_500 if biz.deposit_required else 0))
    if tech.google_calendar:
        out["google_calendar"] = ("reservation-google-integration", 4_000)
    if tech.n8n_webhooks:
        out["webhooks"] = (None, 2_000)
    out["tests"] = (None, 1_200 * len(out))
    return out


def _component_tokens(skill: str | None, out_tokens: int, req_tokens: int) -> tuple[int, int, int]:
    """(billed input, fresh input, output) for one agent session building one component."""
    turns = 8 + out_tokens // 1_500
    c0 = BASE_CONTEXT + req_tokens + SHARED_NOTES + _skill_tokens(skill)
    growth = out_tokens / turns
    billed_in = turns * c0 + growth * turns * (turns + 1) / 2   # context is re-sent every turn
    fresh_in = c0 + out_tokens                                  # content seen for the first time
    return int(billed_in * OVERHEAD), int(fresh_in * OVERHEAD), int(out_tokens * OVERHEAD)


def _usd(tokens: int, per_mtok: float) -> float:
    return tokens * per_mtok / 1_000_000


def fingerprint(biz: BusinessRequirements, tech: TechnicalRequirements, model: str) -> str:
    blob = json.dumps({"b": biz.model_dump(), "t": tech.model_dump(), "m": model}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def estimate(biz: BusinessRequirements, tech: TechnicalRequirements, model: str | None = None) -> CostEstimate:
    pricing = load_pricing()
    model = model or pricing["default_model"]
    if model not in pricing["models"]:
        raise ValueError(f"No pricing for '{model}'. Known: {sorted(pricing['models'])}")
    p = pricing["models"][model]

    req_tokens = int(len(biz.model_dump_json() + tech.model_dump_json()) / CHARS_PER_TOKEN)
    rows, tot_in, tot_fresh, tot_out = [], 0, 0, 0
    for name, (skill, out_tokens) in _components(biz, tech).items():
        billed, fresh, out = _component_tokens(skill, out_tokens, req_tokens)
        rows.append({"component": name, "input_tokens": billed, "output_tokens": out})
        tot_in, tot_fresh, tot_out = tot_in + billed, tot_fresh + fresh, tot_out + out

    cached = max(0, tot_in - tot_fresh)
    likely = _usd(tot_fresh, p["input"]) + _usd(cached, p["cache_read"]) + _usd(tot_out, p["output"])
    no_cache = _usd(tot_in, p["input"]) + _usd(tot_out, p["output"])
    total = tot_in + tot_out

    msgs = 0
    if tech.sms_provider:
        msgs = 2 + (1 if biz.manual_approval else 0)
    n = len(biz.features)
    return CostEstimate(
        generation_tokens_in=tot_in,
        generation_tokens_out=tot_out,
        monthly_sms=biz.monthly_bookings * msgs,
        server_spec=_server_spec(biz.monthly_bookings),
        model=model,
        total_tokens=total,
        tokens_range={"low": int(total * RANGE_LOW), "high": int(total * RANGE_HIGH)},
        cost_usd={"low": round(likely * RANGE_LOW, 2), "likely": round(likely, 2),
                  "high": round(likely * RANGE_HIGH, 2), "without_caching": round(no_cache, 2)},
        components=rows,
        pricing={"as_of": pricing["as_of"], "source": pricing["source"], "currency": pricing["currency"],
                 "input_per_mtok": p["input"], "output_per_mtok": p["output"], "cache_read_per_mtok": p["cache_read"]},
        fingerprint=fingerprint(biz, tech, model),
        assumptions=[
            f"Build = {len(rows)} components ({', '.join(r['component'] for r in rows)}), one agent session each, {n} selected features scale the larger ones",
            "Input tokens re-count the whole context every turn; the cost assumes prompt caching, 'without_caching' shows the cost if it is not used",
            f"Rework, retries and debugging are covered by a x{OVERHEAD} overhead; the low/high range is x{RANGE_LOW} to x{RANGE_HIGH} of the likely figure",
            "Component sizes are rough defaults, not measured; real runs can differ a lot",
            f"Prices: {pricing['currency']} list rates for {model} as of {pricing['as_of']}; batch discounts and subscription plans are not applied",
            "Server hosting, SMS and payment-gateway fees are not priced: tariffs differ by provider (monthly SMS volume is given)",
            "Server tier chosen from monthly bookings only; load peaks not modeled",
        ],
    )
