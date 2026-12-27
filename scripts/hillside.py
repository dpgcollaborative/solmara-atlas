"""Fit two level terraces to a sloping house while preserving the public approach.

All distances in metres, EPSG:32744. The door level stays fixed and the second
platform follows an existing wall direction. These fictional dimensions test
spatial plausibility, not structural design, headroom or building regulations.
"""

from contextlib import closing
import csv
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr
import shapely as sh
from shapely.ops import split

import national_catalog as nc
from map_districts import shapes
from place_setting import grid
from site_terraces import ground, package, write_layer, cells

ROOT = Path(__file__).resolve().parents[1]
FIELD = ROOT / "data/field"
VERSION = "2026.8-S1"
BASE = "31de66d7fefdabed99630cf9ca2d9cd60fa33f50bfcb672c95fbe3f0072c4a41"
RISE = 0.16


@dataclass
class Layout:
    entry: sh.Polygon
    rear: sh.Polygon
    seam: sh.LineString
    stairs: sh.LineString
    level: float
    risers: int


def connect(roof, seam, axis, pad, count):
    """Put the entire flight on the low side, with a landing on each level."""
    n = abs(count)
    # From the upper landing to the foot, walking towards the lower wing.
    down = axis if count < 0 else -axis
    sign = 1 if count > 0 else -1
    top = pad + max(0, count) * RISE
    foot = 0.28 * n + (0.9 if n > 12 else 0)
    # Prefer a central run. Reject it if the full 1 m corridor clips the facade.
    for offset in sorted(
        np.arange(0.6, seam.length - 0.59, 0.25), key=lambda x: abs(x - seam.length / 2)
    ):
        start = np.array(seam.interpolate(offset).coords[0])
        flight = sh.LineString([start - 0.9 * down, start + (foot + 0.9) * down])
        if not roof.covers(flight.buffer(0.5, cap_style="flat")):
            continue
        coords = [[*(start - 0.9 * down), top], [*start, top]]
        x = 0.0
        for i in range(n):
            new = top - (i + 1) * RISE
            coords.append([*(start + x * down), new])
            x += 0.28 + (0.9 if n > 12 and i + 1 == n // 2 else 0)
            coords.append([*(start + x * down), new])
        coords.append([*(start + (foot + 0.9) * down), new])
        return sh.LineString(coords[::-sign])
    return None


def alternatives(roof, door, pad, dem, tr):
    """Search wall-parallel divisions on a 25 cm pitch, 4–15 equal risers."""
    apron = roof.buffer(0.3, join_style="mitre")
    xy = sh.get_coordinates(roof)
    a = np.diff(xy, axis=0)
    axis = a[np.argmax(np.linalg.norm(a, axis=1))]
    axis = axis / np.linalg.norm(axis)
    normal = np.array([-axis[1], axis[0]])
    # Midpoint quadrature is only used for ranking. Recompute final volumes
    # on the clipped mesh and verify the full boundary independently.
    sample = cells(apron)
    centres = sh.get_coordinates(sh.centroid(sample))
    delta = ground(centres, dem, tr) - pad
    weights = sh.area(sample)
    anchor = np.asarray(door.coords[0])
    options = []
    for depth in (axis, -axis, normal, -normal):
        tangent = np.array([-depth[1], depth[0]])
        span = (xy - anchor) @ depth
        for dist in np.arange(2.5, span.max() - 2.45, 0.25):
            centre = anchor + dist * depth
            line = sh.LineString([centre - tangent * 50, centre + tangent * 50])
            parts = list(split(apron, line).geoms)
            if len(parts) != 2:
                continue
            entry, rear = sorted(parts, key=door.distance)
            if min(entry.area, rear.area) < max(16, 0.2 * apron.area):
                continue
            seam = entry.boundary.intersection(rear.boundary)
            if seam.geom_type != "LineString" or seam.length < 3:
                continue
            edge = (
                ground(sh.get_coordinates(entry.boundary.segmentize(0.5)), dem, tr)
                - pad
            )
            high = float(abs(edge).max())
            if high > 2.9:
                continue
            other = (
                ground(sh.get_coordinates(rear.boundary.segmentize(0.5)), dem, tr) - pad
            )
            select = (centres - centre) @ depth > 0
            counts = np.r_[np.arange(-15, -3), np.arange(4, 16)]
            drops = counts * RISE
            walls = np.maximum(high, np.max(np.abs(other[:, None] - drops), axis=0))
            volume = weights @ np.abs(delta[:, None] - select[:, None] * drops)
            # Balance excavation against high exposed edges and long flights.
            scores = volume + apron.area * (
                0.35 * np.maximum(0, walls - 2.3) ** 2 + 0.03 * abs(drops)
            )
            for i in np.flatnonzero(walls <= 2.9):
                options.append(
                    (float(scores[i]), entry, rear, seam, depth, int(counts[i]))
                )
    # Allow wall thickness and a clear door swing within the footprint.
    interior = roof.buffer(-0.30, join_style="mitre").difference(door.buffer(0.91))
    for _, entry, rear, seam, depth, count in sorted(options, key=lambda row: row[0]):
        stairs = connect(interior, seam, depth, pad, count)
        if stairs is not None:
            return Layout(entry, rear, seam, stairs, pad + RISE * count, abs(count))
    raise ValueError(f"No two platforms and stair fit at {door}")


def graded(polygon, level, dem, tr):
    patches = cells(polygon)
    old = ground(sh.get_coordinates(sh.centroid(patches)), dem, tr)
    volumes = sh.area(patches) * (level - old)
    return list(
        zip(sh.force_3d(patches, level), old, [level] * len(old), volumes, strict=True)
    )


def revise(faces, walls, layout, dem, tr):
    """Preserve all of the original path including every tread at the gate."""
    # Keep the original cells outside the rear wing, including any sloping
    # strip. A flight or landing cannot extend into the rear polygon.
    # Extend the knife past both ends. Subtracting the bounded rear
    # polygon directly would leave hairline pieces along coincident edges.
    a, b = sh.get_coordinates(layout.seam)[[0, -1]]
    tangent = (b - a) / np.linalg.norm(b - a)
    normal = np.array([-tangent[1], tangent[0]])
    if (np.array(layout.rear.representative_point().coords[0]) - a) @ normal < 0:
        normal = -normal
    left, right = a - 80 * tangent, b + 80 * tangent
    knife = sh.Polygon([left, right, right + 80 * normal, left + 80 * normal])
    updated = []
    for face, old, level, net in faces:
        flat = sh.force_2d(face)
        if flat.intersection(layout.rear).area < 1e-8:
            updated.append((face, old, level, net))
            continue
        if np.ptp(sh.get_coordinates(face, include_z=True)[:, 2]) > 1e-7:
            raise ValueError("Rear platform touches an incline")
        for piece in sh.get_parts(flat.difference(knife)):
            if piece.area > 1e-8:
                updated.extend(graded(piece, level, dem, tr))
    updated.extend(graded(layout.rear, layout.level, dem, tr))
    perimeter = []
    # Project seam endpoints onto the original segmented edge. Comparing
    # midpoints avoids assigning both adjacent levels to an entire edge.
    endpoints = sh.points(sh.get_coordinates(layout.seam)[[0, -1]])
    for wall in walls:
        line = wall[0]
        distances = [0, line.length]
        for point in endpoints:
            if (
                point.distance(line) < 1e-6
                and 1e-6 < line.project(point) < line.length - 1e-6
            ):
                distances.append(line.project(point))
        distances.sort()
        for start, end in zip(distances, distances[1:]):
            middle = line.interpolate((start + end) / 2)
            inside = layout.rear.distance(middle) < 1e-6
            if len(distances) == 2 and not inside:
                perimeter.append(wall)
                continue
            edge = sh.LineString([line.interpolate(start), line.interpolate(end)])
            heights = ground(sh.get_coordinates(edge), dem, tr)
            level = layout.level if inside else wall[2]
            perimeter.append(
                (edge, float(heights.mean()), level, float(abs(heights - level).max()))
            )
    return updated, perimeter


def load(db, key):
    def layer(name, cols=""):
        rows = list(
            db.execute(
                f"SELECT geom{cols} FROM {name} WHERE building_id=? ORDER BY fid",
                (key,),
            )
        )
        return [
            (shape, *row[1:])
            for shape, row in zip(shapes(row[0] for row in rows), rows, strict=True)
        ]

    [(area,)] = layer("terraces")
    [(route,)] = layer("approaches")
    return (
        area,
        route,
        layer("surface", ",ground_m,finish_m,net_m3"),
        layer("retaining", ",ground_m,finish_m,wall_m"),
    )


def build(folder):
    if nc.sha(FIELD / "SHA256SUMS") != BASE:
        raise ValueError("Unexpected field manifest")
    folder.mkdir(parents=True, exist_ok=False)
    data = json.loads((FIELD / "terraces/terraces.json").read_text())
    dem, tr = grid("elevation")
    designs = []
    platforms, breaks, connections = [], [], []
    results = {}
    with (
        closing(nc.read(FIELD / "addresses/addresses.gpkg")) as db,
        closing(nc.read(FIELD / "terraces/terraces.gpkg")) as geo,
    ):
        for key, row in data["sites"].items():
            roof = shapes(
                db.execute("SELECT geom FROM structures WHERE id=?", (key,)).fetchone()
            )[0]
            area, route, faces, walls = load(geo, key)
            pad = route.coords[0][2]
            entry = roof.buffer(0.3, join_style="mitre")
            if row["max_wall_m"] > 3:
                layout = alternatives(roof, sh.Point(route.coords[0][:2]), pad, dem, tr)
                entry = layout.entry
                faces, walls = revise(faces, walls, layout, dem, tr)
                cut = -sum(min(v, 0) for *_, v in faces)
                fill = sum(max(v, 0) for *_, v in faces)
                step = abs(pad - layout.level)
                outside = max(w[-1] for w in walls)
                maximum = max(outside, step)
                if maximum >= 3 or cut + fill >= row["cut_m3"] + row["fill_m3"]:
                    raise ValueError(f"No improvement at {key}")
                results[key] = dict(
                    original_wall_m=row["max_wall_m"],
                    original_cut_m3=row["cut_m3"],
                    original_fill_m3=row["fill_m3"],
                    entry_m=round(pad, 4),
                    rear_m=round(layout.level, 4),
                    exterior_m=round(outside, 4),
                    interior_m=round(step, 4),
                    internal_risers=layout.risers,
                    entry_m2=round(entry.area, 3),
                    rear_m2=round(layout.rear.area, 3),
                )
                row.update(
                    cut_m3=round(float(cut), 4),
                    fill_m3=round(float(fill), 4),
                    max_wall_m=round(maximum, 4),
                )
                platforms.append(
                    (
                        layout.rear,
                        dict(building_id=key, role="rear", level_m=layout.level),
                    )
                )
                breaks.append(
                    (
                        layout.seam,
                        dict(
                            building_id=key,
                            entry_m=pad,
                            rear_m=layout.level,
                            wall_m=step,
                        ),
                    )
                )
                connections.append(
                    (
                        layout.stairs,
                        dict(
                            building_id=key,
                            risers=layout.risers,
                            entry_m=pad,
                            rear_m=layout.level,
                        ),
                    )
                )
            platforms.append((entry, dict(building_id=key, role="entry", level_m=pad)))
            designs.append((row, area, route, faces, walls))
    if (len(designs), len(results)) != (26, 13):
        raise ValueError("Unexpected review count")
    path = folder / "terraces.gpkg"
    with gdal.ExceptionMgr(), ogr.ExceptionMgr(), osr.ExceptionMgr():
        package(path, designs)
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(32744)
        with ogr.Open(str(path), 1) as db:
            db.StartTransaction()
            write_layer(db, "platforms", ogr.wkbPolygon, platforms, crs)
            write_layer(db, "breaks", ogr.wkbLineString, breaks, crs)
            write_layer(db, "connections", ogr.wkbLineString25D, connections, crs)
            db.CommitTransaction()
    records = data["sites"].values()
    with (folder / "terraces.csv").open("x", newline="") as fp:
        writer = csv.DictWriter(
            fp, fieldnames=next(iter(records)).keys(), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(records)
    for cost in ("cut_m3", "fill_m3"):
        data[cost] = round(sum(r[cost] for r in records), 4)
    data["max_wall_m"] = max(r["max_wall_m"] for r in records)
    data.update(
        revision=VERSION,
        split=results,
        definition="pad_m is the entry level. after_pct is the maximum grade within a level platform. max_wall_m includes shared breaks. steps counts only door to gate.",
    )
    nc.write(folder / "terraces.json", data)
    return data


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = build(parser.parse_args().output)
    print({k: v for k, v in result.items() if k not in ("sites", "split")})
