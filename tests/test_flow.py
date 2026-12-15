import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from rbmcp import server
from rbmcp.state import WorkspaceStore


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", WorkspaceStore(tmp_path))


BIZ = {"business_name": "کلینیک نمونه", "monthly_bookings": 800, "features": ["buffer", "manual_approval"], "manual_approval": True}
TECH = {"knowledge_level": "non_technical", "sms_provider": "kavenegar", "payment_provider": "zarinpal"}


async def test_full_flow_and_deploy_gate():
    async with Client(server.mcp) as c:
        pid = (await c.call_tool("start_business_discovery", {"domain_id": "healthcare"})).data["project_id"]
        await c.call_tool("submit_business_requirements", {"project_id": pid, "requirements": BIZ})
        await c.call_tool("start_technical_discovery", {"project_id": pid, "knowledge_level": "non_technical"})
        await c.call_tool("submit_technical_requirements", {"project_id": pid, "requirements": TECH})
        est = (await c.call_tool("estimate_token_and_cost", {"project_id": pid})).data
        assert est["monthly_sms"] == 800 * 3 and est["server_spec"]["tier"] == "medium"
        assert est["total_tokens"] > 0 and est["cost_usd"]["low"] < est["cost_usd"]["likely"] < est["cost_usd"]["high"]
        await c.call_tool("approve_estimate", {"project_id": pid, "user_decision": "run"})
        for t in ("generate_prd", "generate_architecture", "generate_reservation_config"):
            await c.call_tool(t, {"project_id": pid})
        with pytest.raises(ToolError):
            await c.call_tool("deploy_reservation_system", {"project_id": pid})
        ok = (await c.call_tool("deploy_reservation_system", {"project_id": pid, "human_approved": True})).data
        assert ok["status"].startswith("approved")


async def test_phase_gating_and_validation():
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError):
            await c.call_tool("start_business_discovery", {"domain_id": "nope"})
        pid = (await c.call_tool("start_business_discovery", {"domain_id": "law"})).data["project_id"]
        with pytest.raises(ToolError):
            await c.call_tool("generate_prd", {"project_id": pid})
        with pytest.raises(ToolError):
            await c.call_tool("get_deployment_status", {"project_id": "../etc"})
