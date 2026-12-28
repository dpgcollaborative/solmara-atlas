"""Short infill streets and footways proposed between existing junctions."""

import math
import numpy as np
import shapely as s
import navaro_layout as layout
from scipy.ndimage import distance_transform_edt
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra


def thread_lane(start, end, blocked):
    """Find a corridor between yards, rewarding clearance and short alignments.

    The search grid is local to the proposal and aligned with its two ends.
    Check the simplified polyline against exact ground footprints afterwards.
    """
    straight = s.LineString([start, end])
    length = straight.length
    if length < 1 or length > 255:
        return None
    if not len(blocked.query(straight, predicate="dwithin", distance=2.9)):
        return straight
    x_axis = (end - start) / length
    y_axis = np.array([-x_axis[1], x_axis[0]])
    basis = np.array([x_axis, y_axis])
    nx = math.ceil(length / 0.82)
    step = length / nx
    margin = math.ceil(min(34.0, 0.21 * length + 10) / step)
    # Burn obstacles only in their local extent, including large and concave parks.
    free = np.ones((nx + 1, 2 * margin + 1), bool)
    ids = blocked.query(straight, predicate="dwithin", distance=margin * step + 4)
    for k in ids:
        item = blocked.geometries[k]
        local = (s.get_coordinates(item) - start) @ basis.T / step + [0, margin]
        i, j = np.maximum(0, np.floor(local.min(axis=0)).astype(int) - 1)
        m, n = np.minimum(free.shape, np.ceil(local.max(axis=0)).astype(int) + 2)
        if i >= m or j >= n:
            continue
        uv = np.mgrid[i:m, j:n].reshape(2, -1).T
        points = (uv - [0, margin]) @ basis * step + start
        free[i:m, j:n] &= ~s.intersects_xy(item, points[:, 0], points[:, 1]).reshape(
            m - i, n - j
        )
    distance = distance_transform_edt(free) * step
    cost = (
        1.0
        + 2.6 * np.maximum(0, (3.8 - distance) / 3.8) ** 2
        + 0.38 * (np.arange(-margin, margin + 1) / margin) ** 2
    )
    cost[distance < 1.08] = np.inf
    origin = margin
    target = cost.size - 1 - margin
    ids = np.arange(cost.size).reshape(cost.shape)
    edges = []
    for a, b, w in [
        (ids[:-1], ids[1:], 1),
        (ids[:, :-1], ids[:, 1:], 1),
        (ids[:-1, :-1], ids[1:, 1:], math.sqrt(2)),
        (ids[:-1, 1:], ids[1:, :-1], math.sqrt(2)),
    ]:
        a, b = a.ravel(), b.ravel()
        values = (cost.flat[a] + cost.flat[b]) * (w / 2)
        valid = np.isfinite(values)
        edges.append((a[valid], b[valid], values[valid]))
    a, b, values = map(np.concatenate, zip(*edges))
    graph = csr_matrix((values, (a, b)), shape=(cost.size, cost.size))
    distances, previous = dijkstra(
        graph, directed=False, indices=origin, return_predecessors=True
    )
    if not np.isfinite(distances[target]):
        return None
    route = [target]
    while route[-1] != origin:
        route.append(previous[route[-1]])
    grid = np.array(np.unravel_index(route[::-1], cost.shape)).T
    points = (grid - [0, margin]) @ basis * step + start
    points[0] = start
    points[-1] = end
    base = s.LineString(points)
    winner = None
    best = float("inf")
    for tolerance in (4.8, 2.4, 1.4, 0.85, 0.58, 0.32):
        line = base.simplify(tolerance)
        if line.length > 1.41 * length or not line.is_simple:
            continue
        clearance = blocked.geometries[blocked.nearest(line)].distance(line)
        if clearance < 0.62:
            continue
        score = line.length + len(line.coords) * 0.78 - 5 * min(clearance, 2.85)
        if score < best:
            best = score
            winner = line
    return winner


