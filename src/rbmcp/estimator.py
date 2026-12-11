"""Heuristic planning estimates. Numbers are rough defaults, NOT quotes.

Every assumption is returned to the caller so the user sees what drove the result.
"""
from .models import BusinessRequirements, CostEstimate, TechnicalRequirements

BASE_IN, BASE_OUT = 12_000, 20_000      # tokens for PRD+arch+config generation
PER_FEATURE_OUT = 1_500


def _server_spec(bookings: int) -> dict:
    if bookings <= 500:
        return {"tier": "small", "vcpu": 1, "ram_gb": 2, "disk_gb": 20}
    if bookings <= 5_000:
        return {"tier": "medium", "vcpu": 2, "ram_gb": 4, "disk_gb": 40}
    return {"tier": "large", "vcpu": 4, "ram_gb": 8, "disk_gb": 80}


def estimate(biz: BusinessRequirements, tech: TechnicalRequirements) -> CostEstimate:
    msgs = 0
    if tech.sms_provider:
        msgs = 2                       # confirmation + reminder
        if biz.manual_approval:
            msgs += 1                  # approval/rejection notice
    sms = biz.monthly_bookings * msgs
    n = len(biz.features)
    return CostEstimate(
        generation_tokens_in=BASE_IN + n * 300,
        generation_tokens_out=BASE_OUT + n * PER_FEATURE_OUT,
        monthly_sms=sms,
        server_spec=_server_spec(biz.monthly_bookings),
        assumptions=[
            f"{msgs} SMS per booking (confirm + reminder" + (" + approval notice)" if biz.manual_approval else ")") if msgs else "No SMS provider selected: 0 SMS",
            f"{n} selected features -> {PER_FEATURE_OUT} output tokens each (heuristic)",
            "Server tier chosen from monthly bookings only; load peaks not modeled",
            "Prices intentionally omitted: SMS/gateway/hosting tariffs change, check providers",
        ],
    )
