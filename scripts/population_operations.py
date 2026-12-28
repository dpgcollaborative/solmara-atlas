"""Evaluate alternate dates for the same visiting circuits, separately from payment envelopes."""

from collections import Counter
from itertools import combinations
import json

from population_households import read_csv, write_csv, write_json
from population_registration import MONTHS, QUARTERS, queue

WET = (1, 2, 3, 4, 11, 12)
PLANS = ("quarterly", "rebook", "island_monthly", "monthly")
PROGRAMMES = {
    "CSG": ("child", "monthly"),
    "OAP": ("person", "monthly"),
    "DAL": ("person", "monthly"),
    "CRC": ("household", "per-event"),
}


def rebook(visits, blocked):
    """Retry a missed appointment in the next free month of the repeating calendar."""
    if any(
        len(set(m)) != len(m) or not set(m).issubset(MONTHS) for m in (visits, blocked)
    ):
        raise ValueError("Invalid calendar")
    used = set(visits) - set(blocked)
    for lost in sorted(set(visits) & set(blocked)):
        for j in range(1, 13):
            m = (lost + j - 1) % 12 + 1
            if m not in blocked and m not in used:
                used.add(m)
                break
        else:
            raise ValueError("No replacement capacity")
    return tuple(sorted(used))


def envelopes(programmes):
    if programmes.keys() != PROGRAMMES.keys():
        raise ValueError("Unknown benefit portfolio")
    rows = []
    for code, (unit, freq) in PROGRAMMES.items():
        p = programmes[code]
        if p["frequency"] != freq:
            raise ValueError("Check benefit frequency " + code)
        n, cash = p["caseload"], p["amount_xsl"]
        if any(type(x) is not int or x <= 0 for x in (n, cash)):
            raise ValueError("Invalid benefit terms")
        monthly = n if freq == "monthly" else 0
        rows.append(
            dict(
                code=code,
                unit=unit,
                frequency=freq,
                caseload=n,
                amount_xsl=cash,
                payments_per_month=monthly,
                monthly_xsl=monthly * cash,
                baseline_year_xsl=monthly * cash * 12,
                single_event_xsl=(n - monthly) * cash,
            )
        )
    return rows


def months(when):
    return "+".join(f"{m:02}" for m in when) or "none"


def calendars(out):
    folder = out / "registration"
    gap = json.loads((folder / "summary.json").read_text())["missed_by_one"]
    # Reuse the precise circuit-level contact counts for each level of reach.
    rates = {"quarterly": 50, "quarterly_low_reach": 25}
    inputs = {k: Counter() for k in rates.values()}
    for record in read_csv(folder / "queue.csv"):
        plan = record["scenario"]
        if plan in rates:
            inputs[rates[plan]][record["district_code"], record["ferry_id"]] += int(
                record["new_cases"]
            )
    rows = []
    totals = []
    for reach, circuits in inputs.items():
        if len(circuits) != 14 or sum(circuits.values()) != (gap * reach + 50) // 100:
            raise ValueError("Extra circuits or missing demand")
        for closed in [(), *combinations(WET, 2)]:
            for plan in PLANS:
                metrics = Counter()
                for (district, ferry), n in sorted(circuits.items()):
                    scheduled = (
                        MONTHS
                        if plan == "monthly" or (ferry and plan == "island_monthly")
                        else QUARTERS
                    )
                    blocked = closed if ferry else ()
                    lost = len(set(scheduled) & set(blocked))
                    held = (
                        rebook(scheduled, blocked)
                        if plan == "rebook"
                        else tuple(m for m in scheduled if m not in blocked)
                    )
                    records = queue(n, held, ())
                    values = dict(
                        attempts=len(held) + lost,
                        held=len(held),
                        cancelled=lost,
                        contactable=n,
                        completed=sum(r["additional_by_one"] for r in records),
                        age_months=sum(r["age_months_sum"] for r in records),
                        expired=sum(r["expired"] for r in records),
                    )
                    if values["expired"] + values["completed"] != n:
                        raise ValueError("Unbalanced mobile queue")
                    metrics.update(values)
                    rows.append(
                        dict(
                            cancel_months=months(closed),
                            plan=plan,
                            reach_pct=reach,
                            district_code=district,
                            ferry_id=ferry,
                            held_months=months(held),
                            **values,
                        )
                    )
                totals.append(
                    dict(
                        cancel_months=months(closed),
                        plan=plan,
                        reach_pct=reach,
                        **metrics,
                        missing_by_one=gap - metrics["completed"],
                    )
                )
    return rows, totals


def build(reference, out, controls):
    if not (reference / "reference.json").is_file():
        raise ValueError("G2 reference missing")
    folder = out / "operations"
    folder.mkdir()
    payments = envelopes(controls["programmes"])
    rows, results = calendars(out)
    year = sum(p["baseline_year_xsl"] for p in payments)
    event = sum(p["single_event_xsl"] for p in payments)
    spread = {}
    for pct in (25, 50):
        for plan in PLANS:
            closed = [
                r
                for r in results
                if r["reach_pct"] == pct
                and r["plan"] == plan
                and r["cancel_months"] != "none"
            ]
            spread[f"{plan}_{pct}"] = {
                k: [min(r[k] for r in closed), max(r[k] for r in closed)]
                for k in (
                    "attempts",
                    "held",
                    "completed",
                    "age_months",
                    "missing_by_one",
                )
            }
    summary = dict(
        baseline_year_xsl=year,
        one_event_year_xsl=year + event,
        closure_pairs=len(list(combinations(WET, 2))),
        wet_months=list(WET),
        calendar_ranges=spread,
        timing="Postpone each lost quarterly visit to the next open month with no other visit on the same circuit. December carries into January.",
        interpretation="All pairs of two disrupted wet-season months, same pair for both ferries. No probabilities. Counts of attempted visits do not estimate cost.",
        scope="Benefit envelopes at constant caseload. No attribution of eligibility, duplicate people across payments or transfers to places.",
    )
    write_csv(folder / "payments.csv", payments)
    write_csv(folder / "calendar.csv", rows)
    write_csv(folder / "totals.csv", results)
    write_json(folder / "summary.json", summary)
    return summary