def connect(lanes, proposal, blocked):
    """Snap both ends back to real centrelines, reject isolated fragments."""
    network = lanes if isinstance(lanes, s.STRtree) else s.STRtree(lanes)
    tips = s.points(proposal)
    if not len(network.geometries):
        return None
    closest = network.nearest(tips)
    if closest[0] == closest[1]:
        return None
    snap = s.get_coordinates(
        s.get_point(s.shortest_line(tips, network.geometries[closest]), -1)
    )
    if len(snap) != 2 or np.max(np.linalg.norm(snap - proposal, axis=1)) > 5:
        return None
    line = thread_lane(snap[0], snap[1], blocked)
    if line is None:
        return None
    # Short crossings are allowed. Parallel duplicates create unreadable slivers.
    middle = s.line_interpolate_point(line, np.arange(7, line.length - 6, 4))
    if not len(middle):
        return None
    dist = s.distance(network.geometries[network.nearest(middle)], middle)
    return line if np.mean(dist < 6) < 0.12 and dist.max() > 10 else None


def boulevards(lanes, links, reserved, land):
    """Connect authored streets to identified junctions without shifting either end.

    Corrections of just a few metres handle rounded local design coordinates.
    If the original geography changes, require another review of the affected
    alignments rather than silently carrying forward a disconnected road.
    """
    base = s.STRtree(lanes)
    guard = s.STRtree(reserved)
    roads = []
    for link in links:
        ends = s.points([link[0], link[-1]])
        nearest = base.geometries[base.nearest(ends)]
        if roads:
            additions = s.STRtree(roads)
            more = additions.geometries[additions.nearest(ends)]
            nearest = np.where(
                s.distance(more, ends) < s.distance(nearest, ends), more, nearest
            )
        if max(s.distance(ends, nearest)) > 4.5:
            raise ValueError(f"Unable to connect proposed street {link}")
        a, b = s.get_coordinates(s.get_point(s.shortest_line(ends, nearest), -1))
        line = s.LineString([a, *link[1:-1], b])
        if (
            not line.is_simple
            or line.length < 16
            or not s.contains(land, line)
            or len(guard.query(line, predicate="dwithin", distance=2.7))
        ):
            raise ValueError(f"Recheck proposed street against protected sites {link}")
        roads.append(line)
    return roads


def olive(city, origin):
    """Continue existing port axes, including Olive Road and Mango Walk.

    Design coordinates are metres along and across the long façades either
    side of Old Wind Mews. Each new through street meets an existing one.
    """
    plan = [
        [(-193, -14.8), (-186.6, 154.3)],
        [(20, 4.4), (-192.5, 4.4)],
        [(40.2, -53), (-163, -58.7)],
        [(-217, 34.7), (-191.4, 34.7)],
        [(-224, 65), (96, 68)],
        [(-24.9, 114.5), (-23, -181)],
        [(-24.9, 114.5), (-26, 173)],
        [(-109, 162.6), (-109, -169)],
        [(32.2, 142.6), (29, 67.4), (20, 4.4)],
        [(20, 4.4), (40.2, -53)],
        [(40.2, -53), (40.2, -178)],
        [(-192, -135), (-161, -118), (102, -113), (141.6, -78.8)],
        [(-163, -58.7), (-161, -118), (-162, -187)],
        [(86, 43.3), (145.1, 52.1)],
        [(145.1, 52.1), (169.7, 0.6)],
        [(167.9, -136), (141.6, -78.8)],
    ]
    angle = math.radians(-5.19)
    u = math.cos(angle)
    v = math.sin(angle)
    basis = np.array([[u, v], [-v, u]])
    links = [np.array(p) @ basis + origin for p in plan]
    return boulevards(
        city.lanes, links, [*city.exclusions, *city.lots[city.locked]], city.land
    )


