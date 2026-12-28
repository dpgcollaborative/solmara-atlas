"""Illustrative gate-to-street approaches for the Navaro design study.

Coordinates are projected metres. A path describes a clear line on the plan.
Grade, rights of way, surface and accessible width are outside the model.
"""

import numpy as np
import shapely as s
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import Delaunay, cKDTree

# The centimetre tile can put a gate just inside its own yard. Restrict
# tolerance to that yard and the first four centimetres of the first leg.
GATE_EPSILON = 0.04
# Prefer the wider turn. The tighter pass only tests a line of sight for
# gates still blocked, without inferring any minimum usable passage width.
PASSAGE_OFFSETS = (0.55, 0.16)
MAX_LEG = 80
MAX_WALK = 180


def _clear(a, b, forbidden, owner=None):
    segments = s.linestrings(np.stack([a, b], axis=1))
    i, j = forbidden.query(segments, predicate="intersects")
    good = np.ones(len(a), dtype=bool)
    if owner is not None:
        own = j == owner[i]
        good[i[~own]] = False
        k = i[own]
        vector = b[k] - a[k]
        length = np.linalg.norm(vector, axis=1)
        fraction = GATE_EPSILON / np.maximum(length, GATE_EPSILON)
        trimmed = s.linestrings(
            np.stack([a[k] + vector * fraction[:, None], b[k]], axis=1)
        )
        good[k[s.intersects(trimmed, forbidden.geometries[owner[k]])]] = False
    else:
        good[i] = False
    return good


def _frontages(xy, streets, forbidden, owners=None):
    points = s.points(xy)
    i, j = streets.query_nearest(points, max_distance=MAX_LEG, all_matches=False)
    end = s.get_coordinates(
        s.get_point(s.shortest_line(points[i], streets.geometries[j]), -1)
    )
    ok = _clear(xy[i], end, forbidden, None if owners is None else owners[i])
    return i[ok], end[ok]


def _passages(forbidden, streets, obstacles, offset):
    # Offset corners provide space to walk around a plot. A single shared
    # shortest-path tree gives neighbouring yards the same onward passage.
    shapes = s.buffer(obstacles, offset, join_style="mitre")
    xy = np.unique(s.get_coordinates(shapes), axis=0)
    keep = np.ones(len(xy), bool)
    keep[forbidden.query(s.points(xy), predicate="intersects")[0]] = False
    xy = xy[keep]
    exits, landings = _frontages(xy, streets, forbidden)
    if not len(exits):
        return None

    # Centre the projected coordinates before triangulating narrow alleys.
    relative = xy - xy[0]
    if len(xy) < 3 or np.linalg.matrix_rank(relative) < 2:
        i = np.arange(len(xy) - 1)
        j = i + 1
    else:
        offset, j = Delaunay(relative).vertex_neighbor_vertices
        i = np.repeat(np.arange(len(xy)), np.diff(offset))
        short = (i < j) & (np.linalg.norm(xy[i] - xy[j], axis=1) <= MAX_LEG)
        i, j = i[short], j[short]
    clear = _clear(xy[i], xy[j], forbidden)
    i, j = i[clear], j[clear]
    root = len(xy)
    # A small price per link breaks ties in favour of fewer changes of direction.
    costs = np.r_[
        np.linalg.norm(xy[i] - xy[j], axis=1) + 0.7,
        np.linalg.norm(xy[exits] - landings, axis=1),
    ]
    graph = csr_matrix(
        (costs, (np.r_[i, exits], np.r_[j, np.full(len(exits), root)])),
        shape=(root + 1, root + 1),
    )
    cost, parent = dijkstra(
        graph, directed=False, indices=root, return_predecessors=True, limit=MAX_WALK
    )
    ends = np.empty_like(xy)
    ends[exits] = landings
    return xy, parent, cost, ends


