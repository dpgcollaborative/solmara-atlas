"""Directional pedestrian costs for hypothetical Solmara trips.

Each call describes one direction of travel. Supply the actual 3D length and
grade (rise / horizontal run * 100, positive uphill). Split at slope changes,
stair flights and changes in survey evidence. Count exterior risers once.
The G2 terrain maximum cannot stand in for a signed path grade. A zero from
an unsurveyed G2 lane must become steps=-1 unless a scenario explicitly
assumes a continuous surface on that link.

Status describes the scenario only. There are no observations of individuals,
available helpers, seating, ramp landings, turning room or local safety.
"""

from copy import deepcopy
from math import isfinite
from typing import NamedTuple

import numpy as np


ACCESSIBLE, ASSISTANCE, UNKNOWN, BLOCKED = range(4)
STATUSES = ("accessible", "assistance", "unknown", "blocked")
SURFACES = ("unknown", "firm", "gravel", "earth", "loose")
REASONS = (
    "Clear",
    "Flood",
    "Landslide",
    "Flood and landslide",
    "Hazard unknown",
    "Steps",
    "Steps unknown",
    "No handrail",
    "Rail unknown",
    "Narrow",
    "Width unknown",
    "Steep",
    "Grade unknown",
    "Crossfall",
    "Crossfall unknown",
    "Surface",
    "Surface unknown",
)


def _profile(
    label,
    speed,
    width,
    grade,
    crossfall,
    stairs,
    uphill,
    downhill,
    up_s,
    down_s,
    surfaces,
    rest=0,
):
    return dict(
        label=label,
        speed_mps=speed,
        width_m=width,
        grade_pct=grade,
        crossfall_pct=crossfall,
        stairs=stairs,
        uphill_factor=uphill,
        downhill_factor=downhill,
        up_step_s=up_s,
        down_step_s=down_s,
        surface_status=surfaces,
        rest_s_per_50m=rest,
    )


# Width minima and absolute slope maxima are [independent, assisted].
# Speed, effort coefficients, delays and closures are scenario assumptions.
PROFILES = {
    "walk": _profile(
        "Walking",
        1.25,
        [0.55, 0.4],
        [22, 40],
        None,
        "open",
        4,
        1.5,
        0.55,
        0.4,
        [0, 0, 0, 0, 0],
    ),
    "rest": _profile(
        "Walking with breaks",
        0.85,
        [0.8, 0.6],
        [7, 18],
        [4, 8],
        "rail",
        6,
        4,
        1.4,
        1.2,
        [2, 0, 0, 0, 1],
        rest=20,
    ),
    "chair": _profile(
        "Manual wheelchair",
        1,
        [0.9144, 0.8],
        [5, 100 / 12],
        [100 / 48, 5],
        "blocked",
        12,
        6,
        0,
        0,
        [2, 0, 1, 1, 3],
    ),
    "crutches": _profile(
        "Crutches",
        0.75,
        [0.95, 0.75],
        [6, 14],
        [3, 7],
        "rail",
        8,
        6,
        1.7,
        1.9,
        [2, 0, 1, 1, 3],
    ),
    "pushchair": _profile(
        "Pushchair",
        1.05,
        [0.85, 0.7],
        [8, 15],
        [3, 7],
        "assistance",
        7,
        4,
        2,
        1.8,
        [2, 0, 0, 1, 3],
    ),
    "outreach": _profile(
        "Carrying supplies",
        1.05,
        [0.7, 0.55],
        [17, 32],
        None,
        "open",
        5,
        2,
        0.8,
        0.55,
        [0, 0, 0, 0, 0],
    ),
    "produce": _profile(
        "Carrying produce",
        0.9,
        [0.85, 0.6],
        [12, 25],
        None,
        "assistance",
        7,
        3,
        1.2,
        0.9,
        [2, 0, 0, 0, 1],
    ),
    "stretcher": _profile(
        "Stretcher team",
        0.75,
        [1.2, 1],
        [6, 12],
        [3, 6],
        "blocked",
        8,
        5,
        0,
        0,
        [2, 0, 1, 1, 3],
    ),
}

WEATHER = {
    "dry": dict(surface_factor=[1, 1, 1.12, 1.18, 1.45], hazard_status=0),
    "rain": dict(surface_factor=[1.15, 1.15, 1.35, 1.65, 1.95], hazard_status=2),
    "storm": dict(surface_factor=[1.4, 1.4, 1.65, 2, 2.4], hazard_status=3),
}

