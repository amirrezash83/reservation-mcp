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
