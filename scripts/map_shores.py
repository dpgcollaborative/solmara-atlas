"""Bounded, area-preserving cartographic shorelines for the 2026.7 reference.

The working CRS is UTM 44S. These are display shapes, never routable hydrography
or a substitute for the administrative polygons and terrain mask.
"""

from pathlib import Path
import zlib

import numpy as np
from osgeo import ogr, gdal
from pyproj import Transformer
import shapely as sh
from scipy.ndimage import gaussian_filter1d, map_coordinates
from scipy.spatial import cKDTree

import map_districts

TO_UTM = Transformer.from_crs(4326, 32744, always_xy=True).transform
FROM_UTM = Transformer.from_crs(32744, 4326, always_xy=True).transform
gdal.UseExceptions()
ogr.UseExceptions()

# The public routes and service areas keep their original shore relationships.
CONTROL = (
    "places",
    "communities",
    "services",
    "addresses",
    "buildings",
    "parcels",
    "water_reaches",
    "water_nodes",
    "net_edges",
    "net_crossings",
    "net_stops",
    "water_feeders",
    "utility_links",
    "water_tanks",
    "walk_paths",
    "masts",
    "farm_plots",
)


def read(db, table, attributes=True):
    layer = db.GetLayerByName(table)
    layer.ResetReading()
    rows = []
    values = []
    for f in layer:
        if attributes:
            rows.append(f.items())
        values.append(bytes(f.geometry().ExportToWkb()))
    g = sh.from_wkb(values)
    if layer.GetSpatialRef().GetAuthorityCode(None) == "4326":
        g = sh.transform(g, TO_UTM, interleaved=False)
    return rows, g


def heights(grid):
    with gdal.Open(str(grid)) as dem:
        band = dem.ReadAsArray().astype(float)
        gt = gdal.InvGeoTransform(dem.GetGeoTransform())
        band[band < 0] = 0

    def sample(xy):
        x, y = FROM_UTM(*xy.T)
        return map_coordinates(
            band, [gt[3] + y * gt[5] - 0.5, gt[0] + x * gt[1] - 0.5], order=1
        )

    return sample


def _normal(xy):
    direction = np.roll(xy, -1, axis=0) - np.roll(xy, 1, axis=0)
    return (
        direction[:, ::-1]
        * [1, -1]
        / np.maximum(np.linalg.norm(direction, axis=1)[:, None], 1e-8)
    )


def stations_for(source):
    """Share ring sampling between the coast and coincident administrative arcs."""
    stations = np.r_[0, np.cumsum(np.linalg.norm(np.diff(source, axis=0), axis=1))]
    total = stations[-1]
    n = int(np.ceil(total / 12))
    step = total / n
    uniform = np.arange(n) * step
    # Keep every corner for sections locked against a pier, road or mouth.
    dist = np.unique(np.r_[uniform, stations[:-1]])
    return stations, uniform, dist


