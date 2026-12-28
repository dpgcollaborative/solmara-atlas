"""Sensitivity of P2 registration gaps and visiting circuits to two separate assumptions."""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from math import inf
from pathlib import Path
from random import Random

from population_households import G2, read_csv, write_csv, write_json
from population_profile import load
from population_registration import SLOTS, _read
from reconcile_civil import gaps, index
from reconcile_population import check_source
from baseline_sources import P2

INPUTS = (
    "population/summary.json",
    "population/controls.json",
    "population/places.csv",
    "population/registration/places.csv",
    "population/registration/areas.csv",
    "population/operations/calendar.csv",
    "directory/access/places.csv",
    "registers/country/zone-rates.csv",
)
MEASURES = {"under5_unregistered": "age0_4", "missed_by_one": "births"}
# Percentage of ordinary timely registrations delayed beyond three months, and age due.
TIMINGS = {
    "early": (0, 2.5),
    "six_5pct": (5, 6.5),
    "eleven_5pct": (5, 11.5),
    "eleven_15pct": (15, 11.5),
}
PLANS = ("quarterly", "rebook", "island_monthly", "monthly_equal_slots")
METRICS = (
    "contacts",
    "intakes",
    "expired",
    "routine_before_intake",
    "routine_before_review",
    "additional",
    "accelerated",
    "age_months",
)


def allocation(root, places):
    """Change one within-commune weight at a time. Every local denominator stays fixed."""
    access = index(
        (
            r
            for r in read_csv(root / "directory/access/places.csv")
            if (r["service"], r["case"], r["season"])
            == ("civilOffices", "official", "rainy")
        ),
        "place_id",
    )
    if access.keys() != places.keys():
        raise ValueError("Missing or unexpected civil travel times")
    rates = {
        r["zone"]: 100 - int(r["registeredWithinOneYearPercent"])
        for r in read_csv(root / "registers/country/zone-rates.csv")
    }
    areas = index(read_csv(root / "population/registration/areas.csv"), "code")
    groups = defaultdict(list)
    for pid, p in sorted(places.items()):
        r = access[pid]
        if (
            r["residents"] != p["residents"]
            or not r["p50_min"]
            or int(r["unreachable"])
        ):
            raise ValueError(f"Unresolved travel denominator at {pid}")
        groups[p["commune_code"]].append(
            dict(
                commune_code=p["commune_code"],
                place_id=pid,
                rainy_median_min=r["p50_min"],
                over_hour=int(float(r["p50_min"]) > 60),
                births=int(p["births"]),
                age0_4=int(p["age0_4"]),
            )
        )
    if groups.keys() != {k for k, a in areas.items() if a["level"] == "commune"}:
        raise ValueError("Registration geography changed")
    bounds = []
    for code, group in sorted(groups.items()):
        weights = [rates[places[r["place_id"]]["zone"]] for r in group]
        for field, denominator in MEASURES.items():
            n = [r[denominator] for r in group]
            target = int(areas[code][field])
            if sum(n) != int(areas[code][denominator]):
                raise ValueError(f"Inconsistent {denominator} for {code}")
            far = sum(r[denominator] for r in group if r["over_hour"])
            record = dict(
                commune_code=code,
                measure=field,
                total=target,
                over_hour_population=far,
                minimum=max(0, target - (sum(n) - far)),
                maximum=min(target, far),
            )
            for variant, scale in (
                ("half", (2, 1)),
                ("baseline", (1, 1)),
                ("double", (1, 2)),
            ):
                adjusted = [
                    w * scale[r["over_hour"]]
                    for w, r in zip(weights, group, strict=True)
                ]
                values = gaps(target, n, adjusted)
                column = variant + "_" + field
                for r, v in zip(group, values, strict=True):
                    if variant == "baseline" and v != int(places[r["place_id"]][field]):
                        raise ValueError(f"Failed P2 replay at {r['place_id']}")
                    r[column] = v
                record[variant] = sum(r[column] for r in group if r["over_hour"])
            bounds.append(record)
    return [p for code in sorted(groups) for p in groups[code]], bounds


