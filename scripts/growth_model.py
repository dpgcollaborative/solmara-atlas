"""Grow a second, explicitly hypothetical geography while conserving the A2 plans."""

from bisect import bisect_left
from heapq import heappop, heappush
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
import shapely as s

from address_model import random_stream

YEARS = (1949, 1979, 1999, 2014, 2026)
FOOT = {"ST-0904", "ST-0739"}
KEYS = ("ST-0907", "ST-0904", "ST-0739", "ST-0516", "ST-0649", "ST-0012")


def cohort(year):
    return bisect_left(YEARS, year)


def join_visible(starts, paths, land, obstacles, gardens=()):
    """Try visible gates, then route around corners missed by the coarse mesh."""
    walls = s.STRtree(obstacles)
    yards = s.STRtree(gardens)
    gates = [g for _, g in starts]
    index = s.STRtree(gates)
    for i, (door, gate) in enumerate(starts):
        if paths[i]:
            continue
        candidates = []
        for j in sorted(index.query(gate, predicate="dwithin", distance=75)):
            if not paths[j]:
                continue
            edge, line = paths[j]
            if len(yards.query(s.LineString([gate, gates[j]]), predicate="intersects")):
                continue
            head = s.LineString([door, gate, gates[j]])
            if not land.covers(head) or len(
                walls.query(
                    s.LineString([head.interpolate(0.0001), gate, gates[j]]),
                    predicate="intersects",
                )
            ):
                continue
            path = s.LineString([door, gate, *list(line.coords)[1:]])
            if path.is_simple:
                candidates.append((edge, path))
        if candidates:
            paths[i] = min(candidates, key=lambda pair: pair[1].length)
            continue
        if not len(yards):
            continue
        for radius, clearance in [(36, 0.18), (60, 0.025), (80, 0.001)]:
            dest = [
                j
                for j in sorted(index.query(gate, predicate="dwithin", distance=radius))
                if paths[j]
            ]
            if not dest:
                continue
            points = []
            for tree in (yards, walls):
                around = tree.query(gate, predicate="dwithin", distance=radius)
                corners = s.get_coordinates(
                    s.buffer(tree.geometries[around], clearance, join_style="mitre")
                )
                points.extend(
                    corners[
                        np.linalg.norm(corners - gate.coords[0], axis=1) < radius + 5
                    ]
                )
            corners = np.asarray(points).reshape(-1, 2)
            coords = np.vstack(
                (
                    s.get_coordinates([gate, *[gates[j] for j in dest]]),
                    np.unique(corners, axis=0),
                )
            )
            pairs = cKDTree(coords).query_pairs(radius, output_type="ndarray")
            lines = s.linestrings(coords[pairs])
            valid = s.covers(land, lines)
            for tree in (yards, walls):
                valid[tree.query(lines, predicate="intersects")[0]] = False
            graph = csr_matrix(
                (s.length(lines[valid]), pairs[valid].T), shape=(len(coords),) * 2
            )
            costs, pred = dijkstra(
                graph, directed=False, indices=0, return_predecessors=True
            )
            for at, j in enumerate(dest, 1):
                if not np.isfinite(costs[at]):
                    continue
                edge, line = paths[j]
                via = []
                while at:
                    via.append(coords[at])
                    at = pred[at]
                path = s.LineString(
                    [door, gate, *reversed(via), *list(line.coords)[2:]]
                )
                if path.is_simple:
                    candidates.append((edge, path))
            if candidates:
                paths[i] = min(candidates, key=lambda pair: pair[1].length)
                break


def served_network(lines, gates):
    """Commission a generated component only if it serves at least one yard."""
    if not lines:
        return []
    tree = s.STRtree(lines)
    i, j = tree.query(lines, predicate="dwithin", distance=0.001)
    graph = csr_matrix((np.ones(len(i)), (i, j)), shape=(len(lines),) * 2)
    _, group = connected_components(graph, directed=False)
    _, near = tree.query(gates, predicate="dwithin", distance=55)
    used = set(group[near])
    return [g for g, k in zip(lines, group, strict=True) if k in used]


def opening_dates(lines, roads, demand, earliest):
    """Find a route to an existing axis for every active branch.

    Prefer an older route before a shorter route via a later subdivision.
    Pass demand back to the junctions it depends on, then impose release dates.
    """
    if not lines:
        return []
    graph = [[] for _ in lines]
    i, j = s.STRtree(lines).query(lines, predicate="dwithin", distance=0.001)
    for a, b in zip(i, j):
        if a != b:
            graph[a].append(b)
    size = s.length(lines)
    origins = set(s.STRtree(roads).query(lines, predicate="dwithin", distance=0.001)[0])
    queue = []
    for i in sorted(origins):
        heappush(queue, (earliest[i], size[i], i, -1))
    tree = {}
    while queue:
        year, weight, i, parent = heappop(queue)
        if i in tree:
            continue
        tree[i] = (parent, year)
        for j in graph[i]:
            if j not in tree:
                heappush(queue, (max(year, earliest[j]), weight + size[j], j, i))
    if len(tree) != len(lines):
        raise ValueError(f"{len(lines) - len(tree)} isolated links")
    dates = list(demand)
    for i, (parent, year) in reversed(tree.items()):
        dates[i] = max(year, dates[i])
        if parent != -1:
            dates[parent] = min(dates[parent], dates[i])
    return dates


