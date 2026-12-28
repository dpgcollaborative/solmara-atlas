"""Undated cyclone rainfall sensitivities for the national Solmara model.

Run with the QGIS Python environment from NATIONAL.md. Supply an existing
directory. Results go in a new storms/ subdirectory, leaving the atlas intact.
"""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

import numpy as np
from osgeo import ogr

from national_services import CLASSES, points, summarize
from national_transport import Router
import storm_runoff as storm

DATA = storm.BASE.parent
CURRENT = DATA / "current"
STUDY = DATA / "studies/runoff"
INCREASES = (0, 7, 14, 28)
FLAGS = ("all", "central", "upper", "none")
SOILS = ("drained", "cyclone")


def scenario(base, pct):
    return f"{base}_p{pct:02d}" if pct else base


def location(point):
    lon, lat = point["xy"]
    return dict(lon=lon, lat=lat)


def hydrology(places, out):
    """Use the archived cover and the same grid, loss and routing as RUNOFF.md."""
    reference = storm.read(storm.BASE / "elevation_100m.tif")
    height, transform, _ = reference
    active = height > 0

    def grid(path):
        return storm.aligned(storm.read(path), reference)[0]

    cover = grid(STUDY / "cover.tif")
    area = grid(storm.BASE / "contributing_area_100m.tif").ravel()
    direction = grid(storm.BASE / "flow_direction_100m.tif").ravel()
    if not np.array_equal(cover > 0, active) or not np.array_equal(
        area > 0, active.ravel()
    ):
        raise ValueError("Inconsistent storm grid masks")
    cover = np.where(active, cover, 0)
    live = np.flatnonzero(active)
    w = height.shape[1]
    steps = np.array([0, 1, w + 1, w, w - 1, -1, -w - 1, -w, -w + 1])
    dest = np.full(height.size, -1)
    dest[live] = live + steps[direction[live]]
    weights = storm.exposure(height)
    weights = np.where(active, weights / weights[active].mean(), 0)
    cells = np.rint(
        storm.centers(transform, [p["xy"] for p in places.values()])
    ).astype(int)
    rows, events, flows = [], {}, {}
    for pct in INCREASES:
        for origin in SOILS:
            baseline, soil = storm.EVENTS[origin]
            mean = baseline * (100 + pct) / 100
            case = scenario(origin, pct)
            rain = mean * weights
            excess = storm.runoff(rain, np.array(storm.INITIAL[soil])[cover])
            # Match the field study's storage precision before accumulation.
            rain, excess = rain.astype("f4"), excess.astype("f4")
            # A millimetre over a nominal hectare contributes ten cubic metres.
            flow = storm.route(excess * 10, area, dest)
            rain_m3 = float(rain.sum(dtype=float)) * 10
            excess_m3 = float(excess.sum(dtype=float)) * 10
            outflow_m3 = float(flow[area <= 0].sum())
            if not (
                0 <= excess_m3 <= rain_m3
                and np.isclose(outflow_m3, excess_m3, rtol=1e-6)
            ):
                raise ValueError(f"Unbalanced storm {case}")
            flows[case] = flow
            events[case] = dict(
                scenario=case,
                baseline=origin,
                soil=soil,
                increase_pct=pct,
                mean_rain_mm=mean,
                rain_m3=round(rain_m3, 2),
                loss_m3=round(rain_m3 - excess_m3, 2),
                excess_m3=round(excess_m3, 2),
                outflow_m3=round(outflow_m3, 2),
                coefficient=round(excess_m3 / rain_m3, 4),
            )
            for (key, place), (i, j) in zip(places.items(), cells.T, strict=True):
                rows.append(
                    dict(
                        scenario=case,
                        place_id=key,
                        **location(place),
                        soil=soil,
                        increase_pct=pct,
                        cover=int(cover[i, j]),
                        rain_mm=round(float(rain[i, j]), 2),
                        excess_mm=round(float(excess[i, j]), 2),
                    )
                )
    storm.records(out / "places.csv", rows)
    # sections() computes and flags before rounding, using the original geometry.
    storm.sections(storm.BASE, out, flows)
    return events, len(live)


def inspections(rows):
    """Reapply the two existing inspection policies at one rainfall level."""
    flags = {s: {} for s in SOILS}
    for row in rows:
        key, flag = row["crossing_id"], row["flag"]
        base = row["scenario"].split("_")[0]
        if base not in flags or key in flags[base] or flag not in FLAGS:
            raise ValueError(f"Invalid crossing record for {key}")
        flags[base][key] = flag
    if not flags["drained"] or flags["drained"].keys() != flags["cyclone"].keys():
        raise ValueError("Incomplete crossing comparison")
    expanded = sorted(k for k, f in flags["cyclone"].items() if f == "all")
    return dict(
        combined=[k for k in expanded if flags["drained"][k] == "all"],
        expanded=expanded,
    )