def select(routine, seed):
    """At age three see only today's registrations. Draw half from the rest."""
    rng = Random("contact/" + seed)
    pending = [[] for _ in range(12)]
    for child, due in routine.items():
        if due > 3:
            pending[child % 12].append(child)
    result = []
    seen = 0
    for group in pending:
        rng.shuffle(group)
        count = (seen + len(group) + 1) // 2 - (seen + 1) // 2
        seen += len(group)
        result.append(tuple(group[:count]))
    return tuple(result)


def cohort(births, missing, timing, seed):
    """Anonymous local indices, evenly spaced across months of reaching age three."""
    pct, late = TIMINGS[timing]
    delayed = ((births - missing) * pct + 50) // 100
    dates = [inf] * missing + [late] * delayed + [2.5] * (births - missing - delayed)
    Random("routine/" + seed).shuffle(dates)
    selected = select(dict(enumerate(dates)), seed)
    return missing + delayed, tuple(
        tuple(dates[child] for child in month) for month in selected
    )


def budget(held):
    """Two island slots per month. Carry a lost month's pair to the next visit."""
    result = [0] * 12
    for month in range(12):
        next_visit = next(
            (month + i) % 12 for i in range(12) if (month + i) % 12 + 1 in held
        )
        result[next_visit] += 2
    if max(result) > SLOTS:
        raise ValueError("Rescheduled slots exceed one visit")
    return tuple(result)


def year(opening, contacts, slots, reverse):
    waiting = list(opening)
    totals = dict.fromkeys(METRICS, 0)
    for month, (arrivals, left) in enumerate(zip(contacts, slots, strict=True)):
        totals["contacts"] += len(arrivals)
        # New cases always follow older ones. Same-age order never uses the due date.
        waiting.extend(
            (month, due) for due in (reversed(arrivals) if reverse else arrivals)
        )
        carry = []
        for start, due in waiting:
            age = month - start + 3
            if due <= age:
                totals["routine_before_intake"] += 1
            elif left:
                left -= 1
                totals["intakes"] += 1
                # Classify only after taking a slot. December reviews complete in January.
                if due <= age + 1:
                    totals["routine_before_review"] += 1
                else:
                    totals["age_months"] += age + 1
                    totals["additional" if due == inf else "accelerated"] += 1
            elif age == 10:
                totals["expired"] += 1
            else:
                carry.append((start, due))
        waiting = carry
    return tuple((start - 12, due) for start, due in waiting), totals


def replay(contacts, slots, reverse=False):
    """Wait for identical January queues. Even a small annual deficit can take years to settle."""
    opening = ()
    seen = set()
    while opening not in seen:
        seen.add(opening)
        closing, totals = year(opening, contacts, slots, reverse)
        if closing == opening:
            break
        opening = closing
    else:
        raise ValueError("No stable annual outreach queue")
    if (
        totals["contacts"]
        != totals["intakes"] + totals["expired"] + totals["routine_before_intake"]
        or totals["intakes"]
        != totals["additional"]
        + totals["accelerated"]
        + totals["routine_before_review"]
    ):
        raise ValueError("Unbalanced outreach replay")
    return totals


