"""Local terrace scenarios over the unchanged Solmara 100 m terrain.

Call build(new_folder) to derive the reviewed A2 sites. Join by building_id.
XY distances and volumes use UTM 44S. Z is fictional mean sea level in metres.
The surface layer replaces the interpolated ground only inside each terraces
polygon. Outside that patch retain the baseline, including detached stores.
Retaining segments give the vertical difference to the unmodified yard.
Approaches replace just the first (door to gate) leg of walk_id.

These are comparative earthwork scenarios. Neither the DEM nor the synthetic
parcels can resolve foundations, accessible circulation, drainage or stability.
"""

import csv
from itertools import groupby, pairwise
import json
import math
from operator import itemgetter
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr
from scipy.ndimage import map_coordinates
import shapely as sh

from map_districts import register, shapes
from place_setting import WGS, grades, grid, indices, screen


def profile(run, target, gate):
    """Fit the pad height to the available door-to-gate run.

    Keep 0.5 m at each end. Use an 8% or gentler incline or equal steps
    (up to 0.17 m rise, at least 0.28 m going). Allow two flights of up
    to twelve with a 0.9 m intermediate landing. These are assumptions.
    """
    space = run - 1
    if space <= 0 or gate == target:
        return [(0, gate), (run, gate)]
    rise = gate - target
    capacity = max(min(12, int(space / 0.28)), min(24, int((space - 0.9) / 0.28)))
    if abs(rise) <= 0.08 * space or capacity < 2:
        pad = gate - math.copysign(min(abs(rise), 0.08 * space), rise)
        return [(0, pad), (0.5, pad), (run - 0.5, gate), (run, gate)]
    count = min(capacity, max(2, math.ceil(abs(rise) / 0.17)))
    step = math.copysign(min(0.17, abs(rise) / count), rise)
    pad = gate - step * count
    length = (space - (0.9 if count > 12 else 0)) / count
    path = [(0, pad), (0.5, pad)]
    for i in range(count):
        x = 0.5 + i * length + (0.9 if count > 12 and i >= count // 2 else 0)
        z = gate - (count - i - 1) * step
        end = (
            0.5 + (i + 1) * length + (0.9 if count > 12 and i + 1 >= count // 2 else 0)
        )
        path.extend([(x, z), (end, z)])
    return [*path, (run, gate)]


def selected(db, dem, transform):
    """Recompute the original review without needing the climate publication."""
    rows = db.execute("""
        SELECT d.place_id,d.id,s.geom FROM doors d
        JOIN structures s ON d.building_id=s.id
        WHERE d.residents>0 ORDER BY d.place_id
    """)
    for _, group in groupby(rows, itemgetter(0)):
        _, doors, blobs = zip(*group, strict=True)
        measured = grades(sh.centroid(shapes(blobs)), dem, transform)
        steep, _ = screen(measured)
        for i in np.flatnonzero(steep):
            yield doors[i], measured[i]


def context(db, field, table):
    """Index the whole network, including walks originating in another place."""
    ids, blobs = zip(*db.execute(f"SELECT {field},geom FROM {table}"), strict=True)
    return np.asarray(ids), sh.STRtree(shapes(blobs))


def ground(xy, dem, transform):
    row, col = indices(xy[:, 0], xy[:, 1], transform)
    z = map_coordinates(dem, [row - 0.5, col - 0.5], order=1, cval=np.nan)
    if not np.isfinite(z).all():
        raise ValueError("Missing height in terrace design")
    return z


def surfaces(roof, door, gate, lot, path):
    """Return the pad with its threshold, the treads or incline, and gate tie."""
    start = np.array(door.coords[0])
    axis = (np.array(gate.coords[0]) - start) / door.distance(gate)
    across = np.array([-axis[1], axis[0]]) * 0.5

    def point(x):
        return start + x * axis

    apron = roof.buffer(0.3, join_style="mitre")
    parts = []
    for (a, za), (b, zb) in pairwise(path):
        if b == a:
            continue
        tip = b == path[-1][0]
        # Taper the ends at the gate. Two paths turn back inside their yards.
        left = point(a)
        right = point(b - 0.4 if tip else b)
        strip = sh.Polygon(
            [
                left - across,
                right - across,
                *([point(b)] if tip else []),
                right + across,
                left + across,
            ]
        )
        if a == 0:
            strip = strip.union(apron)
        if not lot.buffer(1e-6).covers(strip):
            raise ValueError("Design crosses parcel boundary")
        parts.append((strip, a, b, za, zb))
    return start, axis, parts


def cells(poly):
    """One metre squares clipped at the actual terrace edges and tread breaks."""
    x, y, X, Y = poly.bounds
    u, v = np.mgrid[math.floor(x) : math.ceil(X), math.floor(y) : math.ceil(Y)]
    pieces = sh.get_parts(sh.intersection(poly, sh.box(u, v, u + 1, v + 1).ravel()))
    return pieces[sh.area(pieces) > 1e-9]


def model(parts, start, axis, dem, transform):
    """Midpoint volume quadrature on clipped cells. Preserve each tread in Z."""
    faces = []
    cut, fill = 0.0, 0.0
    for poly, a, b, za, zb in parts:
        patch = cells(poly)

        def elevation(xy):
            return za + (zb - za) * np.clip(((xy - start) @ axis - a) / (b - a), 0, 1)

        xy = sh.get_coordinates(sh.centroid(patch))
        original = ground(xy, dem, transform)
        finish = elevation(xy)
        volume = sh.area(patch) * (finish - original)
        fill += volume.clip(0).sum()
        cut -= volume.clip(max=0).sum()
        zpatch = sh.transform(
            sh.force_3d(patch),
            lambda p: np.column_stack((p[:, :2], elevation(p[:, :2]))),
            include_z=True,
        )
        faces.extend(zip(zpatch, original, finish, volume, strict=True))
    area = sh.union_all([part[0] for part in parts])
    if not math.isclose(sum(row[0].area for row in faces), area.area, abs_tol=1e-5):
        raise ValueError("Overlapping terrace faces")
    # Sample both ends of each metre or shorter perimeter section. Resolve
    # steps by the side containing the midpoint, keeping the risers explicit.
    xy = sh.get_coordinates(area.exterior.segmentize(1))
    original = ground(xy, dem, transform)
    distance = (xy - start) @ axis
    station = (distance[1:] + distance[:-1]) * 0.5
    pieces = np.searchsorted([part[2] for part in parts], station).clip(
        max=len(parts) - 1
    )
    walls = []
    for j, k in enumerate(pieces):
        _, a, b, za, zb = parts[k]
        finish = za + (zb - za) * np.clip((distance[j : j + 2] - a) / (b - a), 0, 1)
        old = original[j : j + 2]
        walls.append(
            (
                sh.LineString(xy[j : j + 2]),
                float(old.mean()),
                float(finish.mean()),
                float(np.abs(finish - old).max()),
            )
        )
    return area, faces, walls, float(cut), float(fill)


def design(db, key, measured, dem, transform, context_layers):
    data = db.execute(
        """
        SELECT d.place_id,d.building_id,s.parcel_id,d.residents,d.households,w.id,
               d.slope_pct,d.elevation_m,w.max_grade_pct,s.geom,l.geom,d.geom,g.geom,w.geom
        FROM doors d JOIN structures s ON d.building_id=s.id
        JOIN lots l ON l.id=s.parcel_id JOIN gates g ON g.door_id=d.id
        JOIN walks w ON w.door_id=d.id WHERE d.id=?
    """,
        (key,),
    ).fetchone()
    place, building, parcel, residents, households, walk_id, grade, z, walk_grade = (
        data[:9]
    )
    roof, lot, door, gate, walk = shapes(data[9:])
    if not np.allclose(
        sh.get_coordinates(walk)[:2],
        sh.get_coordinates([door, gate]),
        rtol=0,
        atol=1e-6,
    ):
        raise ValueError(f"Door and gate mismatch at {key}")
    lon, lat = WGS(roof.centroid.x, roof.centroid.y)
    target, tie = ground(sh.get_coordinates([roof.centroid, gate]), dem, transform)
    run = door.distance(gate)
    path = profile(run, float(target), float(tie))
    start, axis, parts = surfaces(roof, door, gate, lot, path)
    area, faces, walls, cut, fill = model(parts, start, axis, dem, transform)
    xyz = np.array([[*(start + axis * x), h] for x, h in path])
    delta = np.diff(xyz, axis=0)
    horizontal = np.linalg.norm(delta[:, :2], axis=1)
    steps = np.count_nonzero(horizontal == 0)
    incline = 100 * np.abs(delta[horizontal > 0, 2]) / horizontal[horizontal > 0]
    # Fit planes to the same metre-cell centres before and after shaping.
    # The wider three-span screening grade remains a separate measurement.
    patches, old, new, _ = zip(*faces, strict=True)
    points = sh.centroid(patches)
    inside = sh.contains(roof, points)
    xy = sh.get_coordinates(points[inside])
    levels = np.column_stack((old, new))[inside]
    gradient = np.linalg.lstsq(
        xy - xy.mean(axis=0), levels - levels.mean(axis=0), rcond=None
    )[0]
    before, after = 100 * np.linalg.norm(gradient, axis=0)
    # A2 paths may pass through a different yard or curve back after a gate.
    nearby = []
    for (ids, tree), own in zip(context_layers, (building, key, None), strict=True):
        candidates = tree.query(area.buffer(20))
        nearby.append(tree.geometries[candidates[ids[candidates] != own]])
    other, walks, lanes = nearby
    clearance = float(np.min(sh.distance(area, other)))
    onward = sh.LineString(walk.coords[1:])
    if (
        clearance <= 0
        or sh.intersects(area, walks).any()
        or area.intersection(onward).length > 1e-6
        or sh.intersects(area, lanes).any()
    ):
        raise ValueError(f"Obstructed access at {key}")
    stores = int(sh.within(other, lot).sum())
    record = dict(
        place_id=place,
        building_id=building,
        door_id=key,
        parcel_id=parcel,
        walk_id=walk_id,
        longitude=round(lon, 8),
        latitude=round(lat, 8),
        residents=residents,
        households=households,
        stores=stores,
        registered_m=z,
        registered_pct=grade,
        walk_grade_pct=walk_grade,
        before_pct=round(float(measured.min()), 4),
        footprint_pct=round(float(before), 4),
        footprint_relief_m=round(
            float(np.ptp(ground(sh.get_coordinates(roof), dem, transform))), 4
        ),
        after_pct=round(float(after), 4),
        **{
            f"grade_{k}m_pct": round(float(v), 4)
            for k, v in zip((10, 20, 30), measured, strict=True)
        },
        centre_m=round(float(target), 4),
        pad_m=round(path[0][1], 4),
        gate_m=round(float(tie), 4),
        area_m2=round(area.area, 4),
        cut_m3=round(cut, 4),
        fill_m3=round(fill, 4),
        max_wall_m=round(max(w[-1] for w in walls), 4),
        clearance_m=round(clearance, 4),
        run_m=round(run, 4),
        length_m=round(float(np.linalg.norm(delta, axis=1).sum()), 4),
        access_pct=round(100 * abs(path[0][1] - path[-1][1]) / run, 4),
        max_incline_pct=round(float(incline.max()), 4),
        steps=int(steps),
        riser_m=round(abs(path[0][1] - path[-1][1]) / steps, 4) if steps else 0.0,
    )
    return record, area, sh.LineString(xyz), faces, walls


def write_layer(db, name, geometry_type, rows, crs):
    layer = db.CreateLayer(name, crs, geometry_type)
    first = True
    for shape, fields in rows:
        if first:
            for field, value in fields.items():
                kind = (
                    ogr.OFTString
                    if isinstance(value, str)
                    else ogr.OFTInteger
                    if isinstance(value, int)
                    else ogr.OFTReal
                )
                layer.CreateField(ogr.FieldDefn(field, kind))
            first = False
        feature = ogr.Feature(layer.GetLayerDefn())
        for field, value in fields.items():
            feature.SetField(field, value)
        feature.SetGeometry(ogr.CreateGeometryFromWkb(shape.wkb))
        layer.CreateFeature(feature)


def package(path, designs):
    with osr.ExceptionMgr():
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(32744)
    with (
        ogr.ExceptionMgr(),
        ogr.GetDriverByName("GPKG").CreateDataSource(str(path)) as db,
    ):
        db.StartTransaction()
        write_layer(
            db, "terraces", ogr.wkbPolygon, ((a, r) for r, a, *_ in designs), crs
        )
        write_layer(
            db,
            "approaches",
            ogr.wkbLineString25D,
            ((line, r) for r, _, line, _, _ in designs),
            crs,
        )
        write_layer(
            db,
            "retaining",
            ogr.wkbLineString,
            (
                (
                    line,
                    dict(
                        building_id=r["building_id"],
                        ground_m=old,
                        finish_m=new,
                        wall_m=wall,
                    ),
                )
                for r, _, _, _, walls in designs
                for line, old, new, wall in walls
            ),
            crs,
        )
        write_layer(
            db,
            "surface",
            ogr.wkbPolygon25D,
            (
                (
                    patch,
                    dict(
                        building_id=r["building_id"],
                        ground_m=float(old),
                        finish_m=float(new),
                        net_m3=float(vol),
                    ),
                )
                for r, _, _, faces, _ in designs
                for patch, old, new, vol in faces
            ),
            crs,
        )
        db.CommitTransaction()


def build(folder):
    """Write terraces.gpkg, terraces.csv and terraces.json into a fresh folder.

    before_pct is the least of the three pre-design review grades. footprint_pct
    and after_pct measure the fitted grade under the roof, before and after.
    footprint_relief_m is the original corner relief. max_incline_pct excludes
    vertical risers. registered_* and walk_grade_pct retain the A2
    nearest-cell and whole-walk values. centre_m is bilinear at the centroid.
    run_m is horizontal door to gate. length_m includes vertical risers.
    access_pct is absolute net rise / run in percent, including any steps.
    clearance_m is the distance from the design edge to another structure.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("terraces.gpkg", "terraces.csv", "terraces.json"):
        if (folder / name).exists():
            raise FileExistsError(folder / name)
    dem, transform = grid("elevation")
    with register() as db:
        flagged = sorted(selected(db, dem, transform))
        layers = (
            context(db, "id", "structures"),
            context(db, "door_id", "walks"),
            context(db, "id", "lanes"),
        )
        designs = [
            design(db, key, measured, dem, transform, layers)
            for key, measured in flagged
        ]
    records = {r["building_id"]: r for r, *_ in designs}
    if not records or len(records) != len(designs):
        raise ValueError("Expected distinct occupied buildings")
    with gdal.ExceptionMgr():
        package(folder / "terraces.gpkg", designs)
    with (folder / "terraces.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, fieldnames=next(iter(records.values())).keys(), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(records.values())
    result = dict(
        crs="EPSG:32744",
        buildings=len(records),
        residents=sum(r["residents"] for r in records.values()),
        households=sum(r["households"] for r in records.values()),
        steps_sites=sum(bool(r["steps"]) for r in records.values()),
        cut_m3=round(sum(r["cut_m3"] for r in records.values()), 4),
        fill_m3=round(sum(r["fill_m3"] for r in records.values()), 4),
        max_wall_m=max(r["max_wall_m"] for r in records.values()),
        sites=records,
    )
    (folder / "terraces.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder)