def crossings(out, sites, events):
    path = out / "crossings.csv"
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assessed = {key for key, site in sites.items() if site["kind"] != "causeway"}
    counts = {name: Counter() for name in events}
    grouped = {pct: [] for pct in INCREASES}
    for row in rows:
        name, key = row["scenario"], row["crossing_id"]
        event = events[name]
        row.update(
            **location(sites[key]),
            soil=event["soil"],
            increase_pct=event["increase_pct"],
        )
        counts[name][row["flag"]] += 1
        grouped[event["increase_pct"]].append(row)
    for name, count in counts.items():
        events[name].update({f"flags_{f}": count[f] for f in FLAGS})
    for group in grouped.values():
        if {r["crossing_id"] for r in group} != assessed:
            raise ValueError("Inconsistent set of assessed crossings")
    storm.records(path, rows)
    return {pct: inspections(group) for pct, group in grouped.items()}


def hospital(out, package, places, hospitals, plans):
    """Hold both ferry pauses fixed. Compare each policy with itself at 130 mm."""
    router = Router(package)
    rows, report, baseline = [], {}, {}
    for pct, policies in plans.items():
        for policy, keys in policies.items():
            case = scenario(policy, pct)
            paused = sorted([*keys, "FR-01", "FR-02"])
            trips = router.targets(
                hospitals, mode="mixed", season="rainy", closed=paused
            )
            if pct == 0:
                baseline[policy] = set(trips)
            group = []
            for key, place in places.items():
                minutes, metres, wait, site = trips.get(key, (None,) * 4)
                group.append(
                    dict(
                        scenario=case,
                        policy=policy,
                        increase_pct=pct,
                        place_id=key,
                        **location(place),
                        residents=place["residents"],
                        service_id=site,
                        minutes=minutes,
                        metres=metres,
                        wait_min=wait,
                        status="reachable" if site else "unreachable",
                        newly_unreachable=int(
                            key in baseline[policy] and key not in trips
                        ),
                    )
                )
            report[case] = dict(
                policy=policy,
                increase_pct=pct,
                crossings=len(keys),
                paused=paused,
                newly_unreachable=sum(
                    r["residents"] for r in group if r["newly_unreachable"]
                ),
                **summarize(group),
            )
            rows.extend(group)
    storm.records(out / "hospital.csv", rows)
    return report


def build(folder: Path):
    out = folder / "storms"
    out.mkdir()
    package = CURRENT / "solmara.gpkg"
    with ogr.Open(str(package)) as db:
        places = points(db, "places", "place_id")
        sites = points(db, "net_crossings", "id")
        hospitals = [
            r["id"]
            for r in db.GetLayerByName("services")
            if r["kind"] in CLASSES["hospital"]
        ]
    events, active = hydrology(places, out)
    plans = crossings(out, sites, events)
    access = hospital(out, package, places, hospitals, plans)
    current = json.loads((CURRENT / "summary.json").read_text())
    study = json.loads((STUDY / "audit.json").read_text())
    for origin in SOILS:
        if any(
            events[origin][k] != study["events"][origin][k]
            for k in ("rain_m3", "outflow_m3", "coefficient")
        ) or any(
            events[origin]["flags_" + f] != current["crossings"][origin][f]
            for f in FLAGS
        ):
            raise ValueError(f"Storm baseline differs from atlas for {origin}")
    for policy in plans[0]:
        if access[policy]["paused"] != current["restrictions"][policy] or any(
            access[policy][k] != v
            for k, v in current["operational_access"][policy]["hospital"].items()
        ):
            raise ValueError(f"Hospital baseline differs from atlas for {policy}")
    report = dict(
        active_cells=active,
        duration_hours=24,
        nominal_cell_m2=10000,
        coordinates="EPSG:4326",
        interpretation=[
            "Undated sensitivities of the same synthetic 24-hour storm. Duration and terrain exposure stay fixed.",
            "The 7% and 28% cases halve and double the 14% stress. These are not projections or return periods.",
            "Rain less direct runoff is event loss. Neither groundwater recharge nor lake storage is modelled.",
            "Each crossing has one mutually exclusive flag. The two causeways lack channel sections.",
            "Combined pauses crossings flagged all on both soils. Expanded uses soil C alone. Neither implies damage.",
            "Both policies also pause both ferries. Rainy mixed-mode trips start at place points, with no capacity limit.",
            "Newly unreachable compares with the same inspection policy at 130 mm. Count residents once per scenario.",
        ],
        evidence=[
            dict(
                url="https://repository.library.noaa.gov/view/noaa/29916",
                scope="Global median increase of 14% in near-storm cyclone rain rates at 2°C warming.",
            ),
            dict(
                url="https://www.mdpi.com/2073-4433/12/2/232",
                scope="Bejisa-like simulations near Réunion under RCP8.5 give a 28.6% increase in the 90th percentile rain rate. Neither statistic estimates national daily totals.",
            ),
        ],
        events=events,
        hospital=access,
    )
    storm.records(out / "events.csv", list(events.values()))
    (out / "summary.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder)
