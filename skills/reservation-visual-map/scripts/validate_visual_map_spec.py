#!/usr/bin/env python3
"""Validate visual-map.yaml, optionally cross-checking workflow.yaml, database.yaml, and admin-panel.yaml."""
import sys
import yaml

VALID_FALLBACKS = {"list_sheet", "dropdown", "collapse_to_wizard"}
VALID_MODES = {"single", "multi_select"}
VALID_BINDS = {"resource_id", "session_slot_id"}
VALID_SHAPES = {"rect", "circle", "polygon"}
SENSITIVE_DOMAINS = {"healthcare", "telehealth", "law", "financial_services"}

def validate(spec: dict, workflow: dict | None = None, database: dict | None = None, admin: dict | None = None):
    errors, warnings = [], []
    cfg = spec.get("visual_map")
    if not isinstance(cfg, dict):
        return ["Root visual_map mapping is required"], []
    ui = cfg.get("ui", {})
    if not isinstance(ui, dict) or ui.get("mobile_fallback") not in VALID_FALLBACKS:
        errors.append("visual_map.ui.mobile_fallback invalid")
    sel = cfg.get("selection", {})
    mode = sel.get("mode") if isinstance(sel, dict) else None
    max_sel = int(sel.get("max_selections", 1)) if isinstance(sel, dict) else 1
    bind_to = sel.get("bind_to") if isinstance(sel, dict) else None
    if mode not in VALID_MODES:
        errors.append("visual_map.selection.mode invalid")
    if max_sel < 1 or (mode == "single" and max_sel != 1):
        errors.append("visual_map.selection.max_selections invalid")
    if bind_to not in VALID_BINDS:
        errors.append("visual_map.selection.bind_to invalid")
    priv = cfg.get("privacy", {})
    show_names = bool(priv.get("show_guest_names")) if isinstance(priv, dict) else False
    show_avatars = bool(priv.get("show_guest_avatars")) if isinstance(priv, dict) else False
    maps = cfg.get("maps") or []
    if not isinstance(maps, list) or not maps:
        errors.append("visual_map.maps must define at least one map")
    seen_ids = set()
    for m in maps:
        for sp in (m.get('spots') or []):
            sid = sp.get("id")
            if not sid or sid in seen_ids:
                errors.append(f"Duplicate or missing spot id: {sid!r}")
            seen_ids.add(sid)
            if sp.get("shape") not in VALID_SHAPES:
                errors.append(f"Spot {sid} has invalid shape")
            coords = sp.get("coords", {})
            x, y, w, h = float(coords.get("x", -1)), float(coords.get("y", -1)), float(coords.get("width", -1)), float(coords.get("height", -1))
            if min(x, y, w, h) < 0.0 or x + w > 1.0 + 1e-9 or y + h > 1.0 + 1e-9:
                errors.append(f"Spot {sid} coords out of [0.0, 1.0]")
    if isinstance(workflow, dict):
        domain = workflow.get("workflow", {}).get("domain")
        if domain in SENSITIVE_DOMAINS and (show_names or show_avatars):
            errors.append(f"Sensitive domain {domain} cannot expose guest names/avatars")
    if isinstance(database, dict):
        strat = (database.get("database", {}).get("concurrency", {}) or {}).get("strategy")
        if mode == "multi_select" and bind_to == "session_slot_id" and strat == "gist_exclusion":
            warnings.append("Multi-seat slot maps usually pair with row_lock_counter or hybrid")
    if isinstance(admin, dict) and (show_names or show_avatars):
        warnings.append("Verify admin-panel.yaml privacy rules allow public occupancy display")
    return errors, warnings

def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python validate_visual_map_spec.py visual-map.yaml", file=sys.stderr)
        return 1
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    errors, warnings = validate(spec)
    for w in warnings: print(f"WARNING: {w}")
    for e in errors: print(f"ERROR: {e}")
    if not errors:
        print("OK: visual-map.yaml is valid.")
        return 0
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
