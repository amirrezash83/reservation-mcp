import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from rbmcp import server, skills
from rbmcp.state import WorkspaceStore

WF = "reservation-workflow-designer"


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", WorkspaceStore(tmp_path))


def example(name):
    base = skills.index()[name]["main"].parent
    return next((base / "assets").glob("example-*.yaml")).read_text(encoding="utf-8")


async def test_list_read_and_traversal():
    async with Client(server.mcp) as c:
        names = set(skills.index())
        assert set(skills.SPEC_FILES) | {"booking-wizard-ui"} <= names
        assert (await c.call_tool("read_skill", {"name": WF})).data["files"]
        for bad in ("../reservation-api/SKILL.md", "/etc/passwd"):
            with pytest.raises(ToolError):
                await c.call_tool("read_skill", {"name": WF, "file": bad})


async def test_every_example_spec_validates():
    workflow = example(WF)
    for name in skills.SPEC_FILES:
        ok, output = skills.validate(name, example(name), workflow)
        assert ok, f"{name}: {output}"


async def test_invalid_spec_blocks_until_fixed():
    async with Client(server.mcp) as c:
        async def call(tool, **kw):
            return (await c.call_tool(tool, kw)).data

        pid = (await call("start_business_discovery", domain_id="healthcare"))["project_id"]
        await call("submit_business_requirements", project_id=pid,
                   requirements={"business_name": "A", "monthly_bookings": 1})
        await call("start_technical_discovery", project_id=pid, knowledge_level="developer")
        await call("submit_technical_requirements", project_id=pid, requirements={"knowledge_level": "developer"})
        await call("estimate_token_and_cost", project_id=pid)
        await call("approve_estimate", project_id=pid, user_decision="run")
        for tool in ("generate_prd", "generate_architecture"):
            await call(tool, project_id=pid)
        bad = await call("validate_spec", project_id=pid, skill_name=WF, content="{}")
        assert bad["valid"] is False
        with pytest.raises(ToolError):
            await call("generate_reservation_config", project_id=pid)
        good = await call("validate_spec", project_id=pid, skill_name=WF, content=example(WF))
        assert good["valid"], good["output"]
        await call("generate_reservation_config", project_id=pid)
