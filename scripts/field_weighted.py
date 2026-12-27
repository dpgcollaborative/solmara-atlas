"""Weighted first-mile sensitivity on the same approaches as the A3 door study.

Run before comparison_layers. Keep one walk per national sample and season.
Sample weights and actual household counts are two views of the same population.
"""

import argparse
from collections import defaultdict
from contextlib import closing
import csv
import json
from pathlib import Path

import numpy as np
from osgeo import gdal
import shapely as sh
from shapely.ops import substring

import field_walks as walks
from map_districts import shapes
from national_transport import Router
from national_walk import heights, summary

FIELDS = (
    "id season place_id district_code households residents status anchor_hospital "
    "anchor_min hospital minutes edge_id fraction via_node walk_m relief_m "
    "walk_min story_id story_hospital story_min walk_wkt"
).split()


def via(edge, fraction, cost, labels):
    """Retain the chosen endpoint using the same tie order as field_walks.join."""

    def options():
        for key, part in (("from_node", fraction), ("to_node", 1 - fraction)):
            node = edge[key]
            if node in labels:
                t, m, w, site = labels[node]
                yield (
                    (t + part * edge[cost], m + part * edge["length_m"], w, site),
                    node,
                )

    return min(options(), key=lambda option: option[0])[1]


def relief(paths, dem):
    """Diagnostic absolute elevation change, independent of the walking cost."""
    with gdal.ExceptionMgr(), gdal.Open(str(dem)) as ds:
        z = ds.ReadAsArray().astype(float)
        valid = (z != ds.GetRasterBand(1).GetNoDataValue()).astype(float)
        x, dx, _, y, _, dy = ds.GetGeoTransform()
    xy, idx = sh.get_coordinates(sh.segmentize(paths, 24), return_index=True)
    lon, lat = walks.WGS(*xy.T)
    levels = heights(z * valid, valid, [(lat - y) / dy - 0.5, (lon - x) / dx - 0.5])
    same = idx[:-1] == idx[1:]
    total = np.bincount(idx[:-1][same], weights=np.abs(np.diff(levels))[same])
    return [round(float(v), 6) if np.isfinite(v) else None for v in total]


def samples(field, national, router):
    with closing(walks.read(field / "addresses/addresses.gpkg")) as db:
        db.execute(
            "ATTACH ? AS n",
            ((national / "national.gpkg").resolve().as_uri() + "?mode=ro",),
        )
        # Fix SQLite's loop order so it indexes the small sample by address.
        # A place-first lookup would rescan every walk in town for each origin.
        rows = db.execute("""
            SELECT p.id,p.place_id,p.district_code,p.households,p.residents,
                   w.id,w.door_id,w.edge_id,w.fraction,w.geom,d.geom,g.geom
            FROM doors d
            CROSS JOIN n.residential_points p ON p.address_id=d.source_id AND d.place_id=p.place_id
            CROSS JOIN walks w ON d.id=w.door_id AND w.place_id=p.place_id
            CROSS JOIN gates g ON g.door_id=d.id
            WHERE d.residents>0 AND d.site_id IS NULL ORDER BY p.id
        """).fetchall()
        expected = {r[0] for r in db.execute("SELECT id FROM n.residential_points")}
    if (
        not expected
        or len(expected) != len(rows)
        or {r[0] for r in rows} != expected
        or len({r[6] for r in rows}) != len(rows)
    ):
        raise ValueError("Expected one occupied A3 door per residential sample")
    with closing(walks.read(field / "market/market.gpkg")) as db:
        ring = {
            key: shapes([blob])[0]
            for key, blob in db.execute(
                "SELECT id,geom FROM net_edges WHERE name='Market Square' AND kind='street'"
            )
        }
    with (field / "terraces/terraces.csv").open(newline="", encoding="utf-8") as file:
        terraces = {r["walk_id"]: r for r in csv.DictReader(file)}
    lines = {
        k: sh.transform(sh.LineString(e["coordinates"]), walks.UTM, interleaved=False)
        for k, e in router.edges.items()
    }
    if not ring or any(not g.equals_exact(lines[k], 0.001) for k, g in ring.items()):
        raise ValueError("Inconsistent market perimeter")
    paths = shapes(r[9] for r in rows)
    for vertex, column in ((0, 10), (1, 11)):
        known = shapes(r[column] for r in rows)
        if not sh.dwithin(sh.get_point(paths, vertex), known, 0.001).all():
            raise ValueError("Sample walk misses its door or gate")
    gaps = walks.gaps(paths, [lines[r[7]] for r in rows], [r[8] for r in rows])
    if not (gaps <= 0.001).all():
        raise ValueError("Sample walk misses its public edge")
    touches = sh.intersects(sh.union_all(list(ring.values())), paths)
    result = []
    for i, r in enumerate(rows):
        row = dict(
            zip(("id", "place_id", "district_code", "households", "residents"), r[:5])
        )
        walk, door, edge, f = r[5:9]
        line = paths[i]
        length = line.length
        if touches[i] and (hit := walks.first_contact(line, ring)):
            edge, f, length, _ = hit
            paths[i] = substring(line, 0, length)
        if terrace := terraces.get(walk):
            run = sh.Point(line.coords[0]).distance(sh.Point(line.coords[1]))
            if terrace["door_id"] != door or abs(run - float(terrace["run_m"])) > 0.001:
                raise ValueError(f"Incorrect terrace at {door}")
            length += float(terrace["length_m"]) - run
        leg = router.edges[edge]
        if leg["kind"] in ("ferry", "approach") or any(
            leg[s + "_walk_min"] is None for s in walks.SPEEDS
        ):
            raise ValueError(f"Invalid public pedestrian join at {door}")
        row.update(walk_m=length, edge_id=edge, fraction=f)
        result.append(row)
    for row, h, wkt in zip(
        result,
        relief(paths, national / "elevation_100m.tif"),
        sh.to_wkt(paths, rounding_precision=-1),
        strict=True,
    ):
        row.update(relief_m=h, walk_wkt=wkt)
    return result


