#!/usr/bin/env python3
"""Validate admin-panel.yaml, optionally cross-checking workflow.yaml.

Usage: python validate_admin_spec.py admin-panel.yaml [--workflow workflow.yaml]
Exit code 0 = valid, 1 = errors.
"""
import sys
import yaml

VALID_ROLES = {"owner", "admin", "receptionist", "staff"}
VALID_SCOPES = {"all", "own", "assigned_branch"}
VALID_PII = {"full", "masked", "masked_with_audited_reveal"}
VALID_ARCHETYPES = {"A", "B", "C", "D", "E"}
VALID_VIEWS = {
    "calendar",
    "table",
    "arrival_queue",
    "session_roster",
    "pipeline_board",
    "resource_timeline",
    "dispatch_list",
}
VALID_PERMISSIONS = {
    "availability.manage_all",
    "availability.manage_own",
    "booking.override_capacity",
    "payment.mark_paid_offline",
    "payment.refund",
    "pii.view_unmasked",
    "audit_log.read",
    "settings.manage",
}
KNOWN_ACTIONS = {
    "approve",
    "reject",
    "cancel",
    "reschedule",
    "complete",
    "mark_no_show",
    "promote_waitlist",
    "manual_book",
}


def validate(spec: dict, workflow: dict | None = None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    cfg = spec.get("admin_panel")
    if not isinstance(cfg, dict):
        return ["Root 'admin_panel' mapping is required"], []

    archetype = cfg.get("archetype")
    if archetype not in VALID_ARCHETYPES:
        errors.append(f"admin_panel.archetype must be one of {sorted(VALID_ARCHETYPES)}")

    ui = cfg.get("ui")
    if not isinstance(ui, dict):
        errors.append("admin_panel.ui block is required")
    else:
        if ui.get("dir") not in ("rtl", "ltr"):
            errors.append("admin_panel.ui.dir must be 'rtl' or 'ltr'")
        if ui.get("calendar") not in ("jalali", "gregorian"):
            errors.append("admin_panel.ui.calendar must be 'jalali' or 'gregorian'")
        if ui.get("primary_view") not in VALID_VIEWS:
            errors.append(f"admin_panel.ui.primary_view must be one of {sorted(VALID_VIEWS)}")
        for sv in ui.get("secondary_views", []):
            if sv not in VALID_VIEWS:
                errors.append(f"Unknown secondary view '{sv}'")

    roles = cfg.get("roles")
    actions = cfg.get("actions")
    if not isinstance(roles, dict) or not roles:
        errors.append("admin_panel.roles must define at least one role")
        roles = {}
    if not isinstance(actions, dict) or not actions:
        errors.append("admin_panel.actions must define at least one action")
        actions = {}

    if "owner" not in roles and "admin" not in roles:
        warnings.append("Neither 'owner' nor 'admin' role is defined; ensure administrative recovery exists")

    for act_id, act_cfg in actions.items():
        if act_id not in KNOWN_ACTIONS:
            warnings.append(f"Custom action '{act_id}' is outside standard action catalog")
        if not isinstance(act_cfg, dict):
            errors.append(f"actions.{act_id} must be a mapping")
            continue
        if not isinstance(act_cfg.get("from_states"), list):
            errors.append(f"actions.{act_id}.from_states must be a list")
        if not act_cfg.get("target_event"):
            errors.append(f"actions.{act_id}.target_event is required")

    for role_id, r_cfg in roles.items():
        if role_id not in VALID_ROLES:
            warnings.append(f"Custom role '{role_id}' is outside standard roles {sorted(VALID_ROLES)}")
        if not isinstance(r_cfg, dict):
            errors.append(f"roles.{role_id} must be a mapping")
            continue
        if r_cfg.get("scope") not in VALID_SCOPES:
            errors.append(f"roles.{role_id}.scope must be one of {sorted(VALID_SCOPES)}")
        if r_cfg.get("pii_access") not in VALID_PII:
            errors.append(f"roles.{role_id}.pii_access must be one of {sorted(VALID_PII)}")
        for a in r_cfg.get("actions", []):
            if a not in actions:
                errors.append(f"roles.{role_id} references undefined action '{a}'")
        for p in r_cfg.get("permissions", []):
            if p not in VALID_PERMISSIONS:
                errors.append(f"roles.{role_id} references unknown permission '{p}'")
        if role_id == "receptionist" and r_cfg.get("pii_access") == "full" and archetype == "B":
            warnings.append("Clinical archetype B gives 'receptionist' full unmasked PII access; consider 'masked_with_audited_reveal'")
        if role_id == "staff" and "payment.refund" in r_cfg.get("permissions", []):
            warnings.append("'staff' role has 'payment.refund'; typically restricted to 'owner' or 'admin'")

    audit = cfg.get("audit_log", {})
    if not audit.get("enabled"):
        warnings.append("audit_log.enabled is false; state changes and overrides will not be recorded")

    # Cross-check against workflow.yaml
    if isinstance(workflow, dict):
        wf = workflow.get("workflow", {})
        pol = workflow.get("policies", {})
        wf_states = {s["id"] for s in workflow.get("states", []) if isinstance(s, dict) and "id" in s}
        wf_events = {t["event"] for t in workflow.get("transitions", []) if isinstance(t, dict) and "event" in t}

        if wf.get("archetype") and archetype and wf["archetype"] != archetype:
            errors.append(f"Archetype mismatch: admin-panel has '{archetype}', workflow.yaml has '{wf['archetype']}'")
        if wf.get("calendar") and ui and wf["calendar"] != ui.get("calendar"):
            errors.append(f"Calendar mismatch: admin-panel uses '{ui.get('calendar')}', workflow.yaml uses '{wf['calendar']}'")

        approval_mode = pol.get("approval", "auto")
        if approval_mode == "manual" and ("approve" not in actions or "reject" not in actions):
            errors.append("workflow policies.approval is 'manual', so admin-panel.actions must include 'approve' and 'reject'")
        if approval_mode == "auto" and ("approve" in actions or "reject" in actions):
            warnings.append("workflow policies.approval is 'auto', but 'approve'/'reject' actions are defined in admin-panel")

        if pol.get("track_no_show") is False and "mark_no_show" in actions:
            errors.append("workflow policies.track_no_show is false, so 'mark_no_show' cannot be enabled in admin-panel")

        cap = pol.get("capacity", {})
        if isinstance(cap, dict) and cap.get("waitlist") and "promote_waitlist" not in actions:
            warnings.append("workflow enables waitlist, but 'promote_waitlist' action is not exposed in admin-panel")

        for act_id, act_cfg in actions.items():
            if not isinstance(act_cfg, dict):
                continue
            for st in act_cfg.get("from_states", []):
                if st not in wf_states:
                    errors.append(f"actions.{act_id}.from_states references '{st}' which is missing in workflow.yaml states")
            ev = act_cfg.get("target_event")
            if ev and ev != "booking.created" and ev not in wf_events:
                errors.append(f"actions.{act_id}.target_event '{ev}' does not exist in workflow.yaml transitions")

    return errors, warnings


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python validate_admin_spec.py admin-panel.yaml [--workflow workflow.yaml]", file=sys.stderr)
        return 1
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    workflow = None
    if "--workflow" in sys.argv:
        idx = sys.argv.index("--workflow")
        if idx + 1 < len(sys.argv):
            with open(sys.argv[idx + 1], "r", encoding="utf-8") as f:
                workflow = yaml.safe_load(f)
    errors, warnings = validate(spec, workflow)
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    if not errors:
        print("OK: admin-panel.yaml is valid.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
