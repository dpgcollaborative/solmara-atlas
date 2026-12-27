"""Trace synthetic streets between successive centres and local junctions.

The mesh supplies possible links, not land titles or surveyed roads. Existing
regional axes remain separate. Only centre lines on the supplied clear ground
are returned, in UTM metres. The caller handles gaps between land fragments.
"""

import numpy as np
import shapely as s
from scipy.ndimage import map_coordinates
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra, minimum_spanning_tree
from scipy.spatial import Delaunay


def _frame(hill, ground, roads, gradient, rng):
    """Orient the long axis along contours, a through road or the long shore."""
    x0, y0, x1, y1 = ground.bounds
    x, y = np.meshgrid(np.linspace(x0, x1, 13), np.linspace(y0, y1, 13))
    z = gradient(x.ravel(), y.ravel())
    ok = np.isfinite(z)
    if ok.sum() > 5:
        plane = np.column_stack(
            [x.ravel() - x.mean(), y.ravel() - y.mean(), np.ones(x.size)]
        )
        dx, dy, _ = np.linalg.lstsq(plane[ok], z[ok], rcond=None)[0]
        if np.hypot(dx, dy) > (0.008 if hill else 0.06):
            return np.arctan2(-dx, dy)
    axes = list(s.get_parts(s.intersection(roads, ground))) if roads else []
    if not axes:
        hull = s.get_coordinates(ground.convex_hull)
        dx, dy = np.linalg.eigh(np.cov(hull[:-1].T)).eigenvectors[:, -1]
    else:
        dx, dy = np.subtract(*s.get_coordinates(max(axes, key=s.length))[[-1, 0]])
    return np.arctan2(dy, dx) + rng.uniform(-0.19, 0.19)


def _junctions(ground, roads, roots, gradient, rng, urban, hill, spacing, bearing):
    """Warp neighbouring fields together before adding individual deviations."""
    theta = (
        bearing if bearing is not None else _frame(hill, ground, roads, gradient, rng)
    )
    c, t = np.cos(theta), np.sin(theta)
    basis = np.array([[c, t], [-t, c]])
    origin = s.get_coordinates(ground.centroid)[0]
    bounds = (s.get_coordinates(ground.envelope) - origin) @ basis.T
    along, across = spacing
    u, v = np.meshgrid(
        *[
            np.arange(low - step, high + step, step) + rng.uniform(0, step)
            for low, high, step in zip(bounds.min(0), bounds.max(0), [along, across])
        ]
    )
    field = np.indices(u.shape, dtype=float) / (5 if urban else 3.5)
    size = tuple(np.ceil(field[:, -1, -1]).astype(int) + 2)
    for axis, step in [(u, along), (v, across)]:
        axis += step * (
            map_coordinates(rng.normal(size=size), field, mode="nearest")
            * (0.25 if urban else 0.39)
            + rng.uniform(-0.1 if urban else -0.19, 0.1 if urban else 0.19, axis.shape)
        )
    xy = np.column_stack([u.ravel(), v.ravel()]) @ basis + origin
    if hill:
        # Ease each terrace towards a common elevation. Keep some variation
        # and a finite displacement where the slope reverses or data end.
        z = gradient(*xy.T).reshape(u.shape)
        valid = np.isfinite(z)
        count = valid.sum(1, keepdims=True)
        level = np.where(valid, z, 0).sum(1, keepdims=True) / np.maximum(1, count)
        rise = np.gradient(z, axis=0)
        shift = (level - z) / np.maximum(rise, 3.0)
        xy += (
            np.clip(np.nan_to_num(shift), -0.46, 0.46).reshape(-1, 1)
            * across
            * basis[1]
        )
    xy = xy[s.contains_xy(ground, *xy.T)]
    # Retain exact old junctions where possible. If a centre is protected
    # (as at the square), root the graph at the nearest eligible junction.
    anchors = []
    for x, y in s.get_coordinates(roots):
        if not s.contains_xy(ground, x, y):
            continue
        if all(np.hypot(x - a, y - b) >= 28 for a, b in anchors):
            anchors.append((x, y))
            xy = xy[np.hypot(xy[:, 0] - x, xy[:, 1] - y) >= 31]
    return np.vstack([xy, anchors]) if anchors else xy


