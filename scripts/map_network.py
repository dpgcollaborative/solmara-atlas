"""Drawing geometry for the atlas. Never use these lines for routing or flow."""

from pathlib import Path
import zlib

import numpy as np
from osgeo import ogr
from pyproj import Transformer
from scipy.ndimage import gaussian_filter1d
import shapely as geo
from map_districts import geometries
from map_shores import heights

ELEVATION = Path(__file__).resolve().parents[1] / "data/national/elevation_100m.tif"

ogr.UseExceptions()


def _layer(db, name, project):
    for feature in db.GetLayerByName(name):
        shape = geo.from_wkb(bytes(feature.geometry().ExportToWkb()))
        if name != "buildings":
            shape = geo.transform(shape, project, interleaved=False)
        yield feature.items(), shape


def _corners(row, line):
    """Quadratic fillets tangent to both legs. Leave the graph nodes intact."""
    if row["kind"] == "river":
        limit = 65
    elif row["kind"] in ("alignment", "access_path") and row["class"] != "causeway":
        limit = 25 if row["class"] == "trail" else 18
    else:
        return
    xy = geo.get_coordinates(line)
    legs = np.diff(xy, axis=0)
    lengths = np.linalg.norm(legs, axis=1)
    for i, vertex in enumerate(xy[1:-1], 1):
        shorter = min(lengths[i - 1], lengths[i])
        if shorter < 4:
            continue
        a = -legs[i - 1] / lengths[i - 1]
        b = legs[i] / lengths[i]
        # At the midpoint the offset from the old corner is r * |a+b| / 4.
        # Trim less than half each leg so neighbouring fillets never overlap.
        turn = np.linalg.norm(a + b)
        if turn < 0.02:
            continue
        radius = min(0.495 * shorter, 4 * (limit - 0.01) / turn)
        if radius * turn < 2:
            continue
        yield i, vertex, radius * a, radius * b


def _clearance(corners, owners, features, shore):
    """Protect the entire swept triangle, including the inside of each bend."""
    scales = np.ones(len(corners))
    active = np.arange(len(corners))

    def swept(indices):
        triangles = corners[indices].copy()
        triangles[:, 1:] *= scales[indices, None, None]
        triangles[:, 1:] += triangles[:, :1]
        return geo.polygons(triangles)

    for _ in range(6):
        if not len(active):
            break
        triangles = swept(active)
        left, right = features.query(triangles, predicate="dwithin", distance=3)
        blocked = left[owners[active[left]] != right]
        near_water, _ = shore.query(triangles, predicate="dwithin", distance=121)
        active = active[np.union1d(blocked, near_water)]
        scales[active] *= 0.55
    scales[active] = 0
    # Two opposite corners can each clear the other source line yet conflict
    # after rounding. Keep both original corners in this uncommon case.
    candidates = np.flatnonzero(scales)
    triangles = swept(candidates)
    i, j = geo.STRtree(triangles).query(triangles, predicate="intersects")
    scales[candidates[i[i != j]]] = 0
    return scales


def _draw(rows, obstacles, shore):
    controls, positions, owners = [], [], []
    for owner, (_, row, line) in enumerate(rows):
        for i, v, a, b in _corners(row, line):
            controls.append((v, a, b))
            owners.append(owner)
            positions.append(i)
    lines = [line for _, _, line in rows]
    if not controls:
        return lines
    clear = _clearance(
        np.asarray(controls),
        np.asarray(owners),
        geo.STRtree(lines + obstacles),
        geo.STRtree(shore),
    )
    arcs = [{} for _ in lines]
    for owner, pos, (v, a, b), size in zip(owners, positions, controls, clear):
        offset = size * np.linalg.norm(a + b) / 4
        if offset < 0.25:
            continue
        # Even subdivisions include the midpoint. Limit both chord errors
        # and hairpin turns. The apex turn is 2 atan(tan(half-angle) / steps).
        tangent = np.linalg.norm(a + b) / max(np.linalg.norm(a - b), 1e-6)
        steps = 2 * int(np.ceil(max(2, np.sqrt(offset), min(20, 4 * tangent))))
        t = np.linspace(0, 1, steps + 1)[:, None]
        arcs[owner][pos] = v + size * ((1 - t) ** 2 * a + t**2 * b)
    for i, bends in enumerate(arcs):
        if bends:
            points = [bends.get(k, [p]) for k, p in enumerate(lines[i].coords)]
            drawing = geo.LineString(np.vstack(points))
            if drawing.is_simple:
                lines[i] = drawing
    return lines


