"""Compare hypothetical hospital locations without changing the national model.

Run with a directory containing national.gpkg. Both scenarios keep every named
hospital open. See PLANNING.md for the two objectives and eligibility rules.
"""

import argparse
import json
from collections import Counter
from itertools import combinations, product
from pathlib import Path

import numpy as np
from osgeo import ogr

from national_catalog import write
from national_services import CLASSES, points
from national_transport import Router, SEASONS


def optimize(baseline, times, residents, eligible, quotas):
    """Enumerate all district choices. Matrices index season, then origin."""
    # Precompute the best time for each district subset. National travel may
    # cross district boundaries, so independently optimizing districts fails.
    choices = []
    for code, gap in sorted(quotas.items()):
        candidates = sorted(eligible[code])
        if gap < 0 or gap > len(candidates):
            raise ValueError(
                f"{code}: cannot allocate {gap} hospitals at {len(candidates)} centres"
            )
        if gap:
            choices.append(
                [
                    (subset, np.minimum.reduce([times[k] for k in subset]))
                    for subset in combinations(candidates, gap)
                ]
            )

    weights = np.asarray(residents)
    best = {}
    count = 0
    for selection in product(*choices):
        count += 1
        nearest = baseline.copy()
        for _, minutes in selection:
            np.minimum(nearest, minutes, out=nearest)
        cost = float(np.sum(nearest * weights))
        covered = int(np.sum((nearest <= 60) * weights))
        for name, score in (
            ("min_time", (cost, -covered)),
            ("max_60", (-covered, cost)),
        ):
            # Sorted combinations give a stable final tie-break.
            if name not in best or score < best[name][0]:
                best[name] = score, [k for subset, _ in selection for k in subset]
    return {name: result[1] for name, result in best.items()}, count


def inventory(db, router, places):
    hospitals = {
        row["id"]: row["settlementId"]
        for row in db.GetLayerByName("services")
        if row["kind"] in CLASSES["hospital"]
    }
    named = Counter(places[k]["district_code"] for k in hospitals.values())
    districts = {}
    for row in db.GetLayerByName("district_supply"):
        if row["service"] != "hospitals":
            continue
        code = row["district_code"]
        if (
            row["authored"] != named[code]
            or row["planned"] != named[code] + row["unplaced"]
        ):
            raise ValueError(f"Inconsistent hospital inventory in {code}")
        districts[code] = dict(
            planned=row["planned"],
            named=named[code],
            unplaced=row["unplaced"],
            eligible=[],
        )
    if set(districts) != {p["district_code"] for p in places.values()}:
        raise ValueError("Hospital inventory must cover every district")

    road_nodes = {
        edge[end]
        for edge in router.edges.values()
        if edge["class"] in ("main road", "local road")
        and edge["dry_vehicle"]
        and edge["rainy_vehicle"]
        for end in ("from_node", "to_node")
    }
    for row in db.GetLayerByName("availability"):
        key = row["id"]
        district = districts[places[key]["district_code"]]
        if (
            district["unplaced"]
            and key not in hospitals.values()
            and row["supply"] == "grid"
            and row["water"] == "piped"
            and router.stops[key]["node_id"] in road_nodes
        ):
            district["eligible"].append(key)
    for district in districts.values():
        district["eligible"].sort()
    return sorted(hospitals), districts


def travel(router, places, destinations):
    """Require a finite mixed-mode baseline for every weighted origin."""
    matrix = []
    for season in SEASONS:
        best = router.targets(destinations, "mixed", season)
        if missing := places.keys() - best.keys():
            raise ValueError(
                f"No {season} mixed route to {destinations} from {min(missing)}"
            )
        matrix.append([best[k][0] for k in places])
    return np.array(matrix, dtype=float)


def evaluate(router, places, name, sites):
    """Re-route to the chosen set, including a no-ferry sensitivity run."""
    result = dict(sites=sites)
    for season, mode in product(SEASONS, ("mixed", "drive")):
        run = f"{season}_{mode}"
        best = router.targets(sites, mode, season)
        off = reached = covered = 0
        cost = 0.0
        for key, place in places.items():
            n = place["residents"]
            minutes, _, _, dest = best.get(key, (None,) * 4)
            place.setdefault(name, {})[run] = dict(destination=dest, minutes=minutes)
            if minutes is None:
                off += n
                continue
            reached += n
            cost += n * minutes
            if minutes <= 60:
                covered += n
        result[run] = dict(
            within60=covered,
            unreachable=off,
            mean_minutes=cost / reached if reached else None,
        )
    return result


def build(directory):
    package = directory / "national.gpkg"
    if not package.is_file():
        raise ValueError(f"Missing {package}")
    router = Router(package)
    with ogr.Open(str(package)) as db:
        records = points(db, "places", "place_id")
        named, districts = inventory(db, router, records)
    places = {
        k: {
            field: records[k][field] for field in ("district_code", "name", "residents")
        }
        for k in sorted(records)
    }
    eligible = {k: row["eligible"] for k, row in districts.items()}
    quotas = {k: row["unplaced"] for k, row in districts.items()}
    times = {
        key: travel(router, places, [key])
        for group in eligible.values()
        for key in group
    }
    residents = [p["residents"] for p in places.values()]
    chosen, count = optimize(
        travel(router, places, named), times, residents, eligible, quotas
    )

    summary = {"named": evaluate(router, places, "named", named)}
    for name, selected in chosen.items():
        for code, district in districts.items():
            district[name] = sorted(
                k for k in selected if places[k]["district_code"] == code
            )
        summary[name] = evaluate(router, places, name, named + selected)

    features = []
    for key in sorted(times):
        row = records[key]
        props = dict(
            place_id=key,
            district_code=row["district_code"],
            name=row["name"],
            status="hypothetical",
            basis="Settlement centre with year-round road, modelled grid and piped water. No site survey.",
            **{name: key in ids for name, ids in chosen.items()},
        )
        features.append(
            dict(
                type="Feature",
                properties=props,
                geometry=dict(type="Point", coordinates=row["xy"]),
            )
        )

    report = dict(
        status="Hypothetical allocations only. Centres stand in for hospital addresses.",
        objective="Equal weight to dry and rainy one-way mixed travel from place centres, weighted by residents.",
        combinations=count,
        candidates=len(times),
        population=sum(residents),
        districts=districts,
        summary=summary,
        places=places,
    )
    write(directory / "planning.json", report)
    write(
        directory / "planning.geojson",
        dict(type="FeatureCollection", features=features),
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        report = build(args.directory)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({k: report[k] for k in ("candidates", "combinations", "summary")}))


if __name__ == "__main__":
    main()
