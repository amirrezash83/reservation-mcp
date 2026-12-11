"""Template-based artifact generators (foundation level: simple, deterministic).

Later these can be enriched, but the tool contracts stay the same.
"""
import yaml

from .catalog import DOMAINS, FEATURES
from .models import ProjectState

_FEATURE_FA = {f["id"]: f["fa"] for f in FEATURES}


def _domain_fa(domain_id: str) -> str:
    return next((d["fa"] for d in DOMAINS if d["id"] == domain_id), domain_id)


def render_prd(s: ProjectState) -> str:
    b, t, e = s.business, s.technical, s.estimate
    feats = "\n".join(f"- {_FEATURE_FA.get(f, f)} (`{f}`)" for f in b.features) or "- (none)"
    return f"""# PRD: {b.business_name}

**حوزه:** {_domain_fa(s.domain_id)}  |  **پروژه:** `{s.project_id}`

## خلاصه
{b.description or '—'}

## ظرفیت و حجم
- رزرو ماهانه: {b.monthly_bookings}
- ظرفیت هر اسلات: {b.seats_per_slot}
- بافر بین جلسات: {b.buffer_minutes} دقیقه
- تایید دستی: {'بله' if b.manual_approval else 'خیر'}
- بیعانه: {'بله' if b.deposit_required else 'خیر'}
- زبان‌ها: {', '.join(b.languages)} (RTL: {'بله' if b.rtl else 'خیر'})

## قابلیت‌های انتخابی
{feats}

## یکپارچه‌سازی
- پیامک: {t.sms_provider or '—'}
- پرداخت: {t.payment_provider or '—'}
- Google Calendar: {'بله' if t.google_calendar else 'خیر'}
- وب‌هوک n8n: {'بله' if t.n8n_webhooks else 'خیر'}

## منابع پیشنهادی
{e.server_spec}
"""


def render_architecture(s: ProjectState) -> str:
    t = s.technical
    lines = [
        "flowchart LR",
        "  U[Customer / Admin] --> WEB[Next.js RTL UI]",
        "  WEB --> API[FastAPI]",
        "  API --> DB[(PostgreSQL)]",
        "  API --> Q[(Redis queue)]",
        "  Q --> W[Worker Celery/ARQ]",
    ]
    if t.sms_provider:
        lines.append(f"  W --> SMS[{t.sms_provider}]")
    if t.payment_provider:
        lines.append(f"  API --> PAY[{t.payment_provider}]")
    if t.google_calendar:
        lines.append("  API --> GCAL[Google Calendar]")
    if t.n8n_webhooks:
        lines.append("  W --> N8N[n8n Webhooks]")
    return f"# Architecture: {s.business.business_name}\n\n```mermaid\n" + "\n".join(lines) + "\n```\n"


def build_config(s: ProjectState) -> dict:
    b, t = s.business, s.technical
    return {
        "project_id": s.project_id,
        "business": {"name": b.business_name, "domain": s.domain_id, "languages": b.languages, "rtl": b.rtl},
        "booking": {
            "seats_per_slot": b.seats_per_slot,
            "buffer_minutes": b.buffer_minutes,
            "manual_approval": b.manual_approval,
            "deposit_required": b.deposit_required,
        },
        "features": b.features,
        "integrations": {
            "sms": {"provider": t.sms_provider, "api_key": "${SMS_API_KEY}"} if t.sms_provider else None,
            "payment": {"provider": t.payment_provider, "merchant_id": "${PAYMENT_MERCHANT_ID}"} if t.payment_provider else None,
            "google_calendar": t.google_calendar,
            "webhooks": {"enabled": t.n8n_webhooks, "urls": t.webhook_urls},
        },
    }


def render_compose(s: ProjectState) -> str:
    """Scaffold only: api/web images are placeholders until the runtime templates exist."""
    compose = {
        "services": {
            "db": {"image": "postgres:16", "environment": {"POSTGRES_PASSWORD": "${DB_PASSWORD}"},
                   "volumes": ["pgdata:/var/lib/postgresql/data"]},
            "redis": {"image": "redis:7"},
            "api": {"image": "reservation-api:latest", "env_file": ".env",
                    "volumes": ["./config.yaml:/app/config.yaml:ro"], "depends_on": ["db", "redis"], "ports": ["8000:8000"]},
            "worker": {"image": "reservation-api:latest", "command": "celery -A app.worker worker",
                       "env_file": ".env", "depends_on": ["db", "redis"]},
            "web": {"image": "reservation-web:latest", "depends_on": ["api"], "ports": ["3000:3000"]},
        },
        "volumes": {"pgdata": {}},
    }
    return yaml.safe_dump(compose, sort_keys=False)


def render_env_example(s: ProjectState) -> str:
    return "DB_PASSWORD=change-me\nSMS_API_KEY=\nPAYMENT_MERCHANT_ID=\n"