_RULES = dict(
    profiles=PROFILES,
    weather=WEATHER,
    statuses=list(STATUSES),
    reasons=list(REASONS),
    surfaces=list(SURFACES),
    barriers=["none", "flood", "landslide", "both"],
    notes=[
        "Hypothetical trips only. No safety, legal, medical or emergency assessment.",
        "Width minima and absolute slope maxima are [independent, assisted]. Null omits that check.",
        "Missing width, grade or crossfall uses NaN (JSON null). Unchecked steps, rail or barrier use -1.",
        "Steps count exterior risers. Rail is 1 present or 0 absent. On stairs use the stair rule instead of the grade limit.",
        "Rail means assistance without a rail and unknown with an unchecked rail. Open allows stairs.",
        "Unchecked stairs are unknown unless open and within the independent grade limit. If both stairs and slope would block travel, the link is blocked.",
        "A missing grade is unknown on non-stairs. A missing width or required crossfall is always unknown unless another factor blocks travel.",
        "Surface factor and surface status use the surface index. Firm includes stabilized material.",
        "Weather hazard status applies to flagged links. An unchecked barrier is unknown in rain and storm. No hazard penalty in dry weather.",
        "Highest status wins. Reason gives the first matching issue of that severity in code order.",
        "For non-stairs, effort = 1 + directional factor * abs(grade_pct) / 100. On stairs use effort 1.",
        "Seconds = (length_m / speed_mps * effort + steps * directional step seconds) * surface factor + length_m / 50 * rest_s_per_50m.",
        "Positive grade is uphill. Level steps use the smaller delay. Missing grade and step count use zero for timing. Blocked means no traversal.",
        "Breaks are an averaged allowance. Seats, turning space, landings and helper availability are unverified.",
        "Design references inform the chair screen and rest interval only. Times and passability are invented for comparison.",
    ],
    references={
        "Site ramps and clear width": "https://www.access-board.gov/ada/guides/chapter-4-ramps-and-curb-ramps/",
        "Ground surfaces": "https://www.access-board.gov/ada/guides/chapter-3-floor-and-ground-surfaces/",
        "Steps and alternatives": "https://www.nzta.govt.nz/assets/Walking-Cycling-and-Public-Transport/docs/pedestrian-network-guidance/docs/3.3-paths-apr-2026.pdf#page=27",
        "Seating interval": "https://assets.publishing.service.gov.uk/media/61d32bb7d3bf7f1f72b5ffd2/inclusive-mobility-a-guide-to-best-practice-on-access-to-pedestrian-and-transport-infrastructure.pdf#page=31",
    },
)


def rules():
    """Return an independent JSON-ready configuration for a simulation."""
    return deepcopy(_RULES)


class Cost(NamedTuple):
    seconds: np.ndarray
    status: np.ndarray
    reason: np.ndarray


def _codes(name, data, low, high):
    values = np.asarray(data)
    if not np.all((values >= low) & (values <= high) & (np.floor(values) == values)):
        raise ValueError(f"{name} must be integral in [{low}, {high}]")
    return values.astype(np.int32, copy=False)


def _validate(p, season):
    """Reject ambiguous overrides before they can change a route."""
    if p["stairs"] not in ("open", "rail", "assistance", "blocked"):
        raise ValueError("Unknown stairs policy")
    if not isfinite(p["speed_mps"]) or p["speed_mps"] <= 0:
        raise ValueError("speed_mps must be finite and positive")
    for key in (
        "uphill_factor",
        "downhill_factor",
        "up_step_s",
        "down_step_s",
        "rest_s_per_50m",
    ):
        if not isfinite(p[key]) or p[key] < 0:
            raise ValueError(f"{key} must be finite and nonnegative")
    for key in ("width_m", "grade_pct", "crossfall_pct"):
        if key == "crossfall_pct" and p[key] is None:
            continue
        limits = p[key][::-1] if key == "width_m" else p[key]
        if len(limits) != 2 or not (0 <= limits[0] <= limits[1] < np.inf):
            raise ValueError(
                f"Invalid {key} limits for independent and assisted travel"
            )
    levels = p["surface_status"]
    if len(levels) != len(SURFACES) or any(x not in range(4) for x in levels):
        raise ValueError("Invalid surface_status")
    if season["hazard_status"] not in range(4):
        raise ValueError("Invalid hazard_status")
    factors = season["surface_factor"]
    if len(factors) != len(SURFACES) or not all(isfinite(x) and x > 0 for x in factors):
        raise ValueError("Invalid surface_factor")