def sculpt(ring, control, terrain, seed, lake):
    """Round corners and resolve embayments at several scales along arc length."""
    source = np.asarray(ring.coords)
    stations, uniform, dist = stations_for(source)
    total, n = stations[-1], len(uniform)
    step = total / n
    raw = np.column_stack([np.interp(dist, stations, q) for q in source.T])
    points = raw[np.searchsorted(dist, uniform)]

    def blur(a, m):
        return gaussian_filter1d(a, m / step, axis=0, mode="wrap")

    def interp(a):
        return np.interp(dist, uniform, a, period=total)

    field = blur(points, 245 if lake else 168)
    seaward = _normal(field) * (1 if ring.is_ccw else -1)
    # The grade behind an exposed point increases the share of fine rock detail.
    # A recessed cove or a lake gets longer, quieter curves.
    rough = blur(terrain(points + seaward * (550 if lake else -550)), 170)
    curvature = np.einsum("ij,ij->i", field - blur(points, 680), seaward)
    exposure = np.clip(0.28 + curvature / 500 + np.clip(rough / 185, 0, 0.62), 0.05, 1)
    rng = np.random.default_rng(seed)

    def band(m):
        v = blur(rng.normal(size=n), m)
        return (v - v.mean()) / max(1e-8, v.std())

    # Alternate broad, quiet sweeps and shorter rocky stretches. A shared
    # slow variation keeps adjacent headlands related, even on a flat island.
    texture = np.clip(exposure + 0.31 * band(370), 0.05, 1)
    broad = band(235)
    if lake:
        detail = broad * 21 + (7 * band(78) + 2.5 * band(30) + 0.95 * band(12)) * (
            0.45 + 0.65 * texture
        )
    else:
        rock = 32 * band(77) + 23 * band(33) + 10 * band(14) + 4.5 * band(6.5)
        detail = broad * (21 + 20 * exposure) + (texture**1.15) * rock
    base = field
    delta = np.column_stack([interp(col) for col in base.T]) - raw
    normals = np.column_stack([interp(col) for col in seaward.T])
    delta += normals * interp(detail)[:, None]
    # At most 12 m between samples on each side. The clearance leaves a
    # generous no-movement strip before every exact contact.
    clearance = control.query(raw, distance_upper_bound=690)[0]
    clearance = np.minimum(clearance, 690.0)
    allowed = np.clip(0.86 * (clearance - 17), 0, 204)
    limit = np.maximum(allowed[:, None], 1e-8)
    weight = (1 - np.exp(-((allowed / 26) ** 2)))[:, None]

    # The tanh cap is smooth even where a long corner approaches the limit.
    def draw(bias):
        d = delta + bias * normals
        ratio = np.maximum(np.linalg.norm(d, axis=1)[:, None] / limit, 1e-12)
        return raw + weight * d * (np.tanh(ratio) / ratio)

    target = sh.Polygon(ring).area
    # Compensate area only along the unlocked portions of this ring.
    lo, hi = -210, 210
    centre = source.mean(axis=0)
    for _ in range(42):
        bias = (lo + hi) * 0.5
        a = draw(bias) - centre
        area = (
            abs(np.sum(a[:, 0] * np.roll(a[:, 1], -1) - a[:, 1] * np.roll(a[:, 0], -1)))
            / 2
        )
        if area < target:
            lo = bias
        else:
            hi = bias
        if abs(area - target) < 0.015:
            break
    line = sh.LinearRing(draw(bias))
    if not line.is_ring or abs(sh.Polygon(line).area - target) > 0.1:
        raise ValueError(
            f"Unresolved shoreline {seed}: {sh.is_valid_reason(sh.Polygon(line))}, area delta {area - target:.3f}"
        )
    return line


def nearby(land, groups):
    # Find candidate objects once on 100 m spacing. Take exact coordinates of
    # the nearby parts including long line segments between control points.
    sample = sh.points(sh.get_coordinates(sh.segmentize(land.boundary, 100)))
    anchors = []
    for name, g in groups.items():
        candidates = sh.STRtree(g).query(sample, predicate="dwithin", distance=750)[1]
        xy = sh.get_coordinates(sh.segmentize(g[np.unique(candidates)], 10))
        if xy.size:
            anchors.append(xy)
    return cKDTree(np.vstack(anchors))


def audit(before, after, groups):
    """Check land/water classification, including existing deliberate crossings."""
    sh.prepare(before)
    sh.prepare(after)
    for name, g in groups.items():
        for check in [sh.covers, sh.intersects]:
            changed = check(before, g) != check(after, g)
            if name == "a2_lanes" and np.any(changed):
                # Clipped lane ends can lie exactly on the same shoreline
                # within floating point precision after inserting vertices.
                # Accept only coincident endpoints with <1 micron outside.
                part = g[changed]
                changed[changed] = (sh.length(sh.difference(part, before)) > 1e-6) | (
                    sh.length(sh.difference(part, after)) > 1e-6
                )
            if np.any(changed):
                raise ValueError(
                    f"{name} {check.__name__} changed at {np.flatnonzero(changed)[:10]}"
                )
        if name in (
            "net_edges",
            "water_reaches",
            "utility_links",
            "mapped_rivers",
            "mapped_roads",
            "boundaries",
        ):
            cut = g[~sh.covers(before, g)]
            if len(cut):
                # Bridges over a tidal channel or paths to ports can already
                # intersect the outline. Keep the same contacts.
                old = sh.intersection(before.boundary, cut)
                new = sh.intersection(after.boundary, cut)
                if np.any(
                    sh.get_num_geometries(old) != sh.get_num_geometries(new)
                ) or np.any(sh.hausdorff_distance(old, new) > 0.01):
                    raise ValueError(f"Moved a shore contact on {name}")
    return {"checked": {k: len(v) for k, v in groups.items()}, "changed_relations": 0}


