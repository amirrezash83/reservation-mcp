"""FastMCP entrypoint. Tools are thin: validate -> check phase -> mutate state -> save."""
from __future__ import annotations

from typing import Literal

import yaml
from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError

from . import catalog, generators, skills
from .estimator import estimate, fingerprint, load_pricing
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


def _require_valid_specs(s):
    bad = sorted(name for name, ok in s.specs.items() if not ok)
    if bad:
        raise ToolError(f"Fix and re-validate these specs first (validate_spec): {bad}")


def _require_estimate_approved(s):
    e = s.estimate
    if s.estimate_declined:
        raise ToolError("The user declined the estimate. Do not generate; re-estimate after changes.")
    if not e or s.estimate_approved_fingerprint != e.fingerprint \
            or fingerprint(s.business, s.technical, e.model) != e.fingerprint:
        raise ToolError("The estimate is not approved for the current requirements. Call estimate_token_and_cost, "
                        "show it to the user, ask whether to run, then approve_estimate.")


def _integration_skills(t, b=None) -> list[str]:
    chosen = [
        (t.sms_provider, "reservation-sms-gateway"),
        (t.payment_provider, "reservation-payment-handler"),
        (t.google_calendar, "reservation-google-integration"),
        (bool(b and "visual_map_picker" in b.features), "reservation-visual-map"),
    ]
    return [name for wanted, name in chosen if wanted]


# ---- Skills -----------------------------------------------------------------------
@mcp.tool
def list_skills() -> list[dict]:
    """List design skills (name + description). Read one with read_skill before doing that kind of work."""
    try:
        return [{"name": v["name"], "description": v["description"]} for v in skills.index().values()]
    except skills.SkillError as e:
        raise ToolError(str(e))


@mcp.tool
def read_skill(name: str, file: str | None = None) -> dict:
    """Read a skill's instructions, or one of its files (references/, assets/). Also returns the file list."""
    try:
        return skills.read(name, file)
    except (skills.SkillError, UnicodeDecodeError) as e:
        raise ToolError(str(e))


@mcp.tool
def validate_spec(project_id: str, skill_name: str, content: str) -> dict:
    """Validate a YAML spec with the skill's validator and save it. Validate workflow.yaml first.
    Invalid specs block generate_reservation_config and deploy until fixed."""
    s = _load(project_id)
    wf_name = "reservation-workflow-designer"
    wf_path = store.root / s.project_id / "artifacts" / "workflow.yaml"
    art = store.root / s.project_id / "artifacts"
    workflow = wf_path.read_text(encoding="utf-8") if wf_path.exists() else None
    others = {f: (art / f).read_text(encoding="utf-8") for f in ("database.yaml", "admin-panel.yaml") if (art / f).exists()}
    try:
        ok, output = skills.validate(skill_name, content, workflow, others)
    except skills.SkillError as e:
        raise ToolError(str(e))
    revalidate = []
    spec_file = skills.SPEC_FILES[skill_name]
    previous = workflow if skill_name == wf_name else others.get(spec_file)
    if skill_name == wf_name and workflow != content:
        # other specs were checked against the old workflow
        revalidate = sorted(n for n in s.specs if n != wf_name)
    elif spec_file in ("database.yaml", "admin-panel.yaml") and previous != content:
        # the visual map was cross-checked against the old database/admin spec
        revalidate = [n for n in ("reservation-visual-map",) if n in s.specs]
    s.specs.update({n: False for n in revalidate})
    rel = store.write_artifact(s, skills.SPEC_FILES[skill_name], content)
    s.specs[skill_name] = ok
    store.save(s)
    return {"valid": ok, "output": output, "artifact": rel, "revalidate": revalidate}


# ---- Phase 1: business discovery -------------------------------------------------
@mcp.tool
def start_business_discovery(domain_id: str) -> dict:
    """Create a project workspace and begin business discovery. domain_id must be one of the 20 supported domains."""
    if domain_id not in catalog.DOMAIN_IDS:
        raise ToolError(f"Unknown domain_id '{domain_id}'. Valid: {sorted(catalog.DOMAIN_IDS)}")
    s = store.create(domain_id)
    return {"project_id": s.project_id, "domain": next(d for d in catalog.DOMAINS if d["id"] == domain_id),
            "next": "Call get_feature_catalog, discuss needs with the user, then submit_business_requirements.",
            "next_skills": ["reservation-workflow-designer"]}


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
    return {"project_id": s.project_id, "phase": s.phase.value, "next": "start_technical_discovery", "next_skills": ["reservation-workflow-designer"]}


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
    return {"project_id": s.project_id, "phase": s.phase.value, "next": "estimate_token_and_cost", "next_skills": _integration_skills(requirements, s.business)}


