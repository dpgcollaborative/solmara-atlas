"""Estimate the sensitivity of hospital access to residential starting points.

    python -B scripts/national_walk.py DIRECTORY

See FIRST-MILE.md. No layers or routes in national.gpkg are modified.
"""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely as geo
from osgeo import gdal, ogr
from pyproj import Transformer
from scipy.ndimage import map_coordinates, maximum_filter
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import Delaunay

from national_transport import Router

TO_GRID = Transformer.from_crs(4326, 32744, always_xy=True)
TO_DEM = Transformer.from_crs(32744, 4326, always_xy=True)
LEG = 120
LIMIT = 3000
SPEED = {"dry": 3, "rainy": 2}


def visible(a, b, land, obstacles):
    segments = geo.linestrings(np.stack((a, b), axis=1))
    ok = geo.covers(land, segments)
    # Keep a narrow clearance even after millimetre rounding in the CSV.
    ok[obstacles.query(segments, predicate="dwithin", distance=0.25)[0]] = False
    return ok


def climb(z, length):
    """Sum absolute vertical changes. Reject any sample above 25% grade."""
    changes = np.abs(np.diff(z, axis=1))
    ok = np.all(changes <= (0.25 * length / changes.shape[1])[:, None], axis=1)
    return np.where(ok, changes.sum(axis=1), np.inf)


def heights(z, valid, coords):
    """Normalise bilinear weights near shore. Require at least half the support."""
    weight = map_coordinates(valid, coords, order=1, cval=0)
    return map_coordinates(z, coords, order=1, cval=0) / np.where(
        weight >= 0.5, weight, np.nan
    )


def shapes(db, name):
    layer = db.GetLayerByName(name)
    srid = layer.GetSpatialRef().GetAuthorityCode(None)
    if srid not in ("4326", "32744"):
        raise ValueError(f"Unexpected CRS for {name}")
    for r in layer:
        g = geo.from_wkb(bytes(r.geometry().ExportToWkb()))
        yield (
            r.items(),
            g
            if srid == "32744"
            else geo.transform(g, TO_GRID.transform, interleaved=False),
        )


class LocalTerrain:
    def __init__(self, db, folder):
        self.land = geo.union_all([g for _, g in shapes(db, "islands")])
        self.land -= geo.union_all([g for _, g in shapes(db, "lakes")])
        geo.prepare(self.land)
        self.buildings = {r["id"]: g for r, g in shapes(db, "buildings")}
        self.obstacles = geo.STRtree(
            [*self.buildings.values(), *[g for _, g in shapes(db, "water_reaches")]]
        )
        with gdal.Open(str(folder / "elevation_100m.tif")) as dem:
            self.z = dem.ReadAsArray().astype(float)
            self.valid = (self.z != dem.GetRasterBand(1).GetNoDataValue()).astype(float)
            self.z *= self.valid
            self.x, self.dx, _, self.y, _, self.dy = dem.GetGeoTransform()

    def screen(self, a, b):
        length = np.linalg.norm(a - b, axis=1)
        idx = np.flatnonzero((length <= LEG) & (length > 0))
        ok = visible(a[idx], b[idx], self.land, self.obstacles)
        idx = idx[ok]
        # Five equal intervals per leg, at most 24 m between samples.
        xy = np.linspace(a[idx], b[idx], 6)
        lon, lat = TO_DEM.transform(xy[:, :, 0], xy[:, :, 1])
        z = heights(
            self.z,
            self.valid,
            [(lat - self.y) / self.dy - 0.5, (lon - self.x) / self.dx - 0.5],
        )
        relief = climb(z.T, length[idx])
        keep = np.isfinite(relief)
        return idx[keep], length[idx[keep]], relief[keep]


