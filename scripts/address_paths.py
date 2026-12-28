"""Estimate shared walking links in a single settlement on a metric grid.

Use a sparse mesh in open space and explicitly connect the centre lines of
proposed lanes. Search once from the public network back to all gates. This
models shared routes, not legal rights of way or surveyed street geometry.
"""

import numpy as np
import shapely as geo
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import Delaunay

# Along a proposed lane, accept up to 1 / 0.6 times the open-ground distance.
LANE_COST = 0.6
GRID = 45
LEG = 90
CLEARANCE = 0.75


def _lines(start, end):
    return geo.linestrings(np.stack([start, end], axis=1))


def _visible(segments, land, obstacles):
    valid = geo.covers(land, segments)
    valid[obstacles.query(segments, predicate="intersects")[0]] = False
    return valid


def _lane_mesh(lanes, gates, roads):
    if not len(lanes):
        return np.empty((0, 2)), np.empty((0, 2), dtype=int)
    # Split at both lane junctions and exact road crossings. A public road
    # coincident with part of a proposed lane is already a destination.
    _, contacts = roads.query(lanes, predicate="intersects")
    network = geo.union_all(lanes)
    if len(contacts):
        network -= geo.union_all(roads.geometries[np.unique(contacts)])
    parts = geo.get_parts(network)
    if not len(parts) or geo.is_empty(network):
        return np.empty((0, 2)), np.empty((0, 2), dtype=int)
    xy, group = geo.get_coordinates(geo.segmentize(parts, 15), return_index=True)
    # Insert near-perpendicular gate approaches as junctions. Keep each block
    # in order along its lane, even when the centre line curves.
    points = geo.points(gates)
    i, j = geo.STRtree(parts).query_nearest(points, max_distance=30, all_matches=False)
    locations = geo.line_locate_point(parts[j], points[i])
    snaps = geo.get_coordinates(geo.line_interpolate_point(parts[j], locations))
    dist = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    dist -= dist[np.flatnonzero(np.r_[True, np.diff(group) != 0])][group]
    order = np.lexsort((np.r_[dist, locations], np.r_[group, j]))
    block = np.r_[group, j][order]
    k = order + len(gates)
    along = np.column_stack((k[:-1], k[1:]))[np.diff(block) == 0]
    across = np.column_stack((i, np.arange(len(i)) + len(gates) + len(xy)))
    return np.vstack([xy, snaps]), np.vstack([along, across])


def _mesh(starts, gates, buildings, land, barriers, lanes, roads, margin):
    lane, connections = _lane_mesh(lanes, gates, roads)
    # Offset corners give a route around buildings, banks and ends of streams.
    # A coarse grid bridges open fields beyond the settlement.
    lo = np.floor(gates.min(axis=0) / GRID).astype(int) - margin
    hi = np.ceil(gates.max(axis=0) / GRID).astype(int) + margin + 1
    grid = np.indices(hi - lo).reshape(2, -1).T
    local = geo.clip_by_rect(land, *(lo * GRID), *(hi * GRID))
    bank = geo.get_coordinates(geo.buffer(local, -CLEARANCE, join_style="mitre"))
    pads = geo.get_coordinates(
        geo.buffer([*buildings, *barriers], CLEARANCE, join_style="mitre")
    )
    # Corner doors sometimes point straight through an offset wall vertex.
    # Leave that vertex out, so a walk cannot double back along its own spur.
    _, backtrack = geo.STRtree(geo.points(pads)).query(
        _lines(starts, gates), predicate="dwithin", distance=0.1
    )
    pads = np.delete(pads, backtrack, axis=0)
    xy, inverse = np.unique(
        np.vstack([gates, lane, pads, bank, (grid + lo) * GRID]),
        axis=0,
        return_inverse=True,
    )
    # Subtract the UTM origin before triangulation to preserve small gaps.
    tri = Delaunay(xy - xy[0])
    offset, j = tri.vertex_neighbor_vertices
    i = np.repeat(np.arange(len(xy)), np.diff(offset))
    pairs = np.column_stack((i[i < j], j[i < j]))
    # Add the entire lane skeleton, including pieces missing from Delaunay.
    links = np.sort(inverse[connections], axis=1)
    links = links[links[:, 0] != links[:, 1]]
    pairs, first = np.unique(np.vstack([links, pairs]), axis=0, return_index=True)
    return xy, inverse[: len(gates)], pairs.T, first < len(links)