def avenues(c, origin):
    """Continue the streets at the three largest gaps and the Tamarind court."""
    # The long gaps between the registered waterfront offices already form
    # a street pattern. Join them to Port Avenue and Old Kestrel Court.
    quay = [
        [[-201, 18], [-189, 34], [-182, 40], [170, 40], [168, 214]],
        [[-187, 73], [169, 73]],
        [[-14, 101], [169, 101]],
        [[-215, 136], [169, 136]],
        [[-201, 182], [168, 182]],
        [[67, 101], [67, 182]],
        [[140, 101], [140, 182]],
        [[-107, 87], [-107, 136], [-106, 182]],
        [[-217, -3], [106, -3], [106, 40]],
        [[-232, -39], [67, -39], [67, -3]],
        [[-38, -3], [-38, 40]],
        [[5, -3], [5, 40]],
        [[-109, -3], [-109, 40]],
        [[64, 40], [64, 73]],
        [[-95, 40], [-95, 73]],
        [[8, -3], [8, -39]],
        [[-91, -3], [-91, -39]],
        [[-196, -109], [-159, -100], [-64, -93], [8, -82], [8, -39]],
        [[-91, -39], [-91, -95]],
        [[-42, -39], [-42, -90]],
        [[46, 73], [46, 101]],
        [[91, 73], [91, 101]],
        [[-68, 87], [-68, 136]],
    ]
    # Keep the registration garden, hospital road and bank walk in place.
    centre = [
        [[-79, -6], [-20, -12], [70, -33]],
        [[-64, 89], [-67, 17]],
        [[35, -76], [6, -87], [-113, -76]],
        [[-79, -6], [-76, -76]],
        [[-20, -12], [-28, 16]],
        [[-20, -12], [-15, -85]],
    ]
    court = [[[17, -12], [-16, -19], [-11, 45]]]
    protected = [
        *c.barriers,
        c.walk.buffer(1.3),
        *[s.Point(pt).buffer(3) for pt in c.context["sites"]],
        *c.lots[c.locked],
    ]
    result = olive(c, origin)
    for links, at, degrees in [
        (quay, (407800, 8881220), -5.19),
        (centre, (407180, 8881520), 0),
        (court, (404460, 8880090), 0),
    ]:
        angle = math.radians(degrees)
        u = math.cos(angle)
        v = math.sin(angle)
        group = [np.array(points) @ [[u, v], [-v, u]] + at for points in links]
        result.extend(boulevards(c.lanes, group, protected, c.land))
    return result


def passages(c, p):
    """Connect nearby lane ends with footways, not additional vehicle roads.

    Only bridge a gap in an inhabited block. Stay on land. Require a clear
    continuation from the first street and never cut through an existing
    private yard, park, river buffer, guided walk or travel corridor.
    """
    typed = np.flatnonzero(c.types == "lane")
    ends = np.r_[s.get_point(c.lanes[typed], 0), s.get_point(c.lanes[typed], -1)]
    i, j = p.network.query(ends, predicate="dwithin", distance=2.1)
    dead = np.flatnonzero(np.bincount(i, minlength=len(ends)) == 1)
    guards = s.STRtree([*p.lots, *c.exclusions])
    allowed = s.STRtree(c.lanes[typed])
    taken = []
    passages = []
    for j in dead:
        start = ends[j]
        if taken and s.distance(start, s.points(taken)).min() < 18:
            continue
        origin = typed[j % len(typed)]
        where = 9 if j < len(typed) else max(0.01, c.lanes[origin].length - 9)
        a = np.array(start.coords[0])
        towards = layout.unit(
            a - np.asarray(s.line_interpolate_point(c.lanes[origin], where).coords[0])
        )
        if len(guards.query(start, predicate="dwithin", distance=1.1)):
            continue
        choices = []
        for k in sorted(allowed.query(start, predicate="dwithin", distance=124)):
            destination = allowed.geometries[k]
            if start.distance(destination) < 28:
                continue
            b = np.array(s.shortest_line(start, destination).coords[-1])
            forward = layout.unit(b - a) @ towards
            if forward < 0.54:
                continue
            choices.append((np.linalg.norm(b - a) - 31 * forward, int(k), b))
        for _, k, b in sorted(choices)[:3]:
            if taken and s.distance(s.Point(b), s.points(taken)).min() < 16:
                continue
            through = connect(p.network, [a, b], guards)
            if through is None or not c.land.contains(through):
                continue
            zone = s.line_interpolate_point(
                through, np.arange(7, through.length - 6, 5)
            )
            if np.min(s.distance(zone, p.lanes[p.network.nearest(zone)])) < 3:
                continue
            if len(guards.query(through, predicate="dwithin", distance=1.05)):
                continue
            if passages and s.distance(through, passages).min() < 10:
                continue
            around = guards.query(through, predicate="dwithin", distance=17)
            if np.sum(around < len(p.lots)) < 4:
                continue
            passages.append(through)
            taken.extend([a, b])
            break
    return passages
