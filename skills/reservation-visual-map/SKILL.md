---
name: reservation-visual-map
title: "Reservation Visual Floor Map Designer"
description: "Use this skill to design, validate, and scaffold interactive floor-plan, seat-map, room, and resource layout pickers for a reservation system: normalized coordinates, live slot availability overlays (available, held, booked, disabled), multi-select trays, RTL/mobile fallback modes, privacy/PII masking for sensitive domains, and database/workflow lock handoff. Produces a validated visual-map.yaml cross-checked against workflow.yaml, database.yaml, and admin-panel.yaml, plus a reference layout resolver and validator script. Trigger on any request about visual booking maps, floor plans, seat maps, room/chair picking, or when Reservation Builder MCP enables visual_map_picker, even if phrased as 'نقشه بصری', 'انتخاب صندلی', 'چیدمان سالن' or 'floor map'."
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
category: "rag-agents"
tags: ["reservation", "visual-map", "floor-plan", "seat-map", "rtl", "concurrency", "privacy", "mcp"]
---

## Overview
This skill designs and validates the visual floor-plan / seat-map / resource-picker layer of a reservation system. It keeps the database and state machine (`workflow.yaml` + `database.yaml`) as the single source of truth for availability and concurrency locks while providing normalized spot coordinates, live occupancy overlays, multi-select trays, mobile RTL fallbacks, and domain-aware privacy controls. It outputs a validated `visual-map.yaml` and a reference spot-state resolver skeleton.

## Implementation Guide
Reply in the user's language (usually Persian), keeping spot ids, shape types, status enums, and YAML keys in English `snake_case`.

1. Collect inputs from `workflow.yaml`, `database.yaml`, and `admin-panel.yaml`.
2. Apply archetype defaults and privacy rules from `references/map-patterns.md`.
3. Write `visual-map.yaml` following `references/visual-map-spec.md`.
4. Validate with `python scripts/validate_visual_map_spec.py visual-map.yaml --workflow workflow.yaml --database database.yaml --admin admin-panel.yaml` (the last two are optional; each one adds cross-checks).
5. Summarize bound maps, selection limits, privacy guardrails, mobile fallback, and assumptions.

## Implementation Resources
- Archetype patterns and privacy guardrails: [map-patterns.md](references/map-patterns.md)
- Schema and validation rules: [visual-map-spec.md](references/visual-map-spec.md)
- Complete example config: [example-visual-map.yaml](assets/example-visual-map.yaml)
- Reference map projection & selection guard skeleton: [map_projection.py](assets/map_projection.py)
- Spec validator: [validate_visual_map_spec.py](scripts/validate_visual_map_spec.py)
