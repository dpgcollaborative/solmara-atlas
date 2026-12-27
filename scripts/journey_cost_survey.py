"""Select a fixed health centre per G2 settlement for seasonal R1 comparisons."""

import json
from pathlib import Path

from service_journey_regional import paths


def _nearest(place, trips, clinics):
    reachable = [
        (trips[anchor]["seconds"], site)
        for site, anchor in clinics.items()
        if anchor in trips
    ]
    if not reachable:
        raise ValueError(f"No reachable dry health centre from {place}")
    seconds, site = min(reachable)
    return dict(place=place, site=site, seconds=seconds)


def pairs(root: Path) -> list[dict]:
    """Select once using dry mixed travel between anchors, before R1 schedules.

    A zero means the service is in the origin settlement. The final walk to
    the door and any timetable waits are evaluated separately for each season.
    """
    raw = (root / "data/regional-access/journeys.js").read_text(encoding="utf-8")
    study = json.loads(raw.strip().removeprefix("const study=").removesuffix(";"))
    network = study["network"]
    places = network["places"]
    if len(places) != 415 or places.keys() != {p["key"] for p in study["places"]}:
        raise ValueError("Expected 415 matching G2 settlement anchors")
    centres = [
        s
        for s in study["sites"]
        if s["source"] == "authored" and s["kind"] == "health-centre"
    ]
    clinics = {s["site_id"]: s["place_id"] for s in centres}
    if (
        len(centres) != 7
        or len(clinics) != 7
        or not set(clinics.values()) <= places.keys()
    ):
        raise ValueError("Expected seven authored health centres at known anchors")
    return [
        _nearest(place, paths(network, place, "mixed", "dry"), clinics)
        for place in sorted(places)
    ]
