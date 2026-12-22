# visual-map.yaml schema

```yaml
visual_map:
  project_id: "a1b2c3d4e5f6"
  enabled: true
  archetype: E
  ui:
    dir: rtl
    calendar: jalali
    mobile_fallback: list_sheet
    sticky_tray: true
  selection:
    mode: single
    max_selections: 1
    bind_to: resource_id
  privacy:
    show_guest_names: false
    show_guest_avatars: false
  maps:
    - id: "main-floor"
      title: "سالن اصلی"
      aspect_ratio: "16:10"
      spots:
        - id: "chair-1"
          label: "صندلی ۱"
          shape: rect
          coords: {x: 0.12, y: 0.2, width: 0.18, height: 0.22}
          target_ref: "res-chair-1"
  assumptions:
    - "Database locks remain authoritative over visual spot selection"
```

Rules enforced by the validator:
- `archetype` is one of A-E; `max_selections` is an integer >= 1, exactly 1 for `single`, and not more than the number of spots.
- Spot ids and `target_ref` values are unique across all maps (one resource, one spot); spots in a map may not overlap by more than half of the smaller one.
- `rect` and `circle` use `coords` (x, y, width, height > 0, inside 0-1). `polygon` uses `points: [[x, y], ...]` (3+ pairs inside 0-1) instead of `coords`.
- With `--workflow`: sensitive domains cannot show guest names or avatars. With `--database`: a `resources` table must exist.
