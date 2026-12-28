"""Hospital availability and travel assumptions on the sealed P2 and G2 editions."""

import argparse
from copy import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from baseline_hospital_storm import compare
from care_access import bed_capacity, maximum_served
from infrastructure_routes import Homes
import population_households as ph
from reconcile_capacity import choices, durations, hospitals
from reconcile_population import check_source
from reconcile_verify import keyed
from baseline_sources import P2

EASTMERE = "HF-187"
DELAYS = ((0, 0), (0, 15), (15, 0), (15, 15))


def walk_network(network):
    """Replace only vehicle times. Keep sailings, waits and terminal access."""
    graph = copy(network)
    graph.edges = {
        k: (e | {"rainy_mixed_min": e["rainy_walk_min"]} if e["rainy_vehicle"] else e)
        for k, e in network.edges.items()
    }
    return graph


def alternatives(mixed, walk, pickup, penalty):
    # The walk alternative also protects every already car-free trip from a pickup fee.
    return np.minimum(mixed + pickup, walk) + penalty


def evaluate(case, sites, times, home, groups):
    """Compress equivalent choices before solving the exact integral allocation."""
    ids = [s["site_id"] for s in sites]
    limits = [bed_capacity(s["beds"]) for s in sites]
    options = list(choices(times, home.people, sites))
    groups.extend(dict(scenario=case, **row) for row in options)
    matrix = np.array(
        [
            [0 if k in row["site_ids"].split("|") else np.inf for k in ids]
            for row in options
        ]
    )
    demand = [row["residents"] for row in options]
    maximum = maximum_served(matrix, demand, limits) if demand else 0
    eligible = times.min(axis=1) <= 60
    reach = int(home.people[eligible].sum())
    if reach != sum(demand) or maximum > min(reach, sum(limits)):
        raise ValueError(f"Allocation mismatch at {case}")
    return dict(
        scenario=case,
        active_sites="|".join(ids),
        hospitals=len(ids),
        beds=sum(s["beds"] for s in sites),
        capacity=sum(limits),
        within60=reach,
        maximum_served=maximum,
        unused=sum(limits) - maximum,
        unallocated=reach - maximum,
    ), eligible


def rainy(home, rosters, p2):
    controls = keyed(p2 / "capacity/national.csv", ["season", "case"])
    origins = keyed(p2 / "capacity/places.csv", ["season", "case", "place_id"])
    sites = rosters["all"]
    mixed = durations(home, sites, "rainy", "official")
    foot = copy(home)
    foot.network = walk_network(home.network)
    walk = durations(foot, sites, "rainy", "official")
    if np.any(walk + 1e-8 < mixed):
        raise ValueError("Walking option faster than unconstrained travel")
    sizes = np.bincount(home.group, weights=home.people).astype(int)
    totals, places, groups, proxies = [], [], [], []
    for roster, selected in rosters.items():
        active = [s in selected for s in sites]
        delays = DELAYS + (((5, 0),) if roster == "all" else ())
        for pickup, proxy in delays:
            case = f"{roster}_pickup{pickup}_proxy{proxy}"
            penalties = [proxy if s["position"] == "centre" else 0 for s in sites]
            times = alternatives(mixed, walk, pickup, penalties)[:, active]
            result, eligible = evaluate(case, selected, times, home, groups)
            totals.append(
                dict(**result, roster=roster, pickup_min=pickup, proxy_min=proxy)
            )
            counts = np.bincount(home.group, weights=home.people * eligible).astype(int)
            pinned = roster == "all" and pickup == 0
            key = ("rainy", "plus15" if proxy else "official")
            if pinned and any(
                int(controls[key][k]) != result[k]
                for k in ("within60", "beds", "capacity", "maximum_served")
            ):
                raise ValueError(f"P2 access changed at {case}")
            for pid, n, within in zip(
                home.place_ids.tolist(), sizes, counts, strict=True
            ):
                if pinned and int(origins[(*key, pid)]["within60"]) != within:
                    raise ValueError(f"P2 reach changed at {pid} in {case}")
                places.append(
                    dict(
                        scenario=case,
                        place_id=pid,
                        residents=int(n),
                        within60=int(within),
                    )
                )
    # Remove the proxy allowance at one distinct endpoint at a time, keeping pickup.
    base = next(r for r in totals if r["scenario"] == "all_pickup15_proxy15")
    for stop in sorted({s["stop_id"] for s in sites if s["position"] == "centre"}):
        case = f"restore_{stop}"
        penalties = [
            15 if s["position"] == "centre" and s["stop_id"] != stop else 0
            for s in sites
        ]
        times = alternatives(mixed, walk, 15, penalties)
        outcome, _ = evaluate(case, sites, times, home, groups)
        proxies.append(
            dict(
                **outcome,
                stop_id=stop,
                site_ids="|".join(s["site_id"] for s in sites if s["stop_id"] == stop),
                reach_gain=outcome["within60"] - base["within60"],
                capacity_gain=outcome["maximum_served"] - base["maximum_served"],
            )
        )
    proxies.sort(key=lambda r: (-r["capacity_gain"], -r["reach_gain"], r["stop_id"]))
    return dict(access=totals, access_places=places, choices=groups, proxies=proxies)


