import copy
import subprocess
import sys

import pytest
import yaml
from fastmcp import Client

from rbmcp import server, skills
from rbmcp.state import WorkspaceStore

VM = "reservation-visual-map"
BASE = skills.skills_root() / VM


def base_spec():
    return yaml.safe_load((BASE / "assets/example-visual-map.yaml").read_text(encoding="utf-8"))


def workflow_text():
    return (skills.skills_root() / "reservation-workflow-designer/assets/example-clinic.yaml").read_text(encoding="utf-8")


def run(tmp_path, spec, **others):
    paths = {"spec": tmp_path / "visual-map.yaml"}
    paths["spec"].write_text(yaml.safe_dump(spec, allow_unicode=True), encoding="utf-8")
    cmd = [sys.executable, "-B", str(BASE / "scripts/validate_visual_map_spec.py"), str(paths["spec"])]
    for flag, text in others.items():
        p = tmp_path / f"{flag}.yaml"
        p.write_text(text, encoding="utf-8")
        cmd += [f"--{flag}", str(p)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout + r.stderr


def mutated(fn):
    s = copy.deepcopy(base_spec())
    fn(s["visual_map"])
    return s


def test_example_is_valid(tmp_path):
    assert run(tmp_path, base_spec(), workflow=workflow_text())[0] == 0


def test_sensitive_domain_is_enforced_through_workflow_flag(tmp_path):
    spec = mutated(lambda v: v.update(privacy={"show_guest_names": True, "show_guest_avatars": False}))
    assert run(tmp_path, spec)[0] == 0                                    # no workflow -> no cross-check
    code, out = run(tmp_path, spec, workflow=workflow_text())             # healthcare -> rejected
    assert code == 1 and "Sensitive domain" in out


def test_database_without_resources_table_is_rejected(tmp_path):
    db = yaml.safe_dump({"database": {"tables": {"core": ["bookings"]}}})
    code, out = run(tmp_path, base_spec(), database=db)
    assert code == 1 and "resources" in out


@pytest.mark.parametrize("change, expected", [
    (lambda v: v["maps"][0]["spots"][1].update(target_ref=v["maps"][0]["spots"][0]["target_ref"]), "target_ref"),
    (lambda v: v["maps"][0]["spots"][1].update(coords=dict(v["maps"][0]["spots"][0]["coords"])), "overlap"),
    (lambda v: v["selection"].update(max_selections=50), "exceeds"),
    (lambda v: v.update(archetype="Z"), "archetype"),
    (lambda v: v["maps"][0]["spots"][0].update(shape="polygon"), "polygon"),
    (lambda v: v["selection"].update(max_selections="abc"), "max_selections"),
    (lambda v: v["maps"][0]["spots"][0].update(coords="oops"), "coords"),
    (lambda v: v["maps"][0]["spots"][0].update(coords={"x": 0.9, "y": 0.1, "width": 0.5, "height": 0.1}), "out of"),
    (lambda v: v.update(maps="nope"), "maps"),
    (lambda v: v["maps"][0]["spots"].append("junk"), "mapping"),
])
def test_bad_specs_fail_cleanly_without_traceback(tmp_path, change, expected):
    code, out = run(tmp_path, mutated(change))
    assert code == 1 and expected in out and "Traceback" not in out


def test_valid_polygon_and_disabled_map(tmp_path):
    poly = mutated(lambda v: v["maps"][0]["spots"][0].update(
        shape="polygon", points=[[0.1, 0.1], [0.3, 0.1], [0.2, 0.3]]))
    assert run(tmp_path, poly)[0] == 0
    assert run(tmp_path, mutated(lambda v: v.update(enabled=False, maps=[])))[0] == 0


async def test_server_passes_workflow_and_database_to_validator(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", WorkspaceStore(tmp_path))
    names_shown = yaml.safe_dump(mutated(lambda v: v.update(privacy={"show_guest_names": True})), allow_unicode=True)
    async with Client(server.mcp) as c:
        async def call(tool, **kw):
            return (await c.call_tool(tool, kw)).data
        pid = (await call("start_business_discovery", domain_id="healthcare"))["project_id"]
        await call("validate_spec", project_id=pid, skill_name="reservation-workflow-designer", content=workflow_text())
        bad = await call("validate_spec", project_id=pid, skill_name=VM, content=names_shown)
        assert bad["valid"] is False and "Sensitive domain" in bad["output"]
        good = await call("validate_spec", project_id=pid, skill_name=VM, content=yaml.safe_dump(base_spec(), allow_unicode=True))
        assert good["valid"], good["output"]
        db = (skills.skills_root() / "reservation-database/assets/example-database.yaml").read_text(encoding="utf-8")
        await call("validate_spec", project_id=pid, skill_name="reservation-database", content=db)
        assert (await call("validate_spec", project_id=pid, skill_name="reservation-database", content=db + "# x\n"))["revalidate"] == [VM]
