"""FastMCP entrypoint. Tools are thin: validate -> check phase -> mutate state -> save."""
from __future__ import annotations

import yaml
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from . import catalog, generators
from .estimator import estimate
from .models import (BusinessRequirements, KnowledgeLevel, Phase, TechnicalRequirements, phase_at_least)
from .state import ProjectNotFound, WorkspaceStore

mcp = FastMCP("reservation-builder")
store = WorkspaceStore()


def _load(project_id: str, required: Phase = Phase.CREATED):
    try:
        s = store.load(project_id)
    except ProjectNotFound as e:
        raise ToolError(str(e))
    if not phase_at_least(s.phase, required):
        raise ToolError(f"Phase '{s.phase.value}' too early; this step needs '{required.value}'. Complete previous steps first.")
    return s


def _advance(s, phase: Phase):
    """Only move forward, never regress (re-running a step keeps later progress)."""
    if not phase_at_least(s.phase, phase):
        s.phase = phase


# ---- Phase 1: business discovery -------------------------------------------------
@mcp.tool
def start_business_discovery(domain_id: str) -> dict:
    """Create a project workspace and begin business discovery. domain_id must be one of the 20 supported domains."""
    if domain_id not in catalog.DOMAIN_IDS:
        raise ToolError(f"Unknown domain_id '{domain_id}'. Valid: {sorted(catalog.DOMAIN_IDS)}")
    s = store.create(domain_id)
    return {"project_id": s.project_id, "domain": next(d for d in catalog.DOMAINS if d["id"] == domain_id),
            "next": "Call get_feature_catalog, discuss needs with the user, then submit_business_requirements."}


@mcp.tool
def get_feature_catalog() -> dict:
    """Reference catalog: features (with MVP priority), SMS providers and payment providers."""
    return {"domains": catalog.DOMAINS, "features": catalog.FEATURES,
            "sms_providers": catalog.SMS_PROVIDERS, "payment_providers": catalog.PAYMENT_PROVIDERS}


@mcp.tool
def submit_business_requirements(project_id: str, requirements: BusinessRequirements) -> dict:
    """Validate and store final business requirements."""
    s = _load(project_id)
    unknown = [f for f in requirements.features if f not in catalog.FEATURE_IDS]
    if unknown:
        raise ToolError(f"Unknown feature ids: {unknown}")
    s.business = requirements
    _advance(s, Phase.BUSINESS_DONE)
    store.save(s)
    return {"project_id": s.project_id, "phase": s.phase.value, "next": "start_technical_discovery"}


# ---- Phase 2: technical discovery ------------------------------------------------
@mcp.tool
def start_technical_discovery(project_id: str, knowledge_level: KnowledgeLevel) -> dict:
    """Begin technical discovery; questions/options adapt to the user's knowledge level."""
    s = _load(project_id, Phase.BUSINESS_DONE)
    _advance(s, Phase.TECH_STARTED)
    store.save(s)
    return {"questions": catalog.TECH_QUESTIONS[knowledge_level.value],
            "sms_options": catalog.SMS_PROVIDERS, "payment_options": catalog.PAYMENT_PROVIDERS}


@mcp.tool
def submit_technical_requirements(project_id: str, requirements: TechnicalRequirements) -> dict:
    """Store technical choices (SMS, payment/BNPL, calendar, webhooks)."""
    s = _load(project_id, Phase.TECH_STARTED)
    if requirements.sms_provider and requirements.sms_provider not in catalog.SMS_IDS:
        raise ToolError(f"Unknown sms_provider. Valid: {sorted(catalog.SMS_IDS)}")
    if requirements.payment_provider and requirements.payment_provider not in catalog.PAYMENT_IDS:
        raise ToolError(f"Unknown payment_provider. Valid: {sorted(catalog.PAYMENT_IDS)}")
    s.technical = requirements
    _advance(s, Phase.TECHNICAL_DONE)
    store.save(s)
    return {"project_id": s.project_id, "phase": s.phase.value, "next": "estimate_token_and_cost"}


@mcp.tool
def estimate_token_and_cost(project_id: str) -> dict:
    """Heuristic estimate of generation tokens, monthly SMS volume and server spec. Show to user before generating."""
    s = _load(project_id, Phase.TECHNICAL_DONE)
    s.estimate = estimate(s.business, s.technical)
    _advance(s, Phase.ESTIMATED)
    store.save(s)
    return s.estimate.model_dump()


# ---- Phase 3: generation ---------------------------------------------------------
@mcp.tool
def generate_prd(project_id: str) -> dict:
    """Generate the project-specific PRD (markdown)."""
    s = _load(project_id, Phase.ESTIMATED)
    rel = store.write_artifact(s, "PRD.md", generators.render_prd(s))
    _advance(s, Phase.PRD_GENERATED)
    store.save(s)
    return {"artifact": rel, "phase": s.phase.value}


@mcp.tool
def generate_architecture(project_id: str) -> dict:
    """Generate architecture doc with a Mermaid diagram."""
    s = _load(project_id, Phase.PRD_GENERATED)
    rel = store.write_artifact(s, "ARCHITECTURE.md", generators.render_architecture(s))
    _advance(s, Phase.ARCH_GENERATED)
    store.save(s)
    return {"artifact": rel, "phase": s.phase.value}


@mcp.tool
def generate_reservation_config(project_id: str) -> dict:
    """Generate config.yaml, docker-compose.yml and .env.example (scaffold)."""
    s = _load(project_id, Phase.ARCH_GENERATED)
    files = [
        store.write_artifact(s, "config.yaml", yaml.safe_dump(generators.build_config(s), sort_keys=False, allow_unicode=True)),
        store.write_artifact(s, "docker-compose.yml", generators.render_compose(s)),
        store.write_artifact(s, ".env.example", generators.render_env_example(s)),
    ]
    _advance(s, Phase.CONFIG_GENERATED)
    store.save(s)
    return {"artifacts": files, "phase": s.phase.value,
            "next": "Ask the user for explicit approval, then call deploy_reservation_system(approved=True)."}


# ---- Deploy / verify (human-approval gated) --------------------------------------
@mcp.tool
def deploy_reservation_system(project_id: str, human_approved: bool = False) -> dict:
    """Deploy the generated system. REQUIRES explicit human approval: set human_approved=True only after the user clearly says yes."""
    s = _load(project_id, Phase.CONFIG_GENERATED)
    if not human_approved:
        raise ToolError("Deployment requires explicit human approval. Ask the user, then retry with human_approved=True.")
    s.deploy_approved = True
    s.deployment = {"status": "approved_pending_executor", "note": "Docker executor not implemented in foundation build."}
    store.save(s)
    return s.deployment


@mcp.tool
def test_reservation_system(project_id: str) -> dict:
    """Automated checks of booking flow, webhooks and payment callback. (stub)"""
    _load(project_id, Phase.CONFIG_GENERATED)
    return {"status": "not_implemented", "planned_checks": ["booking_flow", "webhook_health", "payment_callback"]}


@mcp.tool
def get_deployment_status(project_id: str) -> dict:
    """Report deployment state for a project."""
    s = _load(project_id)
    return {"phase": s.phase.value, "deploy_approved": s.deploy_approved,
            "deployment": s.deployment or {"status": "not_deployed"}, "artifacts": s.artifacts}


def main():
    mcp.run()


if __name__ == "__main__":
    main()
