#!/usr/bin/env python3
"""Validate visual-map.yaml, optionally cross-checking workflow.yaml, database.yaml and admin-panel.yaml.

Usage: validate_visual_map_spec.py visual-map.yaml [--workflow workflow.yaml] [--database database.yaml] [--admin admin-panel.yaml]
Exit code 0 = valid, 1 = errors, 2 = unreadable input. Never prints a traceback for bad spec content.
"""
import argparse
import math
import sys

import yaml

VALID_FALLBACKS = {"list_sheet", "dropdown", "collapse_to_wizard"}
VALID_MODES = {"single", "multi_select"}
VALID_BINDS = {"resource_id", "session_slot_id"}
VALID_SHAPES = {"rect", "circle", "polygon"}
VALID_ARCHETYPES = {"A", "B", "C", "D", "E"}
SENSITIVE_DOMAINS = {"healthcare", "telehealth", "law", "financial_services"}
HARD_OVERLAP = 0.5   # share of the smaller spot covered by another spot


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def as_dict(v):
    return v if isinstance(v, dict) else {}


def bbox(sp, errors, sid):
    """Return (x0, y0, x1, y1) inside [0,1], or None after recording an error."""
    if sp.get("shape") == "polygon":
        pts = sp.get("points")
        ok = isinstance(pts, list) and len(pts) >= 3 and all(
            isinstance(p, (list, tuple)) and len(p) == 2 and all(num(c) and 0 <= c <= 1 for c in p) for p in pts)
        if not ok:
            errors.append(f"Spot {sid}: polygon needs 'points' with 3+ [x, y] pairs in [0.0, 1.0]")
            return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)
    c = sp.get("coords")
    if not isinstance(c, dict) or not all(num(c.get(k)) for k in ("x", "y", "width", "height")):
        errors.append(f"Spot {sid}: coords must be a mapping of numbers x, y, width, height")
        return None
    x, y, w, h = c["x"], c["y"], c["width"], c["height"]
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > 1 + 1e-9 or y + h > 1 + 1e-9:
        errors.append(f"Spot {sid}: coords out of [0.0, 1.0] or non-positive size")
        return None
    return x, y, x + w, y + h


def overlap_share(a, b):
    iw, ih = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return iw * ih / smaller if smaller > 0 else 1.0