def _bends(ground, xy, pairs):
    """Try either side of an occupied frontage before omitting a link."""
    clear = s.covers(ground, s.linestrings(xy[pairs]))
    bends = {}
    t = np.linspace(0, 1, 9)[None, :, None]
    for offset in (7, -7, 14, -14, 21, -21):
        trial = np.flatnonzero(~clear)
        if not len(trial):
            break
        a, b = pairs[trial].T
        delta = xy[b] - xy[a]
        normal = delta[:, ::-1] * [-1, 1]
        length = np.linalg.norm(delta, axis=1)
        shift = normal * np.clip(offset / length, -0.26, 0.26)[:, None]
        arc = xy[a, None] + t * delta[:, None] + 4 * t * (1 - t) * shift[:, None]
        arc[:, -1] = xy[b]
        ok = s.covers(ground, s.linestrings(arc))
        clear[trial[ok]] = True
        for i, j, coords in zip(a[ok], b[ok], arc[ok]):
            bends[i, j] = coords
            bends[j, i] = coords[::-1]
    return pairs[clear], bends


def _links(hill, ground, xy, roads, gradient, rng):
    if len(xy) < 3 or np.linalg.matrix_rank(xy - xy.mean(0)) < 2:
        order = np.lexsort(xy.T)
        pairs = np.column_stack([order[:-1], order[1:]])
    else:
        cells = Delaunay(xy).simplices
        edges = np.vstack([cells[:, [i, (i + 1) % 3]] for i in range(3)])
        pairs = np.unique(np.sort(edges, 1), axis=0)
    lengths = np.linalg.norm(xy[pairs[:, 0]] - xy[pairs[:, 1]], axis=1)
    pairs = pairs[(lengths > 20) & (lengths < 155)]
    pairs, bends = _bends(ground, xy, pairs)
    a, b = pairs.T
    lengths = np.linalg.norm(xy[a] - xy[b], axis=1)
    z = gradient(*xy.T)
    grade = np.nan_to_num(np.abs(z[a] - z[b]) / lengths, nan=0.07)
    price = lengths * (rng.uniform(0.86, 1.14, len(a)) + (11 if hill else 3) * grade)
    if roads:
        # Prefer links crossing a regional road to those shadowing one.
        tree = s.STRtree(roads)
        points = s.points(xy)
        near = s.distance(points, tree.geometries[tree.nearest(points)])
        price[(near[a] < 21) & (near[b] < 21)] *= 2.8
    for k, edge in enumerate(pairs):
        coords = bends.get(tuple(edge))
        if coords is not None:
            lengths[k] = np.linalg.norm(np.diff(coords, axis=0), axis=1).sum()
            price[k] *= 1.24
    return pairs, lengths, price, bends


def _grow(hill, xy, roots, pairs, lengths, price, budget):
    """Branch from historic hubs, then close circuits across the longer gaps."""
    a, b = pairs.T
    graph = csr_matrix((price, (a, b)), shape=(len(xy), len(xy)))
    n, labels = connected_components(graph, directed=False)
    anchors = s.get_coordinates(roots)
    centre = anchors[0] if len(anchors) else xy.mean(0)
    radial = np.linalg.norm(xy - centre, axis=1)
    sources = [np.argmin(np.where(labels == i, radial, np.inf)) for i in range(n)]
    for anchor in anchors[1:]:
        sources.append(np.argmin(np.linalg.norm(xy - anchor, axis=1)))
    if hill:
        # Scarce steps can serve a whole terrace. Minimise construction
        # across the hill, even when individual walks become longer.
        terrace = minimum_spanning_tree(graph)
        tree = np.asarray(terrace[a, b]).ravel() > 0
    else:
        _, parent, _ = dijkstra(
            graph,
            directed=False,
            indices=np.unique(sources),
            min_only=True,
            return_predecessors=True,
        )
        tree = (parent[a] == b) | (parent[b] == a)
    neighbours = [set() for _ in xy]
    for i, j in pairs[tree]:
        neighbours[i].add(j)
        neighbours[j].add(i)
    total = lengths[tree].sum()
    # First reconnect the catchments of different public buildings.
    _, domains = connected_components(
        csr_matrix((lengths[tree], (a[tree], b[tree])), shape=graph.shape),
        directed=False,
    )
    for k in np.argsort(price):
        i, j = pairs[k]
        if domains[i] != domains[j]:
            domains[domains == domains[j]] = domains[i]
            neighbours[i].add(j)
            neighbours[j].add(i)
            total += lengths[k]
    # Avoid tiny triangular plots and confine the busiest junctions to the
    # early branching network. Shorter circumferential streets come first.
    priority = price + 0.7 * np.abs(radial[a] - radial[b])
    for k in np.argsort(priority):
        if total >= budget:
            break
        i, j = pairs[k]
        if j in neighbours[i] or neighbours[i] & neighbours[j]:
            continue
        if max(len(neighbours[i]), len(neighbours[j])) >= 4:
            continue
        neighbours[i].add(j)
        neighbours[j].add(i)
        total += lengths[k]
    return [sorted(links) for links in neighbours]


