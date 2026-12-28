"""Fit local streets around established buildings. Coordinates are UTM metres."""

import numpy as np
import shapely as s


def bend(axis, wall, room, obstacles, houses, width):
    """Try a smooth lateral shift on the shorter side first, then the far side.

    Return to the ordinary alignment outside the frontage. A constrained
    section may need shorter approaches, or may have no safe detour.
    """
    centre = axis.project(wall.centroid)
    a, b = s.get_coordinates(
        axis.interpolate([max(0, centre - 6), min(axis.length, centre + 6)])
    )
    along = (b - a) / np.linalg.norm(b - a)
    across = np.array([-along[1], along[0]])
    corner = s.get_coordinates(wall) - s.get_coordinates(axis.interpolate(centre))[0]
    lo, hi = np.min(corner @ along), np.max(corner @ along)
    side = corner @ across
    for shift in sorted([side.min() - room - 0.8, side.max() + room + 0.8], key=abs):
        if abs(shift) > 18:
            continue
        for taper in (max(14, abs(shift) * 2.1), 9):
            start = centre + lo - taper
            end = centre + hi + taper
            v = s.get_coordinates(axis)
            chain = np.r_[0, np.cumsum(np.linalg.norm(np.diff(v, axis=0), axis=1))]
            d = np.linspace(max(0, start), min(axis.length, end), 25)
            t = np.clip(np.minimum(d - start, end - d) / taper, 0, 1)
            offset = (shift * t * t * (3 - 2 * t))[:, None] * across
            coords = s.get_coordinates(axis.interpolate(d)) + offset
            curve = s.LineString(coords).simplify(0.05)
            if len(obstacles.query(curve, predicate="intersects")) or len(
                houses.query(curve, predicate="dwithin", distance=width + 0.28)
            ):
                continue
            return s.LineString(
                np.vstack([v[chain < d[0]], s.get_coordinates(curve), v[chain > d[-1]]])
            )
    return axis


def segments(g):
    if g.is_empty:
        return
    if g.geom_type == "LineString":
        yield g
    elif hasattr(g, "geoms"):
        for part in g.geoms:
            yield from segments(part)


def approach(line, roads, ground, obstacles, houses, width):
    """Continue a dangling end to a nearby through road on clear ground."""
    if not len(roads):
        return line
    coords = s.get_coordinates(line)
    for i, j in [(0, 1), (-1, -2)]:
        end = s.Point(coords[i])
        road = roads.geometries[roads.nearest(end)]
        spur = s.shortest_line(end, road)
        if not 0.01 < spur.length <= 22:
            continue
        direction = coords[i] - coords[j]
        join = s.get_coordinates(spur)[-1]
        if (join - coords[i]) @ direction < 0.3 * spur.length * np.linalg.norm(
            direction
        ):
            continue
        if (
            not ground.covers(spur)
            or len(obstacles.query(spur, predicate="intersects"))
            or len(houses.query(spur, predicate="dwithin", distance=width + 0.28))
        ):
            continue
        if (
            line.crosses(spur)
            or line.distance(road) < 0.001
            and line.intersection(road).distance(end) < 24
        ):
            continue
        coords = np.vstack([join, coords]) if i == 0 else np.vstack([coords, join])
    return s.LineString(coords)


def align(axes, stock, domain, roads=(), ground=None):
    """Reserve lane width beside older homes, reshaping only the model yards."""
    if not axes:
        return []
    width = 2.2 if axes[0][1] == "lane" else 1.05
    room = width + 1.25
    old = [r for r in stock if r["existing"]]
    walls = np.array([r["shape"] for r in old], dtype=object)
    exclusion = s.buffer(walls, room, quad_segs=5)
    hazards = s.STRtree(exclusion)
    # A proposed deviation must avoid the reserved pads of newer homes too.
    obstacles = s.STRtree([*exclusion, *(r["lot"] for r in stock if not r["existing"])])
    houses = s.STRtree([r["shape"] for r in stock if not r["existing"]])
    roads = s.STRtree(roads)
    lanes = []
    for line, kind, name in axes:
        for i in sorted(hazards.query(line, predicate="intersects")):
            if line.intersects(exclusion[i]):
                line = bend(line, walls[i], room, obstacles, houses, width)
        # On the inside of a bend the sampled centre line can run slightly
        # closer to an infill wall than its reserved frontage suggests.
        for i in sorted(houses.query(line, predicate="dwithin", distance=width)):
            line = bend(line, houses.geometries[i], width, obstacles, houses, width)
        hits = hazards.query(line, predicate="intersects")
        if len(hits):
            line = line.difference(s.union_all(s.buffer(walls[hits], room + 1.5)))
        for g in segments(line.intersection(domain)):
            if g.length >= 12:
                g = approach(g, roads, ground, obstacles, houses, width)
                lanes.append((g, kind, name))
    routes = s.STRtree([g for g, _, _ in lanes])
    for r in old:
        lot = r["lot"]
        near = routes.query(lot, predicate="dwithin", distance=width)
        if not len(near):
            continue
        strip = s.union_all(s.buffer(routes.geometries[near], width, quad_segs=4))
        r["lot"] = next(
            part for part in s.get_parts(lot - strip) if part.covers(r["shape"])
        )
    return lanes


def verges(points, lanes, roads, stock, domain):
    """Place wayfinding points on clear ground beside the reference route."""
    if not points:
        return []
    streets = [g for g, k, _ in lanes if k in ("lane", "path", "steps")]
    if not streets:
        return points
    local = s.STRtree(streets)
    road = s.STRtree([g for _, g in roads])
    parcels = s.STRtree([r["lot"] for r in stock])
    theta = np.arange(24) * np.pi / 12
    offset = (
        np.arange(3, 44, 2)[:, None, None]
        * np.column_stack([np.cos(theta), np.sin(theta)])
    ).reshape(-1, 2)
    result = []
    for pt, ref, key, name in points:
        options = s.points(s.get_coordinates(pt) + offset)
        ok = s.contains(domain, options)
        for tree, gap in [(road, 4.2), (local, 2.95), (parcels, 0.65)]:
            ok[tree.query(options, predicate="dwithin", distance=gap)[0]] = False
        if ok.any():
            candidates = options[ok]
            dist = s.distance(candidates, local.geometries[local.nearest(candidates)])
            pt = candidates[np.argmin(s.distance(candidates, pt) + abs(dist - 4) * 2)]
        result.append((pt, ref, key, name))
    return result
