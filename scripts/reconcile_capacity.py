"""Compare G2 hospital journeys with a fictional P2 workload allowance."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from care_access import allocate, bed_capacity, maximum_served
from infrastructure_access import tally
from infrastructure_routes import Homes, Search, Target
import population_households as ph
from reconcile_civil import index
from reconcile_population import VERSION, check_source
from reconcile_verify import keyed


def hospitals(data, directory):
    """Keep each published hospital's beds, including both sites at ST-0649."""
    equipment = index(ph.read_csv(data / "health/infrastructure.csv"), "facilityId")
    published = index(
        (
            r
            for r in ph.read_csv(data / "health/facilities.csv")
            if r["level"].endswith("-hospital")
        ),
        "id",
    )
    sites = index(
        (
            r
            for r in ph.read_csv(directory / "sites.csv")
            if r["service"] == "hospitals"
        ),
        "site_id",
    )
    if sites.keys() != published.keys() or len(sites) != 14:
        raise ValueError("Expected all 14 published hospitals")
    records = []
    for key, row in sorted(sites.items()):
        beds = int(row["beds"])
        if beds <= 0 or beds != int(equipment[key]["beds"]):
            raise ValueError(f"Hospital beds differ at {key}")
        place = published[key]["settlementId"]
        stop = key if row["door_id"] else place
        position = "entrance" if row["door_id"] else "centre"
        if (row["place_id"], row["stop_id"], row["position"]) != (
            place,
            stop,
            position,
        ):
            raise ValueError(f"Incorrect hospital location at {key}")
        records.append(
            dict(
                site_id=key,
                stop_id=stop,
                position=position,
                door_id=row["door_id"],
                beds=beds,
            )
        )
    if (
        sum(r["beds"] for r in records),
        len({r["stop_id"] for r in records}),
        sum(r["position"] == "entrance" for r in records),
    ) != (890, 13, 5):
        raise ValueError("Unexpected P2 hospital inventory or travel stops")
    return records


def durations(home, sites, season, case):
    """One reverse search per distinct stop, including any proxy delay."""
    arrivals = {}
    for s in sites:
        stop = s["stop_id"]
        if stop in arrivals:
            continue
        extra = 15 if case == "plus15" and s["position"] == "centre" else 0
        target = Target(
            s["site_id"], stop=stop, door=s["door_id"], dry=extra, rainy=extra
        )
        arrivals[stop], _ = Search(home.network, [target], season).all(home)
    # Equal travel times do not collapse the two hospitals' separate limits.
    return np.column_stack([arrivals[s["stop_id"]] for s in sites])