@mcp.tool
def estimate_token_and_cost(project_id: str, model: str | None = None) -> dict:
    """Estimate total tokens and cost of building this project from the collected requirements.
    Show the numbers to the user, then ASK whether to run the build. Do not generate anything until
    the user answers; then call approve_estimate with their answer. `model` picks the price table."""
    s = _load(project_id, Phase.TECHNICAL_DONE)
    try:
        s.estimate = estimate(s.business, s.technical, model)
    except ValueError as e:
        raise ToolError(str(e))
    s.estimate_approved_fingerprint = None
    s.estimate_declined = False
    _advance(s, Phase.ESTIMATED)
    store.save(s)
    e = s.estimate
    out = e.model_dump()
    out["available_models"] = sorted(load_pricing()["models"])
    out["ask_user"] = (
        f"Tell the user: building needs about {e.total_tokens:,} tokens "
        f"(range {e.tokens_range['low']:,}-{e.tokens_range['high']:,}) and roughly "
        f"${e.cost_usd['likely']} (range ${e.cost_usd['low']}-${e.cost_usd['high']}) on {e.model}. "
        "Mention the main assumptions, then ask: run the build or not? "
        "Wait for the answer, then call approve_estimate.")
    return out


@mcp.tool
async def approve_estimate(project_id: str, user_decision: Literal["run", "cancel"], ctx: Context) -> dict:
    """Record the user's run/cancel decision on the estimate. Pass user_decision only from the user's own
    answer, never your own guess. Clients that support it also show the user a confirmation prompt."""
    s = _load(project_id, Phase.ESTIMATED)
    e = s.estimate
    if fingerprint(s.business, s.technical, e.model) != e.fingerprint:
        raise ToolError("Requirements changed since the estimate. Call estimate_token_and_cost again.")
    decision, confirmed_by = user_decision, "model_argument"
    try:
        r = await ctx.elicit(
            f"Build '{s.business.business_name}'? About {e.total_tokens:,} tokens, roughly "
            f"${e.cost_usd['likely']} (range ${e.cost_usd['low']}-${e.cost_usd['high']}) on {e.model}.",
            response_type=["run", "cancel"])
        decision = r.data if r.action == "accept" else "cancel"
        confirmed_by = "user_prompt"
    except Exception:
        pass  # client cannot prompt the user: fall back to the decision passed in
    if decision == "run":
        s.estimate_approved_fingerprint, s.estimate_declined = e.fingerprint, False
    else:
        s.estimate_approved_fingerprint, s.estimate_declined = None, True
    store.save(s)
    if decision == "run":
        return {"approved": True, "confirmed_by": confirmed_by, "next": "generate_prd"}
    return {"approved": False, "confirmed_by": confirmed_by, "next": "Nothing was built. Change requirements or the model and call estimate_token_and_cost again."}


# ---- Phase 3: generation ---------------------------------------------------------
@mcp.tool
def generate_prd(project_id: str) -> dict:
    """Generate the project-specific PRD (markdown)."""
    s = _load(project_id, Phase.ESTIMATED)
    _require_estimate_approved(s)
    rel = store.write_artifact(s, "PRD.md", generators.render_prd(s))
    _advance(s, Phase.PRD_GENERATED)
    store.save(s)
    return {"artifact": rel, "phase": s.phase.value,
            "next_skills": ["reservation-database", "reservation-api"]}


@mcp.tool
def generate_architecture(project_id: str) -> dict:
    """Generate architecture doc with a Mermaid diagram."""
    s = _load(project_id, Phase.PRD_GENERATED)
    _require_estimate_approved(s)
    rel = store.write_artifact(s, "ARCHITECTURE.md", generators.render_architecture(s))
    _advance(s, Phase.ARCH_GENERATED)
    store.save(s)
    return {"artifact": rel, "phase": s.phase.value,
            "next_skills": ["reservation-database", "reservation-api", "reservation-admin-panel", "reservation-visual-map", "booking-wizard-ui"]}


@mcp.tool
def generate_reservation_config(project_id: str) -> dict:
    """Generate config.yaml, docker-compose.yml and .env.example (scaffold)."""
    s = _load(project_id, Phase.ARCH_GENERATED)
    _require_estimate_approved(s)
    _require_valid_specs(s)
    files = [
        store.write_artifact(s, "config.yaml", yaml.safe_dump(generators.build_config(s), sort_keys=False, allow_unicode=True)),
        store.write_artifact(s, "docker-compose.yml", generators.render_compose(s)),
        store.write_artifact(s, ".env.example", generators.render_env_example(s)),
    ]
    _advance(s, Phase.CONFIG_GENERATED)
    store.save(s)
    return {"artifacts": files, "phase": s.phase.value, "next_skills": ["reservation-deployment"],
            "next": "Ask the user for explicit approval, then call deploy_reservation_system(approved=True)."}


# ---- Deploy / verify (human-approval gated) --------------------------------------
@mcp.tool
def deploy_reservation_system(project_id: str, human_approved: bool = False) -> dict:
    """Deploy the generated system. REQUIRES explicit human approval: set human_approved=True only after the user clearly says yes."""
    s = _load(project_id, Phase.CONFIG_GENERATED)
    if not human_approved:
        raise ToolError("Deployment requires explicit human approval. Ask the user, then retry with human_approved=True.")
    _require_valid_specs(s)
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