def cost(
    profile,
    weather,
    *,
    length_m,
    grade_pct,
    width_m,
    steps,
    surface,
    crossfall_pct,
    handrail,
    barrier,
    config=None,
):
    """Broadcast edge arrays and return seconds, status and one primary reason.

    Seconds alone include assumed help and optimistic unknowns. Filter on
    status before routing. Use config=rules() with edits for sensitivity runs.
    """
    settings = _RULES if config is None else config
    p = settings["profiles"][profile]
    season = settings["weather"][weather]
    _validate(p, season)
    length = np.asarray(length_m, dtype=float)
    grade = np.asarray(grade_pct, dtype=float)
    width = np.asarray(width_m, dtype=float)
    cross = np.abs(np.asarray(crossfall_pct, dtype=float))
    if not np.all(np.isfinite(length) & (length >= 0)):
        raise ValueError("length_m must be finite and nonnegative")
    if np.any(np.isinf(width) | (width < 0)):
        raise ValueError("width_m must be nonnegative or NaN")
    if np.any(np.isinf(grade)):
        raise ValueError("grade_pct must be finite or NaN")
    if np.any(np.isinf(cross)):
        raise ValueError("crossfall_pct must be finite or NaN")
    steps = _codes("steps", steps, -1, np.iinfo(np.int32).max)
    rail = _codes("handrail", handrail, -1, 1)
    material = _codes("surface", surface, 0, len(SURFACES) - 1)
    hazard = _codes("barrier", barrier, -1, 3)
    shape = np.broadcast_shapes(
        *(
            np.shape(a)
            for a in (length, grade, width, cross, steps, rail, material, hazard)
        )
    )
    status = np.zeros(shape, dtype=np.uint8)
    reason = np.zeros(shape, dtype=np.uint8)

    def flag(mask, severity, code):
        update = mask & (severity > status)
        np.copyto(status, severity, where=update)
        np.copyto(reason, code, where=update)

    if season["hazard_status"]:
        for i in (1, 2, 3):
            flag(hazard == i, season["hazard_status"], i)
        flag(hazard == -1, UNKNOWN, 4)

    stair = steps > 0
    policy = p["stairs"]
    if policy == "blocked":
        flag(stair, BLOCKED, 5)
    elif policy == "assistance":
        flag(stair, ASSISTANCE, 5)
    if policy != "open":
        flag(steps == -1, UNKNOWN, 6)
    if policy == "rail":
        flag(stair & (rail == 0), ASSISTANCE, 7)
        flag(stair & (rail == -1), UNKNOWN, 8)

    independent, assisted = p["width_m"]
    flag(width < assisted, BLOCKED, 9)
    flag(width < independent, ASSISTANCE, 9)
    flag(np.isnan(width), UNKNOWN, 10)
    independent, assisted = p["grade_pct"]
    # With unobserved stairs a steep link could be a walkable flight.
    steep = np.abs(grade)
    if policy != "blocked":
        flag((steps == -1) & (steep > independent), UNKNOWN, 6)
    flag(((steps == 0) | (policy == "blocked")) & (steep > assisted), BLOCKED, 11)
    flag(~stair & (steep > independent), ASSISTANCE, 11)
    flag(~stair & np.isnan(grade), UNKNOWN, 12)
    if p["crossfall_pct"] is not None:
        independent, assisted = p["crossfall_pct"]
        flag(cross > assisted, BLOCKED, 13)
        flag(cross > independent, ASSISTANCE, 13)
        flag(np.isnan(cross), UNKNOWN, 14)
    surface_status = np.asarray(p["surface_status"], dtype=np.uint8)[material]
    flag(material != 0, surface_status, 15)
    flag(material == 0, surface_status, 16)

    # Count stair effort once. A steep flight is not a continuous incline.
    factor = np.where(grade > 0, p["uphill_factor"], p["downhill_factor"])
    effort = 1 + np.where(stair | np.isnan(grade), 0, steep * factor / 100)
    up, down = p["up_step_s"], p["down_step_s"]
    delay = np.where(grade > 0, up, np.where(grade < 0, down, min(up, down)))
    moving = length / p["speed_mps"] * effort + np.maximum(steps, 0) * delay
    seconds = moving * np.asarray(season["surface_factor"])[material]
    seconds += length / 50 * p["rest_s_per_50m"]
    return Cost(np.where(status == BLOCKED, np.inf, seconds), status, reason)