def refine(package: Path, extra=None):
    dem = heights(package.parent.parent / "national/elevation_100m.tif")
    with ogr.Open(str(package)) as db:
        records = {}
        for layer in ("islands", "lakes"):
            names, g = read(db, layer)
            records[layer] = {row["name"]: p for row, p in zip(names, g)}
        groups = {t: read(db, t, False)[1] for t in CONTROL}
        # Shared interior arcs must stay anchored at their seaward ends.
        if not extra or "boundaries" not in extra:
            from map_interior import refine as shared

            arcs, _ = shared(package)
            groups["boundaries"] = np.array([arc[2] for arc in arcs])
    if extra:
        groups.update(extra)
    original = sh.MultiPolygon(list(records["islands"].values()))
    # Administrative arcs beside lakes will be rebuilt from the same
    # bank vertices. Only their coastal tips constrain the physical shore.
    shared = groups.pop("boundaries")
    ends = sh.get_coordinates(
        np.concatenate([sh.get_point(shared, i) for i in [0, -1]])
    )
    exterior = sh.MultiLineString([p.exterior for p in records["islands"].values()])
    groups["administrative_endpoints"] = sh.points(
        ends[sh.dwithin(exterior, sh.points(ends), 20)]
    )
    # The chart predates the full street register. Constrain both banks and
    # coastline against its occupied and unoccupied sites. A ring moves at
    # most 204 m. A broad band also preserves the Pyr jetty and access lines.
    band = sh.buffer(original.boundary, 350)
    sh.prepare(band)
    counts = {}
    for table in sorted(map_districts.LAYERS - {"localities"}):
        features = map_districts.geometries(table)
        counts[table] = len(features)
        groups["a2_" + table] = features[sh.intersects(band, features)]
    tree = nearby(original, groups)
    rings = {}

    def change(name, p, lake):
        a = p.exterior
        b = sculpt(a, tree, dem, zlib.crc32(name.encode()), lake)
        coarse = sh.segmentize(a, 16)

        # Uniformly spaced samples along the input, plus the output vertices.
        def distance(samples, ring):
            xy = sh.get_coordinates(ring)
            segments = sh.linestrings(np.stack([xy[:-1], xy[1:]], axis=1))
            return sh.STRtree(segments).query_nearest(
                sh.points(sh.get_coordinates(samples)),
                return_distance=True,
                all_matches=False,
            )[1]

        moved = distance(b, a)
        shift = max(np.max(moved), np.max(distance(coarse, b)))
        rings[name] = dict(
            original_vertices=len(a.coords) - 1,
            new_vertices=len(b.coords) - 1,
            area_change_m2=round(sh.Polygon(b).area - sh.Polygon(a).area, 3),
            maximum_shift_m=round(float(shift), 2),
            p95_shift_m=round(float(np.percentile(moved, 95)), 2),
            length_before_km=round(a.length / 1000, 3),
            length_after_km=round(b.length / 1000, 3),
        )
        return b

    lakes = {k: sh.Polygon(change(k, v, True)) for k, v in records["lakes"].items()}
    islands = {}
    for k, v in records["islands"].items():
        holes = [
            lakes[n].exterior
            for n, p in records["lakes"].items()
            if sh.Polygon(v.exterior).contains(p)
        ]
        islands[k] = sh.Polygon(change(k, v, False), holes)
    revised = sh.MultiPolygon(list(islands.values()))
    if not revised.is_valid:
        raise ValueError(sh.is_valid_reason(revised))
    stats = audit(original, revised, groups)
    stats["address_inventory"] = counts
    # Lake boundaries are internal to the administrative coverage.
    filled_before = sh.MultiPolygon([sh.Polygon(k.exterior) for k in original.geoms])
    filled_after = sh.MultiPolygon([sh.Polygon(k.exterior) for k in revised.geoms])
    for old, new in zip(
        sh.intersection(filled_before.boundary, shared),
        sh.intersection(filled_after.boundary, shared),
    ):
        if old.is_empty != new.is_empty or old.hausdorff_distance(new) > 0.05:
            raise ValueError("Changed boundary contact with sea")
    stats["checked"]["boundaries"] = len(shared)
    return islands, lakes, {"rings": rings, **stats}