def workload(times, weights, beds):
    """Use the original annual workload exercise on a new matrix of journeys."""
    limits = [bed_capacity(n) for n in beds]
    flows = allocate(times, weights, limits)
    served = int(flows.sum())
    maximum = maximum_served(times, weights, limits)
    if (
        not served
        <= maximum
        <= min(sum(limits), weights[(times <= 60).any(axis=1)].sum())
    ):
        raise ValueError("Invalid allocation bound")
    results = dict(
        beds=sum(beds),
        capacity=sum(limits),
        served=served,
        maximum_served=maximum,
        allocation_gap=maximum - served,
    )
    for rate in (85, 130):
        capacity = [n * 100 // rate for n in limits]
        results[f"served{rate}"] = int(allocate(times, weights, capacity).sum())
    return results, flows


def choices(times, weights, sites):
    """Export only eligible resident groups, so the exact bound can be audited."""
    masks = (times <= 60) @ (1 << np.arange(len(sites)))
    codes, groups = np.unique(masks, return_inverse=True)
    totals = np.bincount(groups.ravel(), weights=weights)
    for code, count in zip(codes, totals, strict=True):
        if code:
            options = [s["site_id"] for j, s in enumerate(sites) if code & (1 << j)]
            yield dict(site_ids="|".join(options), residents=int(count))


def controls(directory):
    national = [
        r
        for r in ph.read_csv(directory / "access/national.csv")
        if r["service"] == "hospitals"
    ]
    records = keyed(
        directory / "access/places.csv", ("service", "season", "case", "place_id")
    )
    places = {
        (season, case, pid): (int(r["residents"]), int(r["within60"]))
        for (service, season, case, pid), r in records.items()
        if service == "hospitals"
    }
    if len(national) != 4 or len(places) != 4 * 415:
        raise ValueError("Incomplete hospital access controls")
    return national, places


def calculate(directory, home, sites):
    results, places, hospitals_out, groups = [], [], [], []
    baseline, place_controls = controls(directory)
    # The older allocation breaks equal times by origin ID then site ID.
    # The G2 router initially groups homes by edge, so restore door ID order.
    order = np.argsort(home.ids)
    weights = home.people[order]
    ids = [s["site_id"] for s in sites]
    proxy = np.array([s["position"] == "centre" for s in sites])
    for season in ("dry", "rainy"):
        for case in ("official", "plus15"):
            keys = dict(season=season, case=case)
            times = durations(home, sites, season, case)
            best = times.argmin(axis=1)
            nearest = times.min(axis=1)
            national, origins, _ = tally(
                home, nearest, best, ids, dict(service="hospitals", **keys)
            )
            national.update(
                distinct_stops=len({s["stop_id"] for s in sites}),
                proxy_residents=int(
                    home.people[proxy[best] & np.isfinite(nearest)].sum()
                ),
            )
            if {k: str(v) for k, v in national.items()} not in baseline:
                raise ValueError(
                    f"Directory reach differs for {season} {case}: {national}"
                )
            times = times[order]
            metrics, flows = workload(times, weights, [s["beds"] for s in sites])
            results.append(
                national
                | metrics
                | dict(unmet=national["within60"] - metrics["served"])
            )
            groups.extend(keys | row for row in choices(times, weights, sites))
            counts = np.bincount(home.group[order], weights=flows.sum(axis=1))
            for origin, n in zip(origins, counts, strict=True):
                pid, within = origin["place_id"], origin["within60"]
                if (
                    place_controls.pop((season, case, pid), None)
                    != (origin["residents"], within)
                    or n > within
                ):
                    raise ValueError(f"Inconsistent hospital access at {pid}")
                places.append(
                    dict(
                        **keys,
                        place_id=pid,
                        residents=origin["residents"],
                        within60=within,
                        served=int(n),
                        unmet=within - int(n),
                    )
                )
            for s, n in zip(sites, flows.sum(axis=0), strict=True):
                limit = bed_capacity(s["beds"])
                hospitals_out.append(
                    dict(
                        **keys,
                        **s,
                        capacity=limit,
                        served=int(n),
                        unused=limit - int(n),
                    )
                )
    return dict(
        national=results, places=places, hospitals=hospitals_out, choices=groups
    )


def build(data: Path, folder: Path):
    folder = folder.resolve(strict=True)
    if any((p / "SHA256SUMS").exists() for p in (folder, *folder.parents)):
        raise ValueError("Use an unsealed P2 stage")
    out = folder / "capacity"
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    directory = folder / "directory"
    population = json.loads((folder / "population/summary.json").read_text())
    services = json.loads((directory / "summary.json").read_text())
    if (
        population["edition"],
        population["reference_sha256"],
        services["g2_manifest"],
    ) != (VERSION, ph.G2, ph.G2):
        raise ValueError("Expected P2 on G2")
    reference = data / "reference"
    check_source(reference, ph.G2, ["solmara.gpkg", "walks/effective.csv.gz"])
    sites = hospitals(data, directory)
    home = Homes(reference)
    if (
        len(home.index) != len(home.ids)
        or len(home.ids) != 251817
        or home.people.sum() != population["residents"]
    ):
        raise ValueError("G2 occupied entrances and P2 residents differ")
    tables = calculate(directory, home, sites)
    summary = dict(
        edition=VERSION,
        g2_manifest=ph.G2,
        doors=len(home.ids),
        hospitals=len(sites),
        distinct_stops=len({s["stop_id"] for s in sites}),
        engine="G2 mixed graph from occupied A4 entrances, including ferry waits",
        assumptions=dict(
            minutes=60,
            days_per_stay=5,
            occupancy_percent=70,
            admissions_per_thousand=100,
            sensitivity=[85, 130],
            proxy_minutes=dict(official=0, plus15=15),
        ),
        unit="Annual resident equivalents, fictional workload exercise only",
        results=tables["national"],
    )
    with TemporaryDirectory(dir=folder) as work:
        temp = Path(work) / "capacity"
        temp.mkdir()
        for name, rows in tables.items():
            ph.write_csv(temp / (name + ".csv"), rows)
        ph.write_json(temp / "summary.json", summary)
        temp.rename(out)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument(
        "--data", type=Path, default=Path(__file__).resolve().parents[1] / "data"
    )
    args = cli.parse_args()
    print(json.dumps(build(args.data, args.folder), indent=2))
