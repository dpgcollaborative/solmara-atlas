"""Fit houses to local street fronts in projected metres without changing G2."""

import numpy as np
import shapely as s

import navaro_layout as layout


# Extra garden depth, fraction of old bearing retained, maximum turn away
# from the street normal in degrees, and depth of the first row's catchment.
_PATTERNS = {
    "Urban infill": (0.45, 0.06, 1.5, 37),
    "Industrial streets": (0.9, 0.08, 2, 34),
    "Port approaches": (0.6, 0.12, 3, 35),
    "Market streets": (0.75, 0.18, 4, 33),
    "Outer neighbourhoods": (1.3, 0.2, 5, 32),
    "Shoreline lanes": (1.4, 0.25, 6, 30),
    "Island footpaths": (1.7, 0.35, 7, 28),
    "Irrigated plots": (2.1, 0.3, 6, 30),
    "Inland gardens": (2.5, 0.4, 8, 29),
    "Farm tracks": (3.4, 0.48, 9, 28),
    "Hillside paths": (2.3, 0.65, 12, 25),
}

# Keep the entire plot beyond the carriageway and its verge.
_CLEARANCE = {
    "road": 4.7,
    "lane": 2.9,
    "link": 2.9,
    "trail": 1.6,
    "path": 1.25,
    "jetty": 1.4,
}


def _bearing(face, normal, retain, degrees):
    angle = np.arctan2(face[:, 1], face[:, 0]) - np.arctan2(normal[:, 1], normal[:, 0])
    # A side or rear gate should not spin the house halfway back around.
    angle = (angle + np.pi / 4) % (np.pi / 2) - np.pi / 4
    limit = np.radians(degrees)
    angle = np.clip(retain * angle, -limit, limit)[:, None]
    return np.cos(angle) * normal + np.sin(angle) * normal[:, ::-1] * [-1, 1]


def _plots(lots, gates, face, dest, direction):
    coords, index = s.get_coordinates(lots, return_index=True)
    turns = layout.rotate(face, direction)
    offsets = np.einsum("ij,ijk->ik", coords - gates[index], turns[index])
    return s.set_coordinates(lots.copy(), offsets + dest[index])


