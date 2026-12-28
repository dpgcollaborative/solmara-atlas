"""Screen fixed civil counter routes for P2 births and possible notification handoffs."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from math import isfinite
from pathlib import Path

from infrastructure_public import RUNS, shortest
from population_households import G2, open_db, read_csv, write_csv, write_json
from reconcile_civil import index
from reconcile_population import check_source

SCREENS = ("illustrative_within60", "unknown_only_within60", "beyond60", "unreachable")


def choice(costs, offices, extra):
    """Rerank at settlement stops. A backup must be in another settlement."""
    options = sorted(
        (costs[r["stop_id"]] + (extra if r["position"] == "centre" else 0), k)
        for k, r in offices.items()
        if r["stop_id"] in costs
    )
    minutes, first = options[0] if options else (None, "")
    office = offices.get(first, {})
    backup_min, backup = next(
        ((t, k) for t, k in options if offices[k]["place_id"] != office["place_id"]),
        (None, ""),
    )
    known = next(
        (k for t, k in options if t <= 60 and offices[k]["hours"] == "illustrative"), ""
    )
    if minutes is None:
        screen = "unreachable"
    elif minutes > 60:
        screen = "beyond60"
    else:
        screen = "illustrative_within60" if known else "unknown_only_within60"
    return dict(
        civil_id=first,
        civil_stop=office.get("stop_id", ""),
        registrar_id=office.get("registrar_id", ""),
        minutes=round(minutes, 6) if first else None,
        hours=office.get("hours", ""),
        backup_id=backup,
        backup_minutes=round(backup_min, 6) if backup else None,
        backup_hours=offices[backup]["hours"] if backup else "",
        illustrative_within60_id=known,
        screen=screen,
    )


def directory(folder):
    sites = index(read_csv(folder / "sites.csv"), "site_id")
    combined = index(read_csv(folder / "combined.csv"), "site_id")
    staff = index(read_csv(folder / "staff.csv"), "staff_id")
    offices = {}
    origins = {}
    for key, row in sites.items():
        if row["service"] == "civilOffices":
            registrar = staff[row["registrar_id"]]
            if registrar["site_id"] != key or registrar["role"] != "Registrar":
                raise ValueError(f"Incorrect registrar for {key}")
            record = combined[key]
            if any(
                record[f] != row[f]
                for f in ("service", "place_id", "stop_id", "door_id")
            ):
                raise ValueError(f"Counter mismatch for {key}")
            supplied = [
                bool(record[f])
                for f in ("days", "opens", "closes", "appointment_slots")
            ]
            if any(supplied) and (
                not all(supplied)
                or record["source"] != "authored"
                or not row["door_id"]
            ):
                raise ValueError(f"Unsupported counter schedule at {key}")
            offices[key] = dict(
                row, hours="illustrative" if all(supplied) else "unknown"
            )
        if "birth-notification" in row["services"].split(","):
            origins[key] = dict(
                origin_id=key,
                origin_stop=row["stop_id"],
                basis="service",
                notifier_id="",
            )
    # A midwife can notify a home birth even where the site lacks the facility service.
    for key, person in staff.items():
        if person["operator"] != "MOH":
            continue
        site = person["site_id"]
        if person["role"] == "Hospital registration clerk":
            origins[site]["notifier_id"] = key
        elif (
            person["role"] == "Midwife"
            and "notify home births" in person["responsibility"]
        ):
            origins[site] = dict(
                origin_id=site,
                origin_stop=sites[site]["stop_id"],
                basis="home_birth_role",
                notifier_id=key,
            )
    return offices, origins


def costs(db, stops, offices, run):
    """The G2 mixed graph is bidirectional. Search once per counter."""
    graph = defaultdict(list)
    for a, b, dry, rainy, ferry in db.execute(
        "SELECT from_node,to_node,dry_mixed_min,rainy_mixed_min,ferry_id FROM net_edges"
    ):
        minutes = dry if run == "dry_mixed" else rainy
        if minutes is None or (ferry and run == "no_ferry"):
            continue
        if not isfinite(minutes) or minutes < 0:
            raise ValueError("Invalid G2 travel cost")
        graph[a].append((b, minutes))
        graph[b].append((a, minutes))
    result = {key: {} for key in stops}
    for destination in sorted({s["stop_id"] for s in offices.values()}):
        best = shortest(graph, stops[destination])
        for key, node in stops.items():
            if node in best:
                result[key][destination] = best[node]
    return result


def build(data: Path, folder: Path) -> dict:
    out = folder / "counters"
    if out.exists():
        raise FileExistsError(out)
    registration = folder / "population/registration"
    meta = json.loads((registration / "summary.json").read_text(encoding="utf-8"))
    if meta["edition"] != "2026.8-P2" or meta["geography"] != "2026.8-G2":
        raise ValueError("Expected P2 on G2")
    offices, origins = directory(folder / "directory")
    places = index(read_csv(registration / "places.csv"), "place_id")
    if (
        len(offices) != meta["civil_offices"]
        or sum(int(p["births"]) for p in places.values()) != meta["births"]
    ):
        raise ValueError("P2 counter or annual birth count mismatch")
    reference = data / "reference"
    check_source(reference, G2, ["solmara.gpkg"])
    rows, notifications, totals = [], [], []
    with closing(open_db(reference / "solmara.gpkg")) as db:
        stops = dict(db.execute("SELECT id,node_id FROM net_stops"))
        if places.keys() != {
            k for (k,) in db.execute("SELECT id FROM net_stops WHERE kind='place'")
        }:
            raise ValueError("Missing P2 origin")
        for run in RUNS:
            times = costs(db, stops, offices, run)
            for case, extra in (("official", 0), ("plus15", 15)):
                keys = dict(scenario=run, case=case)
                counts = Counter(dict.fromkeys(SCREENS, 0))
                for place, p in places.items():
                    route = choice(times[place], offices, extra)
                    n = int(p["births"])
                    rows.append(
                        dict(
                            **keys,
                            place_id=place,
                            district_code=p["district_code"],
                            births=n,
                            **route,
                        )
                    )
                    counts[route["screen"]] += n
                totals.append(dict(**keys, births=meta["births"], **counts))
                for origin in origins.values():
                    route = choice(times[origin["origin_stop"]], offices, extra)
                    notifications.append(dict(**keys, **origin, **route))
    summary = dict(
        edition=meta["edition"],
        geography=meta["geography"],
        as_of=meta["as_of"],
        annual_births=meta["births"],
        places=len(places),
        offices=len(offices),
        hours=dict(Counter(r["hours"] for r in offices.values())),
        notification_origins=dict(Counter(r["basis"] for r in origins.values())),
        scope="Mixed G2 travel between stops. Each alternative uses the same P2 annual births. No demand, appointment, eligibility, notification agreement or registration outcome is inferred.",
        sensitivity="plus15 adds 15 minutes only at civil settlement stops before ranking. no_ferry removes both ferries in rain.",
    )
    out.mkdir()
    write_csv(out / "places.csv", rows)
    write_csv(out / "notifications.csv", notifications)
    write_csv(out / "totals.csv", totals)
    write_json(out / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.data, args.folder), indent=2))
