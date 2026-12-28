"""Compare administrative destinations, first-contact catchments and fixed primary layouts."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path

from baseline_assignment_health import exchange, exchange_stops, health_screen
from baseline_assignment_schools import schools
from infrastructure_public import RUNS
from population_households import G2, open_db, read_csv, write_csv, write_json
from reconcile_civil import index
from reconcile_counters import choice, costs, directory
from reconcile_population import check_source
from baseline_sources import P2

INPUTS = (
    "directory/sites.csv",
    "directory/staff.csv",
    "directory/combined.csv",
    "directory/assignments.csv",
    "population/summary.json",
    "population/people.sqlite",
    "population/registration/places.csv",
    "population/schools/places.csv",
    "population/schools/districts.csv",
    "population/schools/summary.json",
)
PARTNER = {"XS-0101": "PS-003"}
STATUSES = ("within60", "beyond60", "unreachable")


def accepted(places, offices, as_of):
    """Home jurisdiction and assumed acceptance are separate from physical reach."""
    districts = sorted({p["district_code"] for p in places.values()})
    options = {}
    rules = []
    for district in districts:
        local = {k: r for k, r in offices.items() if r["district_code"] == district}
        if bool(local) == (district in PARTNER):
            raise ValueError(f"Unexpected district without a local counter: {district}")
        for policy, allowed in (
            ("nearest", offices),
            ("district", local),
            ("partner", local or {PARTNER[district]: offices[PARTNER[district]]}),
        ):
            options[policy, district] = allowed
            for key, office in offices.items():
                rules.append(
                    dict(
                        policy=policy,
                        as_of=as_of,
                        effective_from="",
                        effective_to="",
                        district_code=district,
                        civil_id=key,
                        office_district=office["district_code"],
                        assumed_accepted=int(key in allowed),
                        partner=int(
                            policy == "partner" and key == PARTNER.get(district)
                        ),
                        hours=office["hours"],
                        position=office["position"],
                    )
                )
    return options, rules


def compare_offices(run, times, places, offices, options, report, rows, loads):
    for case, delay in (("official", 0), ("plus15", 15)):
        for policy in ("nearest", "district", "partner"):
            keys = dict(scenario=run, case=case, policy=policy)
            counts = Counter(
                dict.fromkeys(
                    (*STATUSES, "unmatched", "outside_places", "outside_births"), 0
                )
            )
            load = Counter()
            for place, p in places.items():
                district, n = p["district_code"], int(p["births"])
                allowed = options[policy, district]
                route = choice(times[place], allowed, delay)
                dest = route["civil_id"]
                target = offices[dest]["district_code"] if dest else ""
                status = route.pop("screen")
                if not allowed:
                    status = "unmatched"
                elif status.endswith("_within60"):
                    status = "within60"
                counts[status] += n
                if dest:
                    load[dest] += n
                    if district != target:
                        counts["outside_places"] += 1
                        counts["outside_births"] += n
                rows.append(
                    dict(
                        **keys,
                        place_id=place,
                        district_code=district,
                        births=n,
                        office_district=target,
                        allowed=len(allowed),
                        status=status,
                        **route,
                    )
                )
            if (
                sum(load.values()) + counts["unmatched"] + counts["unreachable"]
                != 23728
            ):
                raise ValueError("Births no longer balance")
            for k, office in offices.items():
                loads.append(
                    dict(**keys, civil_id=k, hours=office["hours"], births=load[k])
                )
            report.append(dict(**keys, **counts))


def administration(db, places):
    seats = {}
    for level, table in (("district", "adm2"), ("commune", "adm3")):
        for code, seat, start, end in db.execute(
            f"SELECT admin_code,seat_id,valid_on,valid_to FROM {table}"
        ):
            if places[seat][level + "_code"] != code or (level, code) in seats:
                raise ValueError(f"Unexpected seat for {code}")
            seats[level, code] = dict(stop_id=seat, valid_on=start, valid_to=end)
    return seats


def build(data: Path, folder: Path) -> dict:
    folder = folder.resolve()
    out = folder / "assignment"
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    if any((p / "SHA256SUMS").exists() for p in (folder, *folder.parents)):
        raise ValueError("Use an unsealed folder")
    root, ref = data / "reconciled", data / "reference"
    check_source(root, P2, INPUTS)
    check_source(ref, G2, ["solmara.gpkg", "walks/effective.csv.gz"])
    pop = root / "population"
    meta = json.loads((pop / "summary.json").read_text(encoding="utf-8"))
    if meta["edition"] != "2026.8-P2" or meta["reference_sha256"] != G2:
        raise ValueError("Expected P2 on G2")
    places = index(read_csv(pop / "registration/places.csv"), "place_id")
    sites = index(read_csv(root / "directory/sites.csv"), "site_id")
    offices, _ = directory(root / "directory")
    if len(places) != 415 or len(offices) != 22 or len(sites) != 283:
        raise ValueError("Unexpected service inventory")
    options, rules = accepted(places, offices, meta["as_of"])
    report = dict(
        edition=meta["edition"],
        as_of=meta["as_of"],
        p2_sha256=P2,
        g2_sha256=G2,
        seats=[],
        offices=[],
        health={},
        partner=PARTNER,
        exchange_stops=[],
    )
    seat_rows, routes, loads, health = [], [], [], []
    with closing(open_db(ref / "solmara.gpkg")) as db:
        seats = administration(db, places)
        stops = dict(db.execute("SELECT id,node_id FROM net_stops"))
        for run in RUNS:
            times = costs(db, stops, {**seats, **sites}, run)
            for level in ("district", "commune"):
                counts = Counter(dict.fromkeys(STATUSES, 0))
                for place, p in places.items():
                    code, n = p[level + "_code"], int(p["residents"])
                    seat = seats[level, code]
                    t = times[place].get(seat["stop_id"])
                    status = (
                        "unreachable"
                        if t is None
                        else ("within60" if t <= 60 else "beyond60")
                    )
                    counts[status] += n
                    seat_rows.append(
                        dict(
                            scenario=run,
                            level=level,
                            place_id=place,
                            admin_code=code,
                            **seat,
                            residents=n,
                            minutes=None if t is None else round(t, 6),
                            status=status,
                        )
                    )
                report["seats"].append(dict(scenario=run, level=level, **counts))
            compare_offices(
                run, times, places, offices, options, report["offices"], routes, loads
            )
            report["health"][run] = health_screen(
                root, places, sites, times, run, health
            )
            if run != "no_ferry":
                report["exchange_stops"].extend(
                    exchange_stops(sites, times, run.split("_")[0])
                )
        out.mkdir(parents=True)
        report["schools"] = schools(db, pop / "schools", places, out)
    for name, rows in (
        ("seats", seat_rows),
        ("acceptance", rules),
        ("offices", routes),
        ("counter_load", loads),
        ("health", health),
        ("exchange_stops", report["exchange_stops"]),
    ):
        write_csv(out / (name + ".csv"), rows)
    exchange(ref, pop, sites, health, out, report)
    write_json(out / "summary.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    build(args.data, args.folder)