def mesh(db, terrain, origins):
    """Approximate paths in open space. Never use a building interior as a shortcut."""
    pads = geo.buffer(list(terrain.buildings.values()), 0.4, join_style="mitre")
    edges = dict(zip(terrain.buildings, geo.boundary(pads)))
    doors = {
        r["id"]: geo.shortest_line(p, edges[r["building_id"]]).coords[-1]
        for r, p in shapes(db, "addresses")
    }
    starts = np.array([doors[r["address_id"]] for r in origins])
    # Fill open gaps near homes, keeping the grid independent of place order.
    cells = np.rint(starts / 75).astype(int)
    corner = cells.min(axis=0) - 7
    active = np.zeros(cells.max(axis=0) - corner + 8, dtype=bool)
    active[tuple((cells - corner).T)] = True
    grid = np.argwhere(maximum_filter(active, size=15)) + corner
    pts, ids = np.unique(
        np.vstack([starts, geo.get_coordinates(pads), grid * 75]),
        axis=0,
        return_inverse=True,
    )
    tri = Delaunay(pts)
    offsets, targets = tri.vertex_neighbor_vertices
    i = np.repeat(np.arange(len(pts)), np.diff(offsets))
    j = targets
    i, j = i[i < j], j[i < j]
    valid, length, relief = terrain.screen(pts[i], pts[j])
    return pts, ids[: len(starts)], (i[valid], j[valid], length, relief)


def joins(pts, terrain, router):
    """Candidate projections onto public, walkable graph legs."""
    keys = sorted(
        k
        for k, e in router.edges.items()
        if e["kind"] not in ("ferry", "approach")
        and e["class"] not in ("ferry", "causeway")
        and e["name"] != "Edor visiting office path"
        and any(e[s + "_walk_min"] is not None for s in SPEED)
    )
    lines = geo.transform(
        [geo.LineString(router.edges[k]["coordinates"]) for k in keys],
        TO_GRID.transform,
        interleaved=False,
    )
    points = geo.points(pts)
    i, j = geo.STRtree(lines).query(points, predicate="dwithin", distance=LEG)
    frac = geo.line_locate_point(lines[j], points[i], normalized=True)
    end = geo.get_coordinates(
        geo.line_interpolate_point(lines[j], frac, normalized=True)
    )
    valid, length, relief = terrain.screen(pts[i], end)
    return i[valid], np.asarray(keys)[j[valid]], frac[valid], end[valid], length, relief


def solve(router, hospitals, season, mesh_data, candidates):
    """Reverse search, with a virtual source priced from all road entries."""
    pts, starts, (i, j, length, relief) = mesh_data
    speed = SPEED[season]
    nodes, _ = router._search(hospitals, "mixed", season, ())
    origins, keys, fractions, ends, walks, hills = candidates
    entries = {}
    for n, (v, key, f) in enumerate(zip(origins, keys, fractions, strict=True)):
        edge = router.edges[key]
        cost = edge[season + "_mixed_min"]
        if cost is None or edge[season + "_walk_min"] is None:
            continue
        for direction, share in (("from_node", f), ("to_node", 1 - f)):
            node = edge[direction]
            if node in nodes:
                minutes, _, _, hospital = nodes[node]
                total = (
                    walks[n] * 0.06 / speed + hills[n] * 0.05 + cost * share + minutes
                )
                option = (total, hospital, key, n, node)
                if v not in entries or option < entries[v]:
                    entries[v] = option
    source = len(pts)
    costs = np.r_[
        length * 0.06 / speed + relief * 0.05, [r[0] for r in entries.values()]
    ]
    graph = csr_matrix(
        (costs, (np.r_[i, list(entries)], np.r_[j, np.full(len(entries), source)])),
        shape=(source + 1, source + 1),
    )
    times, pred = dijkstra(
        graph, directed=False, indices=source, return_predecessors=True
    )
    for start in starts:
        if not np.isfinite(times[start]):
            yield dict(status="no-link")
            continue
        path = [start]
        while pred[path[-1]] != source:
            path.append(pred[path[-1]])
        total, hospital, key, n, node = entries[path[-1]]
        points = np.vstack([pts[path], ends[n]])
        metres = np.linalg.norm(np.diff(points, axis=0), axis=1).sum()
        if metres > LIMIT:
            yield dict(status="walk-limit")
            continue
        walk_min = times[start] - total + walks[n] * 0.06 / speed + hills[n] * 0.05
        gain = (walk_min - metres * 0.06 / speed) / 0.05
        yield dict(
            status="estimated",
            hospital=hospital,
            minutes=round(float(times[start]), 8),
            edge_id=key,
            fraction=round(float(fractions[n]), 12),
            via_node=node,
            walk_m=round(float(metres), 6),
            relief_m=round(max(0.0, float(gain)), 6),
            walk_min=round(float(walk_min), 8),
            walk_wkt=geo.to_wkt(geo.LineString(points), rounding_precision=3),
        )


