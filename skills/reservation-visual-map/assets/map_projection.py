"""Reference skeleton for projecting booking/hold states onto visual map spots."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SpotOverlay:
    spot_id: str
    label: str
    target_ref: str
    state: str
    owned_by_session: bool = False


def project_spots(
    spots: list[dict[str, Any]],
    *,
    active_holds: dict[str, str],
    confirmed_refs: set[str],
    disabled_refs: set[str],
    session_id: str,
) -> list[SpotOverlay]:
    overlays: list[SpotOverlay] = []
    for spot in spots:
        ref = str(spot["target_ref"])
        if ref in disabled_refs:
            state, owned = "disabled", False
        elif ref in confirmed_refs:
            state, owned = "booked", False
        elif ref in active_holds:
            state = "held"
            owned = active_holds[ref] == session_id
        else:
            state, owned = "available", False
        overlays.append(
            SpotOverlay(
                spot_id=str(spot["id"]),
                label=str(spot.get("label", spot["id"])),
                target_ref=ref,
                state=state,
                owned_by_session=owned,
            )
        )
    return overlays
