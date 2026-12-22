"""Expose the repo's skills to MCP clients and run their spec validators."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

_PKG = Path(__file__).resolve().parent

# skill name -> file name of the spec its validator checks
SPEC_FILES = {
    "reservation-workflow-designer": "workflow.yaml",
    "reservation-payment-handler": "payment.yaml",
    "reservation-sms-gateway": "sms.yaml",
    "reservation-google-integration": "google.yaml",
    "reservation-database": "database.yaml",
    "reservation-api": "api-spec.yaml",
    "reservation-admin-panel": "admin-panel.yaml",
    "reservation-visual-map": "visual-map.yaml",
    "reservation-deployment": "deploy.yaml",
}


# validators that also accept cross-check files: skill -> {spec file name: command-line flag}
CROSS_CHECKS = {"reservation-visual-map": {"database.yaml": "--database", "admin-panel.yaml": "--admin"}}


class SkillError(Exception):
    pass


def skills_root() -> Path:
    """RB_SKILLS_DIR, else the copy inside the wheel, else the repo's skills/ folder."""
    env = os.environ.get("RB_SKILLS_DIR")
    for root in ([Path(env)] if env else [_PKG / "_skills", _PKG.parents[1] / "skills"]):
        if root.is_dir():
            return root.resolve()
    raise SkillError("Skills folder not found; set RB_SKILLS_DIR.")


def _meta(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    try:
        return yaml.safe_load(text.split("---", 2)[1]) or {}
    except (yaml.YAMLError, IndexError):
        return {}


def index() -> dict[str, dict]:
    found: dict[str, dict] = {}
    root = skills_root()
    for path in sorted([*root.rglob("SKILL.md"), *root.rglob("*_skill.md")]):
        meta = _meta(path)
        name = meta.get("name") or path.parent.name
        if name in found:
            raise SkillError(f"Duplicate skill name: {name}")
        found[name] = {"name": name, "description": str(meta.get("description", "")), "main": path}
    return found


def _get(name: str) -> dict:
    skills = index()
    if name not in skills:
        raise SkillError(f"Unknown skill '{name}'. Call list_skills.")
    return skills[name]


def read(name: str, file: str | None = None) -> dict:
    main = _get(name)["main"]
    base = main.parent
    path = (base / file).resolve() if file else main
    if not path.is_relative_to(base) or not path.is_file():
        raise SkillError(f"No such file in skill '{name}': {file}")
    files = sorted(p.relative_to(base).as_posix() for p in base.rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts)
    return {"name": name, "content": path.read_text(encoding="utf-8"), "files": files}


def validate(name: str, content: str, workflow: str | None = None,
             others: dict[str, str] | None = None) -> tuple[bool, str]:
    if name not in SPEC_FILES:
        raise SkillError(f"Skill '{name}' has no spec validator. Valid: {sorted(SPEC_FILES)}")
    scripts = sorted((_get(name)["main"].parent / "scripts").glob("validate_*.py"))
    if not scripts:
        raise SkillError(f"Validator script missing for '{name}'")
    with tempfile.TemporaryDirectory() as tmp:
        spec = Path(tmp) / SPEC_FILES[name]
        spec.write_text(content, encoding="utf-8")
        cmd = [sys.executable, "-B", str(scripts[0]), str(spec)]
        if workflow and name != "reservation-workflow-designer":
            wf = Path(tmp) / "workflow.yaml"
            wf.write_text(workflow, encoding="utf-8")
            cmd += ["--workflow", str(wf)]
        for fname, flag in CROSS_CHECKS.get(name, {}).items():
            if others and others.get(fname):
                path = Path(tmp) / fname
                path.write_text(others[fname], encoding="utf-8")
                cmd += [flag, str(path)]
        try:
            run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=30,
                                 stdin=subprocess.DEVNULL, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        except subprocess.TimeoutExpired:
            return False, "Validator timed out"
    return run.returncode == 0, (run.stdout + run.stderr).strip()[-4000:]