def summary(rows):
    known = [r for r in rows if r["status"] == "estimated"]
    missing = defaultdict(int)
    for r in rows:
        if r["status"] != "estimated":
            missing[r["status"]] += r["residents"]

    def count(test):
        return sum(r["residents"] for r in known if test(r))

    def percentile(q):
        if not known:
            return None
        by_distance = sorted(known, key=lambda r: r["walk_m"])
        cumulative = np.cumsum([r["residents"] for r in by_distance])
        index = np.searchsorted(cumulative, cumulative[-1] * q)
        return round(by_distance[index]["walk_m"], 1)

    result = dict(
        residents=sum(r["residents"] for r in rows),
        origins=len(rows),
        unknown=sum(missing.values()),
        unknown_origins=len(rows) - len(known),
        unknown_by_status=dict(missing),
        walk_p50_m=percentile(0.5),
        walk_p95_m=percentile(0.95),
        different_hospital=count(lambda r: r["anchor_hospital"] != r["hospital"]),
        slower_15=count(lambda r: r["minutes"] >= r["anchor_min"] + 15),
        faster_15=count(lambda r: r["minutes"] <= r["anchor_min"] - 15),
    )
    for threshold in (30, 60, 120):
        result[f"within{threshold}"] = dict(
            anchor_min=count(lambda r: r["anchor_min"] <= threshold),
            minutes=count(lambda r: r["minutes"] <= threshold),
            lost=count(lambda r: r["anchor_min"] <= threshold < r["minutes"]),
            gained=count(lambda r: r["minutes"] <= threshold < r["anchor_min"]),
        )
    return result


def build(folder):
    package = folder / "national.gpkg"
    router = Router(package)
    with ogr.Open(str(package)) as db:
        hospitals = sorted(
            r["id"]
            for r in db.GetLayerByName("services")
            if r["kind"] in {"district-hospital", "referral-hospital"}
        )
        stories = {
            r["origin_id"]: r["id"] for r in db.GetLayerByName("household_links")
        }
        origins = sorted(
            (r.items() for r in db.GetLayerByName("residential_points")),
            key=lambda r: r["id"],
        )
        terrain = LocalTerrain(db, folder)
        mesh_data = mesh(db, terrain, origins)
        candidates = joins(mesh_data[0], terrain, router)
    report = dict(
        hospitals=hospitals,
        walk_crs="EPSG:32744",
        max_leg_m=LEG,
        max_walk_m=LIMIT,
        walking_kmh=SPEED,
        vertical_min_per_m=0.05,
        max_grade_pct=25,
        method="Door to public segment over screened open space, then mixed transport.",
        limits=[
            "Assumes open ground is passable, including fields and yards.",
            "100 m heights cannot resolve local steps or narrow gullies.",
            "Unknowns are omitted from both sides of each paired comparison.",
            "Mixed travel assumes vehicles available on open roads.",
        ],
    )
    fields = (
        "id",
        "season",
        "place_id",
        "district_code",
        "households",
        "residents",
        "status",
        "anchor_hospital",
        "anchor_min",
        "hospital",
        "minutes",
        "edge_id",
        "fraction",
        "via_node",
        "walk_m",
        "relief_m",
        "walk_min",
        "story_id",
        "story_hospital",
        "story_min",
        "walk_wkt",
    )
    with (folder / "walk.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for season in SPEED:
            targets = router.targets(hospitals, season=season)
            rows = []
            districts = defaultdict(list)
            for origin, journey in zip(
                origins,
                solve(router, hospitals, season, mesh_data, candidates),
                strict=True,
            ):
                row = {
                    k: origin[k]
                    for k in (
                        "id",
                        "place_id",
                        "district_code",
                        "households",
                        "residents",
                    )
                }
                t, _, _, hospital = targets[row["place_id"]]
                row.update(
                    journey, season=season, anchor_min=t, anchor_hospital=hospital
                )
                if story := stories.get(row["id"]):
                    t, _, _, hospital = targets[story]
                    row.update(story_id=story, story_min=t, story_hospital=hospital)
                writer.writerow(row)
                rows.append(row)
                districts[row["district_code"]].append(row)
            report[season] = dict(
                national=summary(rows),
                districts={k: summary(v) for k, v in sorted(districts.items())},
            )
            print(season, report[season]["national"])
    (folder / "walk.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    gdal.UseExceptions()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    build(parser.parse_args().directory)