def _long_bends(rows, drawings, obstacles, shore):
    """Tune long alignments where the local terrain and clearances allow it."""
    terrain = heights(ELEVATION)
    nearby = geo.STRtree(drawings + obstacles)
    coast = geo.STRtree(shore)
    for i, (key, row, source) in enumerate(rows):
        line = drawings[i]
        kind = row.get("class", row["kind"])
        stream = kind == "river"
        road = kind in ("main road", "local road")
        if (
            row["kind"] not in ("river", "access_path", "alignment")
            or kind == "causeway"
            or line.length < (920 if road else 640)
        ):
            continue
        # Keep the existing vertices. For a moving leg both ends must be
        # clear. Even opposing lines can move at most 2 x 24 m. Allow
        # the same movement in addition to the 120 m shoreline margin.
        xy = geo.get_coordinates(line.segmentize(35))
        legs = geo.linestrings(np.stack([xy[:-1], xy[1:]], axis=1))
        a, b = nearby.query(legs, predicate="dwithin", distance=53)
        near_water, _ = coast.query(legs, predicate="dwithin", distance=146)
        locked = np.union1d(a[b != i], near_water)
        fixed = geo.distance(geo.points(xy), source) > 1
        fixed[locked] = fixed[locked + 1] = True
        fixed[0] = fixed[-1] = True
        station = np.r_[0, np.cumsum(geo.length(legs))]
        anchors = station[fixed]
        if np.max(np.diff(anchors)) < 460:
            continue
        # Blend into the existing fillets and locked chords with zero
        # derivative. Very short gaps get no extra detail.
        right = np.searchsorted(anchors, station, side="right").clip(
            1, len(anchors) - 1
        )
        ahead, behind = anchors[right] - station, station - anchors[right - 1]
        approach = 350 if road else 225
        taper = np.clip(np.minimum(ahead, behind) / approach, 0, 1)
        taper[ahead + behind < (710 if road else 420)] = 0
        taper = taper**2 * (3 - 2 * taper)

        # Sample the transverse slope and longitudinal grade at uniform
        # intervals. A stable edge seed makes nearby edits independent.
        sample = np.linspace(0, station[-1], int(np.ceil(station[-1] / 35)) + 1)
        points = np.column_stack([np.interp(sample, station, c) for c in xy.T])
        delta = np.gradient(points, axis=0)
        normal = (
            delta[:, ::-1]
            * [1, -1]
            / np.maximum(np.linalg.norm(delta, axis=1)[:, None], 1e-8)
        )

        def blur(v, metres):
            return gaussian_filter1d(v, metres / sample[1], mode="nearest")

        level = terrain(points)
        across = terrain(points + 100 * normal) - terrain(points - 100 * normal)
        steer = np.tanh((blur(level, 240) - level) / 4) * np.tanh(across / 8)
        rng = np.random.default_rng(zlib.crc32(key.encode()))
        noise = blur(
            rng.normal(size=len(sample)), 255 if road else 100 if stream else 137
        )
        noise = (noise - noise.mean()) / max(noise.std(), 1e-6)
        hillside = np.tanh(np.abs(blur(across, 130)) / 20)
        if stream:
            # Favour the lower bank on oblique slopes. Confined ravines get
            # less lateral freedom than alluvial reaches. The underlying
            # hydraulic profiles and drainage directions remain authoritative.
            banks = terrain(points + 55 * normal) + terrain(points - 55 * normal)
            confinement = blur(np.maximum(0, banks - 2 * level), 95)
            fall = np.abs(np.gradient(blur(level, 75), sample))
            freedom = 1 / (1 + confinement / 16 + fall * 6)
            bias = -np.tanh(blur(across, 100) / 10)
            offset = 24 * freedom * np.tanh(0.67 * bias + 1.15 * noise)
        elif road:
            # Long sight lines are plausible on the plains. Curves ease
            # changes in grade on the flanks, with larger radii on main roads.
            easing = blur(steer, 180)
            offset = 16 * np.tanh(easing + (0.43 + 0.68 * hillside) * noise)
        else:
            swing = noise * (1.1 - 0.4 * hillside)
            offset = 24 * np.tanh(blur(steer, 90) + swing)
        move = np.column_stack(
            [np.interp(station, sample, c * offset) for c in normal.T]
        )
        if not np.any(taper):
            continue
        moved = xy + move * taper[:, None]
        if stream:
            # Limit change in the terrain sampled along the channel. Reduce
            # the entire swing together to preserve the tangents at each end.
            base = terrain(xy)
            for _ in range(5):
                if np.max(np.abs(terrain(moved) - base)) <= 2:
                    break
                moved = (moved + xy) * 0.5
            else:
                continue
        candidate = geo.LineString(moved)
        limit = 65 if stream else 18 if road else 25
        if (
            candidate.is_simple
            and geo.hausdorff_distance(source, candidate, densify=0.1) <= limit
        ):
            drawings[i] = candidate


def refine(package: Path):
    """Return {reach_id: line}, {edge_id: line}, statistics. EPSG:32744 metres."""
    project = Transformer.from_crs(4326, 32744, always_xy=True).transform
    with ogr.Open(str(package), 0) as db:
        water = [(r["reach_id"], r, g) for r, g in _layer(db, "water_reaches", project)]
        roads = [(r["id"], r, g) for r, g in _layer(db, "net_edges", project)]
        obstacles = [
            g
            for name in ("buildings", "places", "net_crossings")
            for _, g in _layer(db, name, project)
        ]
        shore = [
            g.boundary
            for name in ("islands", "lakes")
            for _, g in _layer(db, name, project)
        ]
    # Protect the infill and detached stores as well as the national sample,
    # both when rounding corners and when steering the long alignments.
    obstacles.extend(geometries("structures"))
    drawings = _draw(water + roads, obstacles, shore)
    _long_bends(water + roads, drawings, obstacles, shore)
    stats = {}
    rivers, edges = {}, {}
    for (key, row, line), drawing in zip(water + roads, drawings):
        target = rivers if "reach_id" in row else edges
        target[key] = drawing
        kind = row.get("class", row["kind"])
        group = stats.setdefault(
            kind, dict(count=0, changed=0, max_offset_m=0, source_km=0, drawing_km=0)
        )
        group["count"] += 1
        group["source_km"] += line.length / 1000
        group["drawing_km"] += drawing.length / 1000
        if line != drawing:
            group["changed"] += 1
            group["max_offset_m"] = max(
                group["max_offset_m"], line.hausdorff_distance(drawing)
            )
    return rivers, edges, stats