def protect(key, hood, parcel, source, pins):
    return bool(
        source or parcel in pins or (key == "ST-0012" and hood == "New gardens")
    )


@dataclass
class Placement:
    origin: np.ndarray
    offset: np.ndarray
    angle: float
    parent: int | None
    setback: float
    scale: float = 1.0


def matrix(angle):
    u, v = np.cos(angle), np.sin(angle)
    return np.stack((u, v, -v, u), axis=-1).reshape((*np.shape(u), 2, 2))


def place_geometry(shape, p):
    return s.transform(
        shape, lambda xy: ((xy - p.origin) * p.scale) @ matrix(p.angle) + p.offset
    )


def scales(plots, available, required, areas):
    """Reserve room between frontages in crowded areas, including later infill.

    Scale each complete compound uniformly. Never cut a roof at the boundary,
    shrink a protected site or reduce habitable area below the unit budget.
    """
    if not len(plots):
        return np.ones(0)
    factor = min(1.0, 0.22 * available / s.area(plots).sum())
    return np.sqrt(
        np.clip(np.maximum(factor, np.asarray(required) / np.asarray(areas)), 0, 1)
    )


def trim(lots, gates, groups, margin):
    """Re-cut side and rear boundaries around the same roofs and gate."""
    if not len(lots):
        return []
    corners = s.get_coordinates(lots).reshape(-1, 5, 2)[:, :4]
    centres = corners.mean(axis=1)
    front = s.get_coordinates(gates)
    segments = s.linestrings(np.stack([corners, np.roll(corners, 1, axis=1)], axis=2))
    k = s.distance(segments, np.asarray(gates)[:, None]).argmin(axis=1)
    i = np.arange(len(lots))
    axis = corners[i, k] - corners[i, k - 1]
    theta = np.arctan2(axis[:, 1], axis[:, 0])
    inward = ((centres - front)[:, None, :] @ matrix(-theta))[:, 0, 1]
    theta += np.where(inward < 0, np.pi, 0)
    coords, index = s.get_coordinates(
        [g for group in groups for g in group], return_index=True
    )
    parcel = np.repeat(i, [len(group) for group in groups])[index]
    coords = ((coords - front[parcel])[:, None, :] @ matrix(-theta)[parcel])[:, 0, :]
    start = np.flatnonzero(np.diff(parcel, prepend=-1))
    low = np.minimum(-0.4, np.minimum.reduceat(coords[:, 0], start) - margin)
    high = np.maximum(0.4, np.maximum.reduceat(coords[:, 0], start) + margin)
    rear = np.maximum.reduceat(coords[:, 1], start) + margin
    corners[:, :, 0] = np.column_stack([low, high, high, low])
    corners[:, :, 1] = np.column_stack([rear * 0, rear * 0, rear, rear])
    boxes = s.polygons(corners @ matrix(theta) + front[:, None, :])
    valid = np.minimum.reduceat(coords[:, 1], start) > 0.01
    return np.where(valid & (s.area(boxes) < s.area(lots)), boxes, lots)