def _indirect(gates, remaining, forbidden, streets, paths, offset):
    obstacles = forbidden.geometries
    if offset != PASSAGE_OFFSETS[0]:
        _, near = forbidden.query(
            s.points(gates[remaining]), predicate="dwithin", distance=MAX_WALK
        )
        obstacles = obstacles[np.unique(near)]
    mesh = _passages(forbidden, streets, obstacles, offset)
    if mesh is None:
        return
    xy, parent, cost, ends = mesh
    # A shallow first turn from a rounded gate can spend more than four
    # centimetres inside its yard. Offer a second start just outside the wall,
    # after checking that the little exit spur itself clears every other lot.
    points = s.points(gates[remaining])
    inside = remaining[s.contains(forbidden.geometries[remaining], points)]
    nearest_wall = s.shortest_line(
        s.points(gates[inside]), s.boundary(forbidden.geometries[inside])
    )
    direction = s.get_coordinates(s.get_point(nearest_wall, -1)) - gates[inside]
    depth = np.linalg.norm(direction, axis=1)
    step = (GATE_EPSILON * 0.75) / np.maximum(depth, 1e-10)
    outside = gates[inside] + direction * step[:, None]
    valid = (depth < GATE_EPSILON * 0.75) & _clear(
        gates[inside], outside, forbidden, inside
    )
    starts = np.vstack([gates[remaining], outside[valid]])
    ids = np.r_[remaining, inside[valid]]
    distance, nearest = cKDTree(xy).query(starts, k=18, distance_upper_bound=MAX_LEG)
    row, col = np.where(distance + cost[nearest] <= MAX_WALK)
    gate, corner = ids[row], nearest[row, col]
    extra = row >= len(remaining)
    clear = _clear(starts[row], xy[corner], forbidden, np.where(extra, -1, gate))
    totals = distance[row, col] + cost[corner] + extra * 0.7
    order = np.lexsort((corner, totals, gate))
    for k in order[clear[order]]:
        a = gate[k]
        if paths[a]:
            continue
        walk = [gates[a].tolist()]
        if extra[k]:
            walk.append(starts[row[k]].tolist())
        n = corner[k]
        while True:
            walk.append(xy[n].tolist())
            if parent[n] == len(xy):
                walk.append(ends[n].tolist())
                break
            n = parent[n]
        if s.LineString(walk).is_simple:
            paths[a] = walk


def approaches(gates, lots, lanes, barriers):
    """Return one polyline per gate and the indices with no clear short route.

    Each gate belongs to lots[i]. Barriers and other lots are hard exclusions.
    Empty paths record where the model found no route.
    """
    gates = np.asarray(gates, dtype=float)
    paths = [[] for _ in gates]
    if not len(gates) or not len(lanes):
        return paths, list(range(len(gates)))
    streets = s.STRtree(lanes)
    forbidden = s.STRtree([*lots, *barriers])
    indices = np.arange(len(gates))
    direct, ends = _frontages(gates, streets, forbidden, indices)
    for i, end in zip(direct, ends, strict=True):
        paths[i] = [gates[i].tolist(), end.tolist()]
    pending = np.setdiff1d(indices, direct, assume_unique=True)
    if len(pending):
        # The nearest street may be behind the house. Check other frontages
        # before assigning a longer shared passage around the block.
        points = s.points(gates[pending])
        i, j = streets.query(points, predicate="dwithin", distance=30)
        starts = pending[i]
        ends = s.get_coordinates(
            s.get_point(s.shortest_line(points[i], streets.geometries[j]), -1)
        )
        clear = _clear(gates[starts], ends, forbidden, starts)
        order = np.lexsort((j, np.linalg.norm(gates[starts] - ends, axis=1), starts))
        for k in order[clear[order]]:
            a = starts[k]
            if not paths[a]:
                paths[a] = [gates[a].tolist(), ends[k].tolist()]
        for offset in PASSAGE_OFFSETS:
            pending = np.asarray([i for i in pending if not paths[i]], dtype=int)
            if not len(pending):
                break
            _indirect(gates, pending, forbidden, streets, paths, offset)
    return paths, [i for i, path in enumerate(paths) if not path]
