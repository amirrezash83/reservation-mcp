"""Pydantic models: the single source of truth for project state."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Phase(str, Enum):
    """Linear pipeline. Each tool declares the minimum phase it requires."""
    CREATED = "created"
    BUSINESS_DONE = "business_done"
    TECH_STARTED = "tech_started"
    TECHNICAL_DONE = "technical_done"
    ESTIMATED = "estimated"
    PRD_GENERATED = "prd_generated"
    ARCH_GENERATED = "arch_generated"
    CONFIG_GENERATED = "config_generated"
    DEPLOYED = "deployed"


PHASE_ORDER = list(Phase)


def phase_at_least(current: Phase, required: Phase) -> bool:
    return PHASE_ORDER.index(current) >= PHASE_ORDER.index(required)


class KnowledgeLevel(str, Enum):
    NON_TECHNICAL = "non_technical"
    DEVELOPER = "developer"
    SYSTEM_EXPERT = "system_expert"


class BusinessRequirements(BaseModel):
    business_name: str = Field(min_length=1)
    description: str = ""
    features: list[str] = Field(default_factory=list, description="Feature ids from get_feature_catalog")
    monthly_bookings: int = Field(ge=0, description="Expected bookings per month")
    seats_per_slot: int = Field(default=1, ge=1)
    buffer_minutes: int = Field(default=0, ge=0)
    manual_approval: bool = False
    deposit_required: bool = False
    team_size: int = Field(default=1, ge=1)
    languages: list[str] = Field(default_factory=lambda: ["fa"])
    rtl: bool = True
    notes: str = ""


class TechnicalRequirements(BaseModel):
    knowledge_level: KnowledgeLevel
    sms_provider: str | None = None
    payment_provider: str | None = None
    google_calendar: bool = False
    n8n_webhooks: bool = False
    webhook_urls: list[str] = Field(default_factory=list)
    deploy_host: str = "localhost"
    notes: str = ""


class CostEstimate(BaseModel):
    """Planning estimate of building the project. Heuristic, see estimator.py."""
    generation_tokens_in: int
    generation_tokens_out: int
    monthly_sms: int
    server_spec: dict
    assumptions: list[str]
    model: str = ""
    total_tokens: int = 0
    tokens_range: dict = Field(default_factory=dict)
    cost_usd: dict = Field(default_factory=dict)
    components: list[dict] = Field(default_factory=list)
    pricing: dict = Field(default_factory=dict)
    fingerprint: str = ""


class ProjectState(BaseModel):
    project_id: str
    created_at: str = Field(default_factory=utcnow)
    updated_at: str = Field(default_factory=utcnow)
    phase: Phase = Phase.CREATED
    domain_id: str
    business: BusinessRequirements | None = None
    technical: TechnicalRequirements | None = None
    estimate: CostEstimate | None = None
    artifacts: dict[str, str] = Field(default_factory=dict, description="name -> relative file path")
    specs: dict[str, bool] = Field(default_factory=dict, description="skill name -> last validation passed")
    estimate_approved_fingerprint: str | None = None
    estimate_declined: bool = False
    deploy_approved: bool = False
    deployment: dict = Field(default_factory=dict)