def build(data: Path, folder: Path):
    folder = folder.resolve()
    out = folder / "hospital"
    if any((p / "SHA256SUMS").exists() for p in (folder, *folder.parents)):
        raise ValueError("Use an unsealed folder")
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    ref, p2 = data / "reference", data / "reconciled"
    check_source(
        ref,
        ph.G2,
        [
            "solmara.gpkg",
            "walks/effective.csv.gz",
            "climate/storms/crossings.csv",
            "climate/storms/hospital.csv",
        ],
    )
    check_source(
        p2,
        P2,
        [
            "registers/health/facilities.csv",
            "registers/health/infrastructure.csv",
            "directory/sites.csv",
            "capacity/national.csv",
            "capacity/places.csv",
            "population/places.csv",
        ],
    )
    sites = hospitals(p2 / "registers", p2 / "directory")
    rosters = dict(
        five=[s for s in sites if s["position"] == "entrance"],
        all=sites,
        no_eastmere=[s for s in sites if s["site_id"] != EASTMERE],
    )
    home = Homes(ref)
    residents = {
        r["place_id"]: int(r["residents"])
        for r in ph.read_csv(p2 / "population/places.csv")
    }
    if (
        len(home.ids) != len(home.index)
        or len(home.ids) != 251817
        or len(residents) != 415
        or residents
        != dict(
            zip(
                home.place_ids,
                np.bincount(home.group, weights=home.people),
                strict=True,
            )
        )
    ):
        raise ValueError("P2 settlement weights differ from G2 door totals")
    tables = rainy(home, rosters, p2)
    tables.update(compare(ref / "climate/storms", home.network, residents, rosters))
    summary = dict(
        geography="2026.8-G2",
        population="2026.8-P2",
        g2_manifest=ph.G2,
        p2_manifest=P2,
        doors=len(home.ids),
        residents=sum(residents.values()),
        rosters={k: [s["site_id"] for s in v] for k, v in rosters.items()},
        storm_runs=len(tables["storms"]),
        access=tables["access"],
        proxies=tables["proxies"],
        assumptions=dict(
            season="rainy",
            threshold_min=60,
            resident_equivalents_per_bed=bed_capacity(1),
            storm_origin="public settlement stop",
            storm_ferries="suspended",
            access_origin="occupied entrance",
            access_ferries="G2 mixed costs",
        ),
    )
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as work:
        stage = Path(work) / "hospital"
        stage.mkdir()
        for name, rows in tables.items():
            ph.write_csv(stage / f"{name}.csv", rows)
        ph.write_json(stage / "summary.json", summary)
        stage.rename(out)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument(
        "--data", type=Path, default=Path(__file__).resolve().parents[1] / "data"
    )
    args = cli.parse_args()
    print(json.dumps(build(args.data, args.folder), indent=2))