def visits(root, places, ferries):
    groups = defaultdict(Counter)
    for pid, p in places.items():
        groups[p["district_code"], ferries.get(pid, "")].update(
            births=int(p["births"]), missed_by_one=int(p["missed_by_one"])
        )
    schedule = defaultdict(dict)
    for r in read_csv(root / "population/operations/calendar.csv"):
        if r["reach_pct"] == "50" and r["plan"] in PLANS:
            schedule[r["cancel_months"], r["plan"]][
                r["district_code"], r["ferry_id"]
            ] = r
    if len(schedule) != 16 * 3 or any(
        s.keys() != groups.keys() for s in schedule.values()
    ):
        raise ValueError("Incomplete P2 circuit calendars")

    @lru_cache(maxsize=None)
    def arrivals(circuit, timing):
        base = groups[circuit]
        return cohort(base["births"], base["missed_by_one"], timing, "/".join(circuit))

    @lru_cache(maxsize=None)
    def run(circuit, timing, order, slots):
        pending, contacts = arrivals(circuit, timing)
        result = replay(contacts, slots, order == "reverse")
        # These labels are used for retrospective accounting only.
        missed = sum(month.count(inf) for month in contacts)
        result.update(
            pending_at_three=pending,
            missed_contacts=missed,
            routine_contacts=result["contacts"] - missed,
        )
        return result

    annual, detail = [], []
    for closed in sorted({k[0] for k in schedule}):
        for plan in PLANS:
            equal = plan == "monthly_equal_slots"
            calendar = schedule[closed, "island_monthly" if equal else plan]
            for timing in TIMINGS:
                for order in ("draw", "reverse"):
                    keys = dict(
                        cancel_months=closed, plan=plan, timing=timing, order=order
                    )
                    total = Counter()
                    island = Counter()
                    for circuit, r in sorted(calendar.items()):
                        district, ferry = circuit
                        held = tuple(int(x) for x in r["held_months"].split("+"))
                        slots = (
                            budget(held)
                            if equal and ferry
                            else tuple(SLOTS * int(m in held) for m in range(1, 13))
                        )
                        result = dict(
                            **groups[circuit],
                            attempts=int(r["attempts"]),
                            held=len(held),
                            slots=sum(slots),
                            **run(circuit, timing, order, slots),
                        )
                        result["remaining_gap"] = (
                            result["missed_by_one"] - result["additional"]
                        )
                        result["registered_by_one"] = (
                            result["births"] - result["remaining_gap"]
                        )
                        total.update(result)
                        if ferry:
                            island.update(result)
                        if closed in ("none", "02+11"):
                            detail.append(
                                dict(
                                    **keys,
                                    district_code=district,
                                    ferry_id=ferry,
                                    p2_targeted=None if equal else int(r["completed"]),
                                    **result,
                                )
                            )
                    annual.append(
                        dict(
                            **keys,
                            p2_targeted=None
                            if equal
                            else sum(int(r["completed"]) for r in calendar.values()),
                            **total,
                            island_additional=island["additional"],
                            island_accelerated=island["accelerated"],
                            island_slots=island["slots"],
                        )
                    )
    return annual, detail


def build(data: Path, folder: Path) -> dict:
    out = folder / "outreach"
    if out.exists():
        raise FileExistsError(out)
    root = data / "reconciled"
    reference = data / "reference"
    check_source(root, P2, INPUTS)
    check_source(reference, G2, ["solmara.gpkg"])
    metadata = json.loads(
        (root / "population/summary.json").read_text(encoding="utf-8")
    )
    if metadata["edition"] != "2026.8-P2" or metadata["reference_sha256"] != G2:
        raise ValueError("Expected P2 on G2")
    controls = load(root / "population/controls.json")
    source, _, ferries = _read(reference, root / "population", controls["derived"])
    places = index(read_csv(root / "population/registration/places.csv"), "place_id")
    if places.keys() != {r["place_id"] for r in source}:
        raise ValueError("Different G2 and P2 settlements")
    rows, bounds = allocation(root, places)
    annual, detail = visits(root, places, ferries)
    summary = dict(
        edition=metadata["edition"],
        as_of=metadata["as_of"],
        p2_sha256=P2,
        g2_sha256=G2,
        over_hour={
            field: {
                k: sum(r[k] for r in bounds if r["measure"] == field)
                for k in (
                    "total",
                    "over_hour_population",
                    "minimum",
                    "half",
                    "baseline",
                    "double",
                    "maximum",
                )
            }
            for field in MEASURES
        },
        timing={
            name: dict(percent_delayed=pct, due_age_months=age)
            for name, (pct, age) in TIMINGS.items()
        },
        interpretation="Separate experiments. Annual birth gaps and resident children are distinct counts. Contact at age three months samples half the children still without a record. Only additional completions change the annual gap.",
    )
    out.mkdir(parents=True)
    for name, table in (
        ("places", rows),
        ("communes", bounds),
        ("calendars", annual),
        ("circuits", detail),
    ):
        write_csv(out / (name + ".csv"), table)
    write_json(out / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.data, args.folder), indent=2))