def fit(
    lanes, kinds, lots, barriers, gates, face, locked, style, population, *, regional=()
):
    """Return one gate and inward wall normal per plot, in input order.

    Each round tries a station on the same side of the nearest street.
    Retain the old plot until its replacement and walk both fit. Later
    bids must respect all previously accepted walks as well as the lots.
    """
    dest = np.array(gates, float, copy=True)
    direction = np.array(face, float, copy=True)
    if not len(lanes) or not len(lots) or np.all(locked):
        return dest, direction

    lots = np.asarray(lots)
    lanes = np.asarray(lanes)
    network = s.STRtree(lanes)
    fixed = s.STRtree(barriers)
    # A regional road occupies ground under a plot but its kerb remains
    # a valid destination for a walk ending on a local street.
    regional_roads = s.STRtree(regional)
    clearance = np.array([_CLEARANCE[k] for k in kinds])
    garden, retain, degrees, reach = _PATTERNS[style]
    rural = np.clip(1 - population / 3000, 0, 1)
    near, foot, along, normal = layout.road_frames(gates, lanes)
    routes = lanes[near]
    position = s.line_locate_point(routes, s.points(gates))
    length = s.length(routes)
    distance = np.linalg.norm(gates - foot, axis=1)
    # Adjacent yards share a building line. Leave occasional deeper courts
    # along quieter stretches, especially in small settlements.
    block = np.floor(position / 55) + near
    court = (block % 4 == 2) * (garden + rural)
    setback = clearance[near] + garden + 0.65 * rural + court
    aligned = (
        (layout.bearing_error(face, along) <= 10)
        & (distance <= 10)
        & ((face * (gates - foot)).sum(axis=1) > 0)
    )
    free = ~locked & ~aligned & (distance <= reach) & (length > 0.1)
    current = lots.copy()
    walks = np.full(len(lots), None, object)
    centres = s.get_coordinates(s.centroid(lots))
    # Fit the middle of the house opposite its old centre, including when
    # the original gate was on a side wall.
    offset = centres - gates
    aim = (offset * along).sum(axis=1) - (offset * face[:, ::-1] * [-1, 1]).sum(
        axis=1
    ) * (along * normal[:, ::-1] * [-1, 1]).sum(axis=1)
    target = np.clip(position + aim, 0, length)
    for step in (0, -1.7, 1.7, -3.6, 3.6, -6, 6, -9, 9, -13, 13, -17, 17):
        ids = np.flatnonzero(free & (target + step >= 0) & (target + step <= length))
        if not len(ids):
            continue
        lane = routes[ids]
        m = target[ids] + step

        def at(delta):
            return s.get_coordinates(
                s.line_interpolate_point(lane, np.clip(m + delta, 0, length[ids]))
            )

        tangent = layout.unit(at(5) - at(-5))
        valid = np.linalg.norm(tangent, axis=1) > 0.999
        if not np.any(valid):
            continue
        ids, tangent, station = ids[valid], tangent[valid], at(0)[valid]
        side = tangent[:, ::-1] * [-1, 1]
        side[(side * normal[ids]).sum(axis=1) < 0] *= -1
        new = _bearing(face[ids], side, retain, degrees)
        g = np.round(station + side * setback[ids, None], 2)
        trial = _plots(lots[ids], gates[ids], face[ids], g, new)
        ok = np.linalg.norm(g - gates[ids], axis=1) <= 38
        a, b = network.query(trial, predicate="dwithin", distance=clearance.max())
        close = s.distance(trial[a], lanes[b]) < clearance[b]
        ok[a[close]] = False
        prior = s.STRtree(current)
        accepted = s.STRtree(walks)

        def exclude(shapes, margin):
            a, b = prior.query(shapes, predicate="dwithin", distance=margin)
            ok[a[ids[a] != b]] = False
            for tree in (fixed, accepted):
                ok[tree.query(shapes, predicate="dwithin", distance=margin)[0]] = False

        exclude(trial, 0.25)
        ok[regional_roads.query(trial, "dwithin", distance=0.25)[0]] = False
        good = np.flatnonzero(ok)
        if not len(good):
            continue
        ids, g, new, trial = ids[good], g[good], new[good], trial[good]
        points = s.points(g)
        walk = s.shortest_line(points, lanes[network.nearest(points)])
        street = s.get_coordinates(s.get_point(walk, -1))
        ok = (layout.unit(g - street) * new).sum(axis=1) > 0.9
        exclude(walk, 0.32)
        # Exempt the contact at the gate itself, never a path through the yard.
        lead = s.linestrings(
            np.stack([g + 0.05 * layout.unit(street - g), street], axis=1)
        )
        ok &= s.disjoint(lead, trial)
        shift = s.linestrings(
            np.stack([centres[ids], s.get_coordinates(s.centroid(trial))], axis=1)
        )
        for tree in (network, fixed, regional_roads):
            ok[tree.query(shift, predicate="intersects")[0]] = False
        # A lower input index wins simultaneous bids. Include both walks,
        # since a later house can block an earlier walk without touching its lot.
        winners = np.flatnonzero(ok)
        parcels = s.geometrycollections(
            np.stack([trial[winners], walk[winners]], axis=1)
        )
        a, b = s.STRtree(parcels).query(parcels, predicate="dwithin", distance=0.32)
        ok[winners[a[a > b]]] = False
        chosen = ids[ok]
        dest[chosen], direction[chosen] = g[ok], new[ok]
        current[chosen], walks[chosen] = trial[ok], walk[ok]
        free[chosen] = False
    return dest, direction
