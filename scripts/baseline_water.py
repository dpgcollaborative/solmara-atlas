"""Screen G2 tank footprints and compare full surfaces with occupied A4 ground."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import gzip
from io import TextIOWrapper
import json
from pathlib import Path
import sqlite3

import numpy as np
from osgeo import gdal
import shapely as sh

from baseline_water_sites import Grid, sites
from map_districts import shapes
from place_setting import WGS
from population_households import G2, open_db, write_csv, write_json
from population_verify import digest
from reconcile_population import check_source


def gap(ground, full):
    """Metres above an ideal full surface. Keep unknown elevations distinct."""
    return None if ground is None else round(ground - full, 6)


def measure(place, n, homes, ground, grid):
    counts = Counter(in_scope=n, households=homes, doors=1, unknown=0)
    if ground is None:
        counts["unknown"] = n
    elif grid is None or abs(grid - ground) > 0.050001:
        raise ValueError(f"Unexpected A4 ground at {place['place_id']}")
    offsets = []
    for case in ("zone", "source"):
        surface = place[case + "_full_m"]
        diff = gap(ground, surface)
        offsets.append(diff)
        above = diff is not None and diff > 0
        counts[case + "_above"] = n if above else 0
        counts[case + "_above_homes"] = homes if above else 0
        counts[case + "_above_10m"] = n if diff is not None and diff > 10 else 0
        counts[case + "_under_10m_head"] = n if diff is not None and diff > -10 else 0
        counts[case + "_under_15m_head"] = n if diff is not None and diff > -15 else 0
        counts[case + "_above_grid"] = n if grid is not None and grid > surface else 0
    return counts, offsets


def gravity(out, atlas, register, tanks, terrain):
    highest = defaultdict(float)
    for tank in tanks.values():
        key = tank["source_id"]
        highest[key] = max(highest[key], tank["tank_base_m"] + 8)
    places = {}
    for p in atlas.execute("""
        SELECT w.place_id,p.name,w.zone_id,w.source_id,w.residents,w.min_pressure_m
        FROM water_pressure w JOIN places p USING(place_id)
        WHERE w.scenario='adjusted' ORDER BY w.place_id"""):
        pid, name, zone, source, residents, pressure = p
        if tanks[zone]["source_id"] != source or pid in places:
            raise ValueError("Ambiguous outlet assignment")
        places[pid] = dict(
            place_id=pid,
            name=name,
            source_id=source,
            zone_id=zone,
            residents=residents,
            outlet_min_m=pressure,
            zone_full_m=round(tanks[zone]["tank_base_m"] + 8, 6),
            source_full_m=round(highest[source], 6),
        )
    if {r["zone_id"] for r in places.values()} != tanks.keys():
        raise ValueError("Unmatched tank")
    by_place = defaultdict(Counter)
    with (
        gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0) as zipped,
        TextIOWrapper(zipped, encoding="utf-8", newline="") as stream,
    ):
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            "door_id building_id place_id source_id zone_id households residents ground_m grid_m zone_gap_m source_gap_m".split()
        )
        rows = register.execute("""
            SELECT d.id,d.building_id,d.place_id,d.households,d.residents,d.elevation_m,b.geom
            FROM doors d JOIN structures b ON b.id=d.building_id AND b.place_id=d.place_id
            WHERE d.residents>0 ORDER BY d.fid""")
        while batch := rows.fetchmany(8192):
            subset = [r for r in batch if r[2] in places]
            if not subset:
                continue
            centres = sh.centroid(shapes(r[-1] for r in subset))
            coords = WGS(sh.get_x(centres), sh.get_y(centres))
            for row, raw in zip(subset, terrain.sample(*coords), strict=True):
                door, bid, pid, homes, n, ground, _ = row
                p = places[pid]
                grid = float(raw) if np.isfinite(raw) else None
                counts, offsets = measure(p, n, homes, ground, grid)
                by_place[pid].update(counts)
                writer.writerow(
                    [
                        door,
                        bid,
                        pid,
                        p["source_id"],
                        p["zone_id"],
                        homes,
                        n,
                        ground,
                        grid,
                        *offsets,
                    ]
                )
    sources = defaultdict(Counter)
    total = Counter()
    for pid, p in places.items():
        counts = by_place[pid]
        if counts["in_scope"] != p["residents"]:
            raise ValueError(f"Unmatched A4 residents at {pid}")
        sources[p["source_id"]].update(counts)
        total.update(counts)
        p.update(counts)
    source_rows = [
        dict(
            source_id=s,
            source_name=places[s]["name"],
            source_full_m=round(highest[s], 6),
            **c,
        )
        for s, c in sorted(sources.items())
    ]
    return list(places.values()), source_rows, dict(total)


def build(data, folder):
    out = folder / "water"
    if out.exists():
        raise FileExistsError(out)
    ref = data / "reference"
    check_source(
        ref,
        G2,
        (
            "solmara.gpkg",
            "addresses/addresses.gpkg",
            "basemaps/elevation_100m.tif",
            "studies/water/audit.json",
            "studies/water/adjusted.inp",
        ),
    )
    inputs = json.loads((ref / "studies/water/audit.json").read_text())["inputs"]
    paths = [
        ref / "basemaps/elevation_100m.tif",
        data / "national/water_100m.tif",
        data / "national/slope_100m.tif",
    ]
    for path in paths:
        if digest(path) != inputs[path.name]:
            raise ValueError(f"Unexpected water study grid {path.name}")
    gdal.UseExceptions()
    terrain = Grid(paths)
    with (
        closing(open_db(ref / "solmara.gpkg")) as atlas,
        closing(open_db(ref / "addresses/addresses.gpkg")) as register,
    ):
        atlas.row_factory = sqlite3.Row
        tanks = {
            r["zone_id"]: dict(r)
            for r in atlas.execute("SELECT * FROM water_tanks ORDER BY zone_id")
        }
        model = (
            (ref / "studies/water/adjusted.inp")
            .read_text()
            .split("[TANKS]")[1]
            .split("[")[0]
        )
        if {line.split()[0] for line in model.strip().splitlines()} != {
            "T" + z for z in tanks
        }:
            raise ValueError("Adjusted water model and G2 tanks disagree")
        for line in model.strip().splitlines():
            node, base, _, low, high, width, _ = line.split()
            tank = tanks[node[1:]]
            if (float(base), float(low), float(high)) != (
                tank["tank_base_m"],
                0,
                8,
            ) or abs(float(width) ** 2 * np.pi * 2 - tank["capacity_m3"]) > 0.001:
                raise ValueError(f"Unexpected tank dimensions {node}")
        out.mkdir()
        with (out / "doors.csv.gz").open("xb") as f:
            places, sources, total = gravity(f, atlas, register, tanks, terrain)
        write_csv(out / "places.csv", places)
        write_csv(out / "sources.csv", sources)
        siting = sites(out, atlas, register, tanks, terrain)
        scope = {
            k: dict(places=n, residents=m)
            for k, n, m in atlas.execute(
                "SELECT water,count(*),sum(residents) FROM current_places GROUP BY water"
            )
        }
        summary = dict(
            reference="2026.8-G2",
            addresses="2026.8-A4",
            manifest=G2,
            scope=scope,
            outlets=len(places),
            outlets_min_15m=sum(p["outlet_min_m"] >= 15 for p in places),
            sources=len(sources),
            residents=total,
            siting=siting,
            above_places={
                case: sum(p[case + "_above"] > 0 for p in places)
                for case in ("zone", "source")
            },
            interpretation="Positive gaps put modelled building ground above full tank water. The source maximum ignores zone connections. Neither comparison estimates household pressure. Candidates retain static grades and storage only.",
        )
        write_json(out / "summary.json", summary)
        return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.data, args.folder), indent=2))
