"""File-backed workspace: workspace/{project_id}/state.json + artifacts/.

No database. Writes are atomic (tmp file + rename) so a crash can't corrupt state.
"""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

from .models import ProjectState, utcnow

_ID_RE = re.compile(r"^[a-f0-9]{12}$")


class ProjectNotFound(Exception):
    pass


class WorkspaceStore:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root or os.environ.get("RB_WORKSPACE", "./workspace")).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _dir(self, project_id: str) -> Path:
        # strict id check blocks path traversal ("../x")
        if not _ID_RE.match(project_id):
            raise ProjectNotFound(f"Invalid project_id: {project_id!r}")
        return self.root / project_id

    def create(self, domain_id: str) -> ProjectState:
        pid = uuid.uuid4().hex[:12]
        (self._dir(pid) / "artifacts").mkdir(parents=True)
        state = ProjectState(project_id=pid, domain_id=domain_id)
        self.save(state)
        return state

    def load(self, project_id: str) -> ProjectState:
        f = self._dir(project_id) / "state.json"
        if not f.exists():
            raise ProjectNotFound(f"Project not found: {project_id}")
        return ProjectState.model_validate_json(f.read_text(encoding="utf-8"))

    def save(self, state: ProjectState) -> None:
        state.updated_at = utcnow()
        d = self._dir(state.project_id)
        tmp = d / "state.json.tmp"
        tmp.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(d / "state.json")

    def write_artifact(self, state: ProjectState, name: str, content: str) -> str:
        rel = f"artifacts/{name}"
        path = self._dir(state.project_id) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        state.artifacts[name] = rel
        return rel