def _streets(ground, xy, neighbours, bends):
    """Pair near-straight continuations. Curve through exact shared nodes."""
    continuation = {}
    tangent = {}
    for i, links in enumerate(neighbours):
        if not links:
            continue
        delta = xy[links] - xy[i]
        unit = delta / np.linalg.norm(delta, axis=1)[:, None]
        dot = unit @ unit.T
        for p, q in zip(*np.unravel_index(np.argsort(dot.ravel()), dot.shape)):
            if dot[p, q] > -0.52:
                break
            a, b = links[p], links[q]
            if (a, i) in continuation or (b, i) in continuation:
                continue
            continuation[a, i], continuation[b, i] = b, a
            tangent[i, a] = (unit[p] - unit[q]) * 0.5
            tangent[i, b] = -tangent[i, a]

    edges = [(i, j) for i, links in enumerate(neighbours) for j in links]
    edges.sort(key=lambda edge: edge[::-1] in continuation)
    if not edges:
        return []
    x, y = np.array(edges).T
    straight = xy[y] - xy[x]
    length = np.linalg.norm(straight, axis=1)[:, None]
    start = np.array(
        [tangent.get(edge, d) for edge, d in zip(edges, straight / length)]
    )
    end = np.array(
        [tangent.get(edge[::-1], -d) for edge, d in zip(edges, straight / length)]
    )
    t = np.linspace(0, 1, 7)[:, None]
    curves = (
        xy[x, None]
        + straight[:, None] * (3 - 2 * t) * t**2
        + (start * length)[:, None] * t * (1 - t) ** 2
        + (end * length)[:, None] * (1 - t) * t**2
    )
    curves[:, -1] = xy[y]
    clear = s.covers(ground, s.linestrings(curves))
    lookup = {edge: k for k, edge in enumerate(edges)}
    seen = set()
    for i, j in edges:
        coords = [xy[i]]
        while (i, j) not in seen:
            seen.update(((i, j), (j, i)))
            k = lookup[i, j]
            if (i, j) in bends:
                coords.extend(bends[i, j][1:])
            else:
                coords.extend(curves[k, 1:] if clear[k] else [xy[j]])
            if (i, j) not in continuation:
                break
            i, j = j, continuation[i, j]
        if len(coords) > 1:
            yield s.LineString(coords)


def spines(key, ground, roads, roots, gradient, seed, pattern=None, bearing=None):
    """Generate local axes on clear land. An empty or tiny site may have none."""
    ground = getattr(ground, "context", ground)
    if ground.is_empty or ground.area < 1000:
        return []
    s.prepare(ground)
    urban = pattern.urban if pattern else key in ("ST-0649", "ST-0012")
    hill = pattern.hill if pattern else key == "ST-0904"
    spacing = (
        pattern.spacing
        if pattern
        else (77, 51)
        if hill
        else (67, 55)
        if urban
        else (66, 54)
        if key == "ST-0739"
        else (74, 65)
    )
    rng = np.random.default_rng(seed)
    xy = _junctions(ground, roads, roots, gradient, rng, urban, hill, spacing, bearing)
    if len(xy) < 2:
        return []
    pairs, lengths, price, bends = _links(hill, ground, xy, roads, gradient, rng)
    if not len(pairs):
        return []
    density = (
        pattern.density
        if pattern
        else 28
        if urban
        else 18
        if key in ("ST-0904", "ST-0739")
        else 20
    )
    neighbours = _grow(
        hill, xy, roots, pairs, lengths, price, ground.area * density / 1000
    )
    return list(_streets(ground, xy, neighbours, bends))