def build(field: Path, national: Path):
    for name in ("walk.csv", "walk.json"):
        if (national / name).exists():
            raise FileExistsError(national / name)
    package = national / "national.gpkg"
    router = Router(package)
    with closing(walks.read(package)) as db:
        hospitals = [
            r[0]
            for r in db.execute(
                "SELECT id FROM services WHERE kind IN ('district-hospital','referral-hospital') ORDER BY id"
            )
        ]
        stories = dict(db.execute("SELECT origin_id,id FROM household_links"))
    origins = samples(field, national, router)
    report = dict(
        hospitals=hospitals,
        walk_crs="EPSG:32744",
        walking_kmh=walks.SPEEDS,
        vertical_min_per_m=0,
        max_leg_m=None,
        max_walk_m=None,
        max_grade_pct=None,
        method="Weighted residential sample using A3 door approaches to the public network, then mixed transport.",
        limits=[
            "Sum residential_points weights once per season. The full A3 door analysis counts the same population separately.",
            "Walks start at the door referenced by address_id. Market walks join the perimeter at first contact after the gate.",
            "Geometry is horizontal. Walking distance includes the 3D terrace spur where applicable. No separate climbing or stair penalty.",
            "Absolute elevation change samples the 100 m terrain every 24 m or less. Missing values stay unknown.",
            "Mixed travel assumes vehicles available on open roads.",
        ],
    )
    with (national / "walk.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for season, speed in walks.SPEEDS.items():
            labels, _ = router._search(hospitals, "mixed", season, ())
            cost = season + "_mixed_min"
            rows = []
            districts = defaultdict(list)
            for origin in origins:
                edge = router.edges[origin["edge_id"]]
                f = origin["fraction"]
                onward, destination = walks.join(edge, f, cost, labels)
                if onward is None:
                    raise ValueError(
                        f"Missing mixed route for {origin['id']} in {season}"
                    )
                approach = origin["walk_m"] * 0.06 / speed
                anchor = labels[router.stops[origin["place_id"]]["node_id"]]
                row = dict(
                    origin,
                    season=season,
                    status="estimated",
                    anchor_min=anchor[0],
                    anchor_hospital=anchor[3],
                    hospital=destination,
                    minutes=round(onward + approach, 7),
                    walk_min=round(approach, 7),
                    walk_m=round(origin["walk_m"], 6),
                    fraction=round(f, 12),
                    via_node=via(edge, f, cost, labels),
                )
                if story := stories.get(origin["id"]):
                    trip = labels[router.stops[story]["node_id"]]
                    row.update(
                        story_id=story, story_min=trip[0], story_hospital=trip[3]
                    )
                writer.writerow(row)
                rows.append(row)
                districts[row["district_code"]].append(row)
            report[season] = dict(
                national=summary(rows),
                districts={k: summary(v) for k, v in sorted(districts.items())},
            )
    with (national / "walk.json").open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, allow_nan=False)
        file.write("\n")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    cli.add_argument("national", type=Path)
    args = cli.parse_args()
    build(args.field, args.national)