def validate(spec, workflow=None, database=None, admin=None):
    errors, warnings = [], []
    cfg = spec.get("visual_map") if isinstance(spec, dict) else None
    if not isinstance(cfg, dict):
        return ["Root visual_map mapping is required"], []
    enabled = cfg.get("enabled", True)
    if not isinstance(enabled, bool):
        errors.append("visual_map.enabled must be true or false")
        enabled = True
    if cfg.get("archetype") not in VALID_ARCHETYPES:
        errors.append(f"visual_map.archetype must be one of {sorted(VALID_ARCHETYPES)}")
    ui = as_dict(cfg.get("ui"))
    if ui.get("mobile_fallback") not in VALID_FALLBACKS:
        errors.append("visual_map.ui.mobile_fallback invalid")
    sel = as_dict(cfg.get("selection"))
    mode, bind_to, max_sel = sel.get("mode"), sel.get("bind_to"), sel.get("max_selections", 1)
    if mode not in VALID_MODES:
        errors.append("visual_map.selection.mode invalid")
    if bind_to not in VALID_BINDS:
        errors.append("visual_map.selection.bind_to invalid")
    if not isinstance(max_sel, int) or isinstance(max_sel, bool) or max_sel < 1 or (mode == "single" and max_sel != 1):
        errors.append("visual_map.selection.max_selections must be an integer >= 1 (exactly 1 for single mode)")
        max_sel = None
    priv = as_dict(cfg.get("privacy"))
    for key in ("show_guest_names", "show_guest_avatars"):
        if key in priv and not isinstance(priv[key], bool):
            errors.append(f"visual_map.privacy.{key} must be true or false")
    show_names, show_avatars = priv.get("show_guest_names") is True, priv.get("show_guest_avatars") is True

    maps = cfg.get("maps")
    if maps is None:
        maps = []
    if not isinstance(maps, list):
        errors.append("visual_map.maps must be a list")
        maps = []
    if enabled and not maps:
        errors.append("visual_map.maps must define at least one map")
    seen_maps, seen_spots, seen_refs, total_spots = set(), set(), {}, 0
    for m in maps:
        if not isinstance(m, dict):
            errors.append("Every map must be a mapping")
            continue
        mid = m.get("id")
        if not mid or mid in seen_maps:
            errors.append(f"Duplicate or missing map id: {mid!r}")
        seen_maps.add(mid)
        spots = m.get("spots") or []
        if not isinstance(spots, list):
            errors.append(f"Map {mid}: spots must be a list")
            continue
        boxes = []
        for sp in spots:
            if not isinstance(sp, dict):
                errors.append(f"Map {mid}: every spot must be a mapping")
                continue
            total_spots += 1
            sid = sp.get("id")
            if not sid or sid in seen_spots:
                errors.append(f"Duplicate or missing spot id: {sid!r}")
            seen_spots.add(sid)
            if sp.get("shape") not in VALID_SHAPES:
                errors.append(f"Spot {sid} has invalid shape")
            ref = sp.get("target_ref")
            if not isinstance(ref, str) or not ref.strip():
                errors.append(f"Spot {sid}: target_ref is required")
            elif ref in seen_refs:
                errors.append(f"target_ref {ref!r} is used by both {seen_refs[ref]!r} and {sid!r}")
            else:
                seen_refs[ref] = sid
            box = bbox(sp, errors, sid) if sp.get("shape") in VALID_SHAPES else None
            if box:
                boxes.append((sid, box))
        for i, (a_id, a) in enumerate(boxes):
            for b_id, b in boxes[i + 1:]:
                share = overlap_share(a, b)
                if share > HARD_OVERLAP:
                    errors.append(f"Spots {a_id} and {b_id} overlap by {share:.0%} of the smaller one")
                elif share > 0:
                    warnings.append(f"Spots {a_id} and {b_id} overlap slightly")
    if enabled and max_sel is not None and total_spots and max_sel > total_spots:
        errors.append(f"visual_map.selection.max_selections ({max_sel}) exceeds the number of spots ({total_spots})")

    if workflow is not None:
        wf = as_dict(workflow.get("workflow") if isinstance(workflow, dict) else None)
        domain = wf.get("domain")
        if domain in SENSITIVE_DOMAINS and (show_names or show_avatars):
            errors.append(f"Sensitive domain {domain} cannot expose guest names/avatars")
        if wf.get("archetype") in VALID_ARCHETYPES and wf.get("archetype") != cfg.get("archetype"):
            warnings.append(f"visual_map.archetype {cfg.get('archetype')} differs from workflow archetype {wf.get('archetype')}")
    if database is not None:
        db = as_dict(database.get("database") if isinstance(database, dict) else None)
        tables = as_dict(db.get("tables"))
        names = {t for group in tables.values() if isinstance(group, list) for t in group}
        if enabled and "resources" not in names:
            errors.append("database.tables has no 'resources' table for spots to bind to")
        strat = as_dict(db.get("concurrency")).get("strategy")
        if mode == "multi_select" and bind_to == "session_slot_id" and strat == "gist_exclusion":
            warnings.append("Multi-seat slot maps usually pair with row_lock_counter or hybrid")
    if admin is not None and (show_names or show_avatars):
        warnings.append("Verify admin-panel.yaml privacy rules allow public occupancy display")
    return errors, warnings


def load(path, label):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except (OSError, yaml.YAMLError, UnicodeDecodeError) as e:
        print(f"ERROR: cannot read {label} ({path}): {e}", file=sys.stderr)
        raise SystemExit(2)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("spec")
    ap.add_argument("--workflow")
    ap.add_argument("--database")
    ap.add_argument("--admin")
    args = ap.parse_args()
    spec = load(args.spec, "visual-map.yaml")
    others = {k: load(p, k) if p else None for k, p in
              (("workflow", args.workflow), ("database", args.database), ("admin", args.admin))}
    errors, warnings = validate(spec, others["workflow"], others["database"], others["admin"])
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    if not errors:
        print("OK: visual-map.yaml is valid.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
