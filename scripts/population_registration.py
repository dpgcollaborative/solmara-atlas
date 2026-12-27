"""Annual registration demand and additional mobile sessions on the G2 geography."""

from collections import Counter
from contextlib import closing
import csv
from fractions import Fraction
import json
from math import lcm
from pathlib import Path
import sqlite3

from population_profile import apportion


COUNTS = (
    "residents",
    "age0_4",
    "age18_plus",
    "births",
    "registered_by_one",
    "missed_by_one",
    "under5_registered",
    "under5_unregistered",
    "adult_cardholders",
    "adults_without_card",
)
SERVICES = {"civilOffices": "civil_offices", "idCentres": "id_centres"}
POLICY_COUNTS = (
    "scheduled_visits",
    "cancelled_visits",
    "held_visits",
    "slots",
    "intakes",
    "additional_by_one",
    "expired",
    "age_months_sum",
)
MONTHS = tuple(range(1, 13))
QUARTERS = (2, 5, 8, 11)
DISRUPTION = (2, 11)
PLANS = {
    # Months scheduled, cancelled island visits, percentage contactable.
    "baseline": ((), (), 50),
    "quarterly": (QUARTERS, (), 50),
    "monthly": (MONTHS, (), 50),
    "quarterly_disrupted": (QUARTERS, DISRUPTION, 50),
    "monthly_disrupted": (MONTHS, DISRUPTION, 50),
    "quarterly_low_reach": (QUARTERS, (), 25),
    "monthly_low_reach": (MONTHS, (), 25),
}
FERRIES = {"pyr_suspended": "FR-02", "nor_suspended": "FR-01"}
SLOTS = 6


def queue(annual, visits, cancellations):
    """Repeat one calendar until January opens with the previous December's queue."""
    # Cases enter at three months. Seven bins carried over to the next intake
    # become ages 10 down to 4. Intake at ten still permits review by month 11.
    waiting = [0] * 7
    pending = pending_age = 0
    while True:
        opening = (waiting.copy(), pending, pending_age)
        rows = []
        for month in MONTHS:
            arrivals = (annual * month + 6) // 12 - (annual * (month - 1) + 6) // 12
            waiting.append(arrivals)
            scheduled = int(month in visits)
            cancelled = int(scheduled and month in cancellations)
            held = scheduled - cancelled
            slots = held * SLOTS
            taken = age_sum = 0
            for i, count in enumerate(waiting):
                n = min(count, slots - taken)
                waiting[i] -= n
                taken += n
                age_sum += n * (11 - i)  # age on completion, one month after intake
            expired = waiting.pop(0)
            rows.append(
                dict(
                    month=month,
                    new_cases=arrivals,
                    scheduled_visits=scheduled,
                    cancelled_visits=cancelled,
                    held_visits=held,
                    slots=slots,
                    intakes=taken,
                    additional_by_one=pending,
                    age_months_sum=pending_age,
                    expired=expired,
                    waiting=sum(waiting),
                )
            )
            pending, pending_age = taken, age_sum
        if opening == (waiting, pending, pending_age):
            return rows


def _read(reference, out, derived):
    with (out / "places.csv").open(encoding="utf-8", newline="") as stream:
        raw = list(csv.DictReader(stream))
    data = {r["place_id"]: r for r in raw}
    if len(data) != len(raw):
        raise ValueError("duplicate population place_id")
    uri = (reference / "solmara.gpkg").resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        places = db.execute(
            "SELECT place_id, name, district_code, zone, residents FROM places ORDER BY place_id"
        ).fetchall()
        offices = db.execute(
            "SELECT district_code, service, planned, authored, unplaced FROM district_supply "
            "WHERE service IN ('civilOffices', 'idCentres') ORDER BY district_code, service"
        ).fetchall()
        # Isolate a lost fixed office route from an already unreachable one.
        lost = db.execute(
            "SELECT s.place_id, s.scenario FROM service_access s JOIN service_access r "
            "ON s.place_id = r.place_id AND s.category = r.category "
            "WHERE s.category = 'civil' AND s.scenario IN ('pyr_suspended','nor_suspended') "
            "AND s.status = 'unreachable' AND r.scenario = 'rainy_mixed' AND r.status = 'reachable'"
        ).fetchall()
    if len(data) != len(places) or set(data) != {p[0] for p in places}:
        raise ValueError("population places differ from reference")

    rows = []
    districts = {}
    for key, name, district, zone, residents in places:
        r = data[key]
        children = int(r["age0_4"])
        adults = int(r["age18_plus"])
        if (
            (r["name"], r["district_code"], r["zone"], int(r["residents"]))
            != (name, district, zone, residents)
            or min(children, adults) < 0
            or children + adults > residents
        ):
            raise ValueError(f"invalid place or age controls for {key}")
        rows.append(
            dict(
                place_id=key,
                name=name,
                district_code=district,
                zone=zone,
                residents=residents,
                age0_4=children,
                age18_plus=adults,
            )
        )
        districts.setdefault(district, {"district_code": district})
    for field, control in (
        ("age0_4", "under5Population"),
        ("age18_plus", "adultPopulation"),
    ):
        if sum(r[field] for r in rows) != derived[control]:
            raise ValueError(f"inconsistent national {field}")

    for district, kind, planned, mapped, unplaced in offices:
        field = SERVICES[kind]
        if (
            district not in districts
            or field in districts[district]
            or min(mapped, unplaced) < 0
            or planned != mapped + unplaced
        ):
            raise ValueError(f"inconsistent service counts for {district}/{kind}")
        districts[district][field] = planned
        districts[district]["mapped_" + field] = mapped
    if any(field not in d for d in districts.values() for field in SERVICES.values()):
        raise ValueError("incomplete district service counts")
    ferries = {key: FERRIES[scenario] for key, scenario in lost}
    islands = {r["place_id"] for r in rows if r["zone"] == "outer-island"}
    if len(lost) != len(ferries) or ferries.keys() != islands:
        raise ValueError("review island circuits against G2 suspension scenarios")
    return rows, districts, ferries