def _search(xy, pairs, lane, roads, land, obstacles):
    i, j = pairs
    length = np.linalg.norm(xy[i] - xy[j], axis=1)
    keep = np.flatnonzero(length <= LEG)
    segments = _lines(xy[i[keep]], xy[j[keep]])
    keep = keep[_visible(segments, land, obstacles)]
    costs = length[keep] * np.where(lane[keep], LANE_COST, 1)
    # Every visible projection onto a public edge is a possible entry.
    points = geo.points(xy)
    origin, road = roads.query(points, predicate="dwithin", distance=LEG)
    targets = roads.geometries[road]
    along = geo.line_locate_point(targets, points[origin])
    join = geo.get_coordinates(geo.line_interpolate_point(targets, along))
    dist = np.linalg.norm(join - xy[origin], axis=1)
    valid = _visible(_lines(xy[origin], join), land, obstacles)
    valid |= (dist < 1e-8) & _visible(points[origin], land, obstacles)
    order = np.lexsort((road, dist, origin))
    order = order[valid[order]]
    best = order[np.flatnonzero(np.diff(origin[order], prepend=-1))]
    # A synthetic vertex joins all road projections. One search yields shared
    # tails and a single walkable network edge for each connected gate.
    root = len(xy)
    graph = csr_matrix(
        (
            np.r_[costs, dist[best]],
            (np.r_[i[keep], origin[best]], np.r_[j[keep], np.full(len(best), root)]),
        ),
        shape=(root + 1, root + 1),
    )
    _, pred = dijkstra(graph, directed=False, indices=root, return_predecessors=True)
    exits = dict(zip(origin[best], best, strict=True))
    return pred, exits, join, road


def route(doors, buildings, edges, land, barriers, lanes, *, junctions=(), margin=6):
    """Return one (public edge ID, LineString) or None per door in input order.

    All inputs use metres in the same CRS. The first buildings correspond to
    (door, gate) Point pairs. Repeat the building for additional doors. Include
    nearby buildings without entrances at the end. Supply eligible (ID, line)
    pairs only. Watercourses, lakes and land boundaries are hard constraints.
    None means unresolved in this mesh, never proof that access is impossible.
    """
    # Lane junctions follow the doors and start directly on the public side.
    # Their two equal coordinates distinguish them from private yard spurs.
    door_count = len(doors)
    doors = [*doors, *junctions]
    paths = [None] * len(doors)
    if not len(doors) or not len(edges):
        return paths
    starts, gates = map(geo.get_coordinates, zip(*doors, strict=True))
    obstacles = geo.STRtree([*buildings, *barriers])
    geo.prepare(land)
    # A door interpolated along a wall can be a floating point epsilon inside.
    # Check the whole spur apart from the first tenth of a millimetre.
    delta = gates - starts
    distance = np.linalg.norm(delta, axis=1)
    outside = starts + delta * (0.0001 / np.maximum(distance, 0.0001))[:, None]
    valid = (distance > 0.0001) & _visible(_lines(outside, gates), land, obstacles)
    if junctions:
        valid[door_count:] = _visible(geo.points(gates[door_count:]), land, obstacles)
    valid &= geo.covers(land, geo.points(starts))
    if not valid.any():
        return paths
    roads = geo.STRtree([line for _, line in edges])
    xy, sources, pairs, lane = _mesh(
        starts, gates, buildings, land, barriers, lanes, roads, margin
    )
    pred, exits, join, road = _search(xy, pairs, lane, roads, land, obstacles)

    def candidate(k, at):
        if pred[at] < 0:
            return None
        walk = [at]
        while pred[at] != len(xy):
            at = pred[at]
            walk.append(at)
        end = exits[at]
        coords = np.vstack([starts[k], gates[k], xy[walk], join[end]])
        path = geo.remove_repeated_points(geo.LineString(coords), tolerance=1e-8)
        if path.is_simple:
            return edges[road[end]][0], path
        return None

    for k in np.flatnonzero(valid):
        at = sources[k]
        paths[k] = candidate(k, at)
        if paths[k] or pred[at] < 0:
            continue
        # The shortest walk from a gate can cross the private spur on its
        # way back. Try a visible neighbouring mesh vertex for the first turn.
        options = []
        # Nearby vertices can be visible even when the triangulation omits
        # a direct edge. Keep these alternate turns within one grid cell.
        nearby = np.flatnonzero(np.sum((xy - xy[at]) ** 2, axis=1) <= GRID**2)
        for other in nearby:
            if other == at:
                continue
            leg = geo.LineString([xy[at], xy[other]])
            if leg.length <= LEG and _visible([leg], land, obstacles)[0]:
                item = candidate(k, other)
                if item:
                    options.append(item)
        if options:
            paths[k] = min(options, key=lambda item: item[1].length)
    return paths
