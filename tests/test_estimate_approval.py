import pytest
from fastmcp import Client
from fastmcp.client.elicitation import ElicitResult
from fastmcp.exceptions import ToolError

from rbmcp import server
from rbmcp.estimator import estimate
from rbmcp.models import BusinessRequirements, TechnicalRequirements
from rbmcp.state import WorkspaceStore

BIZ = {"business_name": "Clinic", "monthly_bookings": 800, "features": ["booking_form", "buffer"], "manual_approval": True}
TECH = {"knowledge_level": "developer", "sms_provider": "kavenegar", "payment_provider": "zarinpal"}


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", WorkspaceStore(tmp_path))


async def ready(c):
    async def call(tool, **kw):
        return (await c.call_tool(tool, kw)).data
    pid = (await call("start_business_discovery", domain_id="healthcare"))["project_id"]
    await call("submit_business_requirements", project_id=pid, requirements=BIZ)
    await call("start_technical_discovery", project_id=pid, knowledge_level="developer")
    await call("submit_technical_requirements", project_id=pid, requirements=TECH)
    return pid, call


def test_estimate_scales_with_scope_and_model():
    biz, tech = BusinessRequirements(**BIZ), TechnicalRequirements(**TECH)
    small = estimate(biz, TechnicalRequirements(knowledge_level="developer"))
    full = estimate(biz, tech)
    assert full.total_tokens > small.total_tokens
    assert estimate(biz, tech, "claude-opus-5-5").cost_usd["likely"] > full.cost_usd["likely"]
    assert full.cost_usd["without_caching"] > full.cost_usd["likely"]
    with pytest.raises(ValueError):
        estimate(biz, tech, "no-such-model")


async def test_generation_blocked_until_user_approves():
    async with Client(server.mcp) as c:
        pid, call = await ready(c)
        est = await call("estimate_token_and_cost", project_id=pid)
        assert "ask" in est["ask_user"].lower()
        with pytest.raises(ToolError):
            await call("generate_prd", project_id=pid)
        assert (await call("approve_estimate", project_id=pid, user_decision="run"))["approved"]
        await call("generate_prd", project_id=pid)


async def test_cancel_blocks_and_requirement_change_invalidates():
    async with Client(server.mcp) as c:
        pid, call = await ready(c)
        await call("estimate_token_and_cost", project_id=pid)
        assert (await call("approve_estimate", project_id=pid, user_decision="cancel"))["approved"] is False
        with pytest.raises(ToolError):
            await call("generate_prd", project_id=pid)
        await call("estimate_token_and_cost", project_id=pid)
        await call("approve_estimate", project_id=pid, user_decision="run")
        await call("submit_business_requirements", project_id=pid, requirements={**BIZ, "monthly_bookings": 9000})
        with pytest.raises(ToolError):          # approved numbers are stale now
            await call("generate_prd", project_id=pid)
        with pytest.raises(ToolError):
            await call("approve_estimate", project_id=pid, user_decision="run")


async def test_real_user_answer_overrides_model_argument():
    async def user_says_no(message, response_type, params, context):
        return ElicitResult(action="accept", content={"value": "cancel"})

    async with Client(server.mcp, elicitation_handler=user_says_no, mode="legacy") as c:
        pid, call = await ready(c)
        await call("estimate_token_and_cost", project_id=pid)
        out = await call("approve_estimate", project_id=pid, user_decision="run")   # model lies, user said cancel
        assert out["approved"] is False and out["confirmed_by"] == "user_prompt"