def _weights(zones, field, maximum=1):
    """Keep the supplied decimal precision in a common integer scale."""
    rates = [Fraction(str(z[field])) for z in zones]
    if any(not 0 <= rate <= maximum for rate in rates):
        raise ValueError(f"invalid profile rates for {field}")
    scale = lcm(*(r.denominator for r in rates))
    return scale, [int(r * scale) for r in rates]


def _allocate(rows, controls):
    d = controls["derived"]
    zones = [controls["zones"][p["zone"]] for p in rows]
    _, rate = _weights(zones, "births_per_1000", 1000)
    year_scale, early = _weights(zones, "registered_by_one")
    card_scale, card = _weights(zones, "adult_id")
    births = apportion(
        d["births"], [r["residents"] * rate[i] for i, r in enumerate(rows)]
    )
    weights = [n * early[i] for i, n in enumerate(births)]
    registered = apportion((sum(weights) + year_scale // 2) // year_scale, weights)
    # The profile does not give a separate under-five rate for each zone.
    # Use relative shortfalls to allocate the independently fixed stock gap.
    children = apportion(
        d["under5Population"] - d["under5WithRegisteredBirth"],
        [r["age0_4"] * (year_scale - early[i]) for i, r in enumerate(rows)],
    )
    adults = apportion(
        d["adultPopulation"] - d["nationalIdHolders"],
        [r["age18_plus"] * (card_scale - card[i]) for i, r in enumerate(rows)],
    )
    for i, row in enumerate(rows):
        row.update(
            births=births[i],
            registered_by_one=registered[i],
            missed_by_one=births[i] - registered[i],
            under5_registered=row["age0_4"] - children[i],
            under5_unregistered=children[i],
            adult_cardholders=row["age18_plus"] - adults[i],
            adults_without_card=adults[i],
        )
        if min(row[k] for k in COUNTS) < 0:
            raise ValueError("profile incompatible with place denominators")


def _sum(rows, fields):
    return {k: sum(r[k] for r in rows) for k in fields}


def _outreach(rows, districts, ferries):
    gaps = Counter()
    for r in rows:
        gaps[r["district_code"], ferries.get(r["place_id"], "")] += r["missed_by_one"]
    # Hold the same contactable pool across policies. Each case occurs once.
    circuits = sorted(gaps)
    policies, monthly, scenarios = [], [], {}
    for name, (visits, cancellations, reach) in PLANS.items():
        available = apportion(
            (sum(gaps.values()) * reach + 50) // 100, [gaps[c] for c in circuits]
        )
        by_district = {}
        for (code, ferry), volume in zip(circuits, available, strict=True):
            circuit = "outer-island" if ferry else "other"
            cancel = cancellations if ferry else ()
            for record in queue(volume, visits, cancel):
                monthly.append(
                    dict(
                        scenario=name,
                        district_code=code,
                        circuit=circuit,
                        ferry_id=ferry,
                        **record,
                    )
                )
                by_district.setdefault(code, []).append(record)

        annual = []
        for code, months in by_district.items():
            district = districts[code]
            result = _sum(months, POLICY_COUNTS)
            extra = result["additional_by_one"]
            contactable = sum(m["new_cases"] for m in months)
            result.update(
                contactable=contactable,
                unreached=district["missed_by_one"] - contactable,
                registered_by_one=district["registered_by_one"] + extra,
                missed_by_one=district["missed_by_one"] - extra,
            )
            annual.append(result)
            policies.append(dict(scenario=name, district_code=code, **result))
        scenarios[name] = _sum(annual, annual[0].keys())
    return policies, monthly, scenarios


def build(reference: Path, out: Path, controls: dict) -> dict:
    """Read G2 and the population stage without altering either input."""
    places, districts, ferries = _read(reference, out, controls["derived"])
    _allocate(places, controls)
    for code, row in districts.items():
        row.update(_sum([p for p in places if p["district_code"] == code], COUNTS))
    policies, months, scenarios = _outreach(places, districts, ferries)
    routes = {}
    for suspension, ferry in FERRIES.items():
        lost = [p for p in places if ferries.get(p["place_id"]) == ferry]
        routes[ferry] = dict(
            scenario=suspension,
            places=len(lost),
            **_sum(lost, ("residents", "births", "missed_by_one")),
        )
    ordered = [districts[k] for k in sorted(districts)]
    fields = (*COUNTS, *SERVICES.values(), *("mapped_" + k for k in SERVICES.values()))
    summary = dict(
        **_sum(ordered, fields),
        scenarios=scenarios,
        ferries=routes,
        assumptions=dict(
            contactable_share=0.5,
            low_contactable_share=0.25,
            slots_per_visit=SLOTS,
            contact_age_months=3,
            review_months=1,
            latest_intake_age_months=10,
            quarterly_months=list(QUARTERS),
            disrupted_outer_island_months=list(DISRUPTION),
        ),
    )
    folder = out / "registration"
    folder.mkdir()
    for stem, rows in (
        ("places", places),
        ("districts", ordered),
        ("policies", policies),
        ("queue", months),
    ):
        with (folder / f"{stem}.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=rows[0].keys(), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
    (folder / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return summary