def grow(
    key,
    domain,
    roads,
    roots,
    lots,
    gates,
    years,
    pattern=None,
    scale=None,
    roof_centres=None,
    suitable=None,
):
    """Offer sites in date order. Earlier placements constrain every later offer.

    Each candidate translates and rotates an entire parcel, outbuildings and
    entrances together. Early routes draw frontages. Older neighbours can
    attract a second, inward-facing yard, leaving gaps for later infill.
    """
    if not len(lots):
        return []
    rng = random_stream(key, "growth-1")
    town = pattern.urban if pattern else key in {"ST-0649", "ST-0516", "ST-0012"}
    setback = 0.95 if (pattern.foot if pattern else key in FOOT) else 2.1
    corners = s.get_coordinates(lots).reshape(-1, 5, 2)[:, :4]
    origin = corners.mean(axis=1)
    if scale is None:
        scale = np.ones(len(lots))
    local = (corners - origin[:, None, :]) * scale[:, None, None]
    if suitable is not None:
        relative = (roof_centres - origin) * scale[:, None]
    front = s.get_coordinates(gates) - origin
    angle = np.arctan2(front[:, 1], front[:, 0])
    small = (
        np.min(np.linalg.norm(local + np.roll(local, 1, axis=1), axis=2), axis=1) * 0.5
    )
    # A hamlet can be entirely off the local street grid. Its meeting
    # places still orient new doors and the gate mesh supplies the walks.
    lines = s.STRtree(roads or roots)
    centres = s.get_coordinates(roots)
    seeds = cKDTree(centres)
    a, b, c, d = domain.bounds
    s.prepare(domain)
    out = [None] * len(lots)
    placed = []
    shapes = []
    # Sort by exact year within each wave for repeatable tie breaks. No two
    # parcels in one wave can be each other's predecessor.
    for phase in range(len(YEARS)):
        todo = np.flatnonzero([cohort(y) == phase for y in years])
        todo = todo[np.argsort(years[todo], kind="stable")]
        previous = np.array(placed, dtype=int)
        old = (
            cKDTree(np.array([out[i].offset for i in previous]))
            if len(previous)
            else None
        )
        for attempt in range(60):
            if not len(todo):
                break
            # Propose more than one alternative per vacant home, particularly
            # towards the end when available land consists of small remnants.
            total = min(170000, max(6000, int(len(todo) * (7 + min(75, attempt * 6)))))
            xy = rng.uniform([a, b], [c, d], (total, 2))
            xy = xy[s.contains_xy(domain, xy[:, 0], xy[:, 1])]
            if not len(xy):
                continue
            occupied = s.STRtree(shapes)
            if placed:
                tree = cKDTree([out[i].offset for i in placed])
                xy = xy[tree.query(xy)[0] > small.min() * (1.9 if attempt < 4 else 1.6)]
            if not len(xy):
                continue
            points = s.points(xy)
            near = lines.geometries[lines.nearest(points)]
            target = s.get_coordinates(s.get_point(s.shortest_line(points, near), -1))
            delta = target - xy
            distance = np.linalg.norm(delta, axis=1)
            priority = seeds.query(xy)[0]
            # Frontage gives way to deep rear courts as land fills up.
            score = (
                0.8
                if phase == 0
                else 0.19
                if phase == 1
                else 0.043
                if phase == 2
                else 0.009
            ) * priority
            parent = np.full(len(xy), -1, dtype=int)
            if old:
                reach, idx = old.query(xy)
                side = (
                    (reach < (34 if town else 54))
                    & (distance > 14)
                    & (rng.random(len(xy)) < (0.64 if town else 0.83))
                )
                parent[side] = previous[idx[side]]
                delta[side] = old.data[idx[side]] - xy[side]
                score += np.minimum(reach, 150) * (0.42 if phase in (2, 4) else 0.19)
                score[side] -= 6
            score += distance * np.where(parent < 0, 0.98, 0.28)
            # Pockets of unbuilt garden survive between the first hamlets.
            score += rng.exponential(10 if town else 17, len(xy))
            if attempt > 2:
                # When the accessible frontages fill up, look farther afield.
                score += rng.uniform(0, 120 * attempt, len(xy))
            valid = np.flatnonzero(distance > setback + small.min() * 0.94)
            pick = valid[
                np.argsort(score[valid], kind="stable")[
                    : max(1200, len(todo) * (3 + min(15, attempt * 2)))
                ]
            ]
            if not len(pick):
                continue
            ids = np.resize(rng.permutation(todo), len(pick))
            direction = np.arctan2(delta[pick, 1], delta[pick, 0])
            turn = (
                direction
                - angle[ids]
                + rng.normal(0, 0.085 if town else 0.17, len(ids))
            )
            rings = s.polygons(local[ids] @ matrix(turn) + xy[pick, None, :])
            ok = s.covers(domain, rings)
            ok[lines.query(rings, predicate="dwithin", distance=setback)[0]] = False
            if placed:
                ok[occupied.query(rings, predicate="intersects")[0]] = False
            eligible = np.flatnonzero(ok)
            if suitable is not None and len(eligible):
                offset = (relative[ids[eligible], None, :] @ matrix(turn[eligible]))[
                    :, 0, :
                ]
                eligible = eligible[suitable(xy[pick[eligible]] + offset)]
            if not len(eligible):
                continue
            batch = rings[eligible]
            # Greedy independent set over the exact intersections. Do not lose
            # homes when two proposals compete for the same piece of ground.
            left, right = s.STRtree(batch).query(batch, predicate="intersects")
            offsets = np.r_[0, np.cumsum(np.bincount(left, minlength=len(batch)))]
            blocked = np.zeros(len(batch), bool)
            for k, j in enumerate(eligible):
                i = ids[j]
                if blocked[k] or out[i] is not None:
                    continue
                blocked[right[offsets[k] : offsets[k + 1]]] = True
                u = pick[j]
                out[i] = Placement(
                    origin[i],
                    xy[u],
                    float(turn[j]),
                    int(parent[u]) if parent[u] >= 0 else None,
                    float(distance[u]),
                    float(scale[i]),
                )
                shapes.append(batch[k])
                placed.append(i)
            todo = [i for i in todo if out[i] is None]
        if len(todo):
            raise ValueError(f"{key} has {len(todo)} unplaced sites at {YEARS[phase]}")
    return out
