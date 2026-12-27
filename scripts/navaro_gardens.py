"""Private shade and kitchen gardens in the Navaro street study."""

import numpy as np
import shapely as s


def _rear(plan):
    """Project the actual plot onto the wall and its inward normal."""
    along = np.column_stack([plan.face[:, 1], -plan.face[:, 0]])
    xy, owner = s.get_coordinates(plan.lots, return_index=True)
    offsets = xy - plan.gates[owner]
    first = np.flatnonzero(np.r_[True, np.diff(owner) != 0])
    across = (offsets * along[owner]).sum(axis=1)
    left = np.minimum.reduceat(across, first)
    right = np.maximum.reduceat(across, first)
    depth = np.maximum.reduceat((offsets * plan.face[owner]).sum(axis=1), first)
    centre = plan.gates + plan.face * depth[:, None]
    return centre + along * ((left + right) / 2)[:, None], along, right - left


def _obstacles(city, plan, roads, paths, lawns, courts):
    walks = [s.LineString(path) for path in paths if len(path) > 1]
    margins = [
        (s.STRtree([*plan.lots, *city.exclusions, *lawns, *courts]), 0.3),
        (s.STRtree(walks), 1.1),
        (s.STRtree([city.land.boundary]), 0.3),
    ]
    width = np.full(len(roads), 3.05)
    width[: len(city.types)] = np.select(
        [city.types == "road", city.types == "lane"], [4.6, 3.05], default=1.5
    )
    for gap in np.unique(width):
        margins.append((s.STRtree(np.asarray(roads)[width == gap]), gap))
    return margins


def _shade(plots, kind, noise):
    # Plant along the longer axis. Pairs can spread diagonally and carry
    # broader crowns. A third tree closes a triangle. Groves can form a
    # loose square or leave one corner open.
    corners = s.get_coordinates(plots).reshape(-1, 5, 2)
    a, b = corners[:, 1] - corners[:, 0], corners[:, 3] - corners[:, 0]
    turn = np.linalg.norm(a, axis=1) < np.linalg.norm(b, axis=1)
    along = np.where(turn[:, None], b, a)
    across = np.where(turn[:, None], a, b)
    count = np.select(
        [kind == "grove", kind == "garden"],
        [3 + (noise[6] < 0.52), 2 + (noise[6] < 0.38)],
        default=0,
    )
    sites = []
    for j in range(4):
        x = 0.225 + 0.068 * noise[7 + j]
        x = 1 - x if j % 2 else x
        y = 0.225 + 0.068 * noise[11 + j]
        if j >= 2:
            y = 1 - y
        if j == 0:
            y = np.where(count == 2, 0.32 + 0.30 * noise[11], y)
        if j == 1:
            y = np.where(count < 4, 0.32 + 0.36 * noise[12], y)
        x = np.where(noise[15] < 0.5, 1 - x, x)
        y = np.where(noise[16] < 0.5, 1 - y, y)
        sites.append(corners[:, 0] + along * x[:, None] + across * y[:, None])
    centres = np.round(np.stack(sites, axis=1), 2)
    i, j = np.where(np.arange(4) < count[:, None])
    xy = centres[i, j]
    edge = s.distance(s.points(xy), s.boundary(plots)[i])
    distance = np.linalg.norm(xy[:, None] - centres[i], axis=2)
    other = (np.arange(4) != j[:, None]) & (np.arange(4) < count[i, None])
    room = np.minimum(edge, np.where(other, distance / 2, np.inf).min(axis=1))
    radius = np.clip((room - 0.06) * (0.84 + 0.15 * noise[17 + j, i]), 1.3, 3.4)
    return np.column_stack([xy, np.round(radius, 2)]).tolist()


def backyards(c, p, roads, paths, canopy, lawns, courts):
    """Propose open yards, planting beds and shaded groups behind street rows.

    Only use the gaps beyond the original private lots. The house, entrance
    path and registered boundaries stay intact. Dimensions are in metres.
    """
    if not len(p.lots) or np.all(c.locked):
        return [], []
    # Draw once in door order so an obstruction cannot reshuffle the city.
    noise = np.random.default_rng(649).random((21, len(p.lots)))
    port, civic, garden, hills = (
        c.district == name for name in ("port", "civic", "courts", "hills")
    )
    yard = np.select(
        [port, civic, garden, hills], [0.51, 0.32, 0.09, 0.04], default=0.16
    )
    beds = np.select([port, civic, garden, hills], [0.06, 0, 0.21, 0.16], default=0.18)
    grove = np.select(
        [port, civic, garden, hills], [0.10, 0.26, 0.36, 0.60], default=0.23
    )
    kind = np.select(
        [noise[0] < yard, noise[0] < yard + beds, noise[0] > 1 - grove],
        ["yard", "beds", "grove"],
        default="garden",
    )
    rear, along, span = _rear(p)
    width = np.clip(span * (0.77 + 0.21 * noise[1]), 7.3, 27.0)
    depth = (10 + 10 * noise[2]) * np.select(
        [port, civic, garden, hills], [0.89, 1.12, 1.15, 1.32], default=1
    )
    start = rear + p.face * (0.65 + 1.65 * noise[3])[:, None]
    start += along * ((span - width) * (noise[4] - 0.5))[:, None]
    margins = _obstacles(c, p, roads, paths, lawns, courts)
    if len(canopy):
        existing = np.asarray(canopy)
        crowns = s.STRtree(s.points(existing[:, :2]))
        radii = existing[:, 2]

    waiting = ~c.locked & (noise[5] > 0.1)
    gardens = []
    trees = []
    # Give larger plots first choice. If the opposite row or a passage is
    # too close, try a shallower plot, then a smaller one. Preserve open land
    # between neighbours rather than cutting a plot into leftover fragments.
    for breadth, length in [(1, 1), (0.94, 0.65), (0.68, 0.41)]:
        ids = np.flatnonzero(waiting)
        if not len(ids):
            break
        a = along[ids] * np.maximum(6.8, width[ids] * breadth)[:, None]
        b = p.face[ids] * np.maximum(6.8, depth[ids] * length)[:, None]
        o = start[ids] - a / 2
        trial = s.polygons(np.round(np.stack([o, o + a, o + a + b, o + b], axis=1), 2))
        free = s.contains(c.land, trial)
        for index, distance in margins:
            free[index.query(trial, predicate="dwithin", distance=distance)[0]] = False
        if len(canopy):
            i, j = crowns.query(trial, predicate="dwithin", distance=radii.max() + 0.2)
            near = s.distance(trial[i], crowns.geometries[j]) <= radii[j] + 0.2
            free[i[near]] = False
        candidates = np.flatnonzero(free)
        if not len(candidates):
            continue
        choices = trial[candidates]
        i, j = s.STRtree(choices).query(choices, predicate="dwithin", distance=0.7)
        free[candidates[i[i > j]]] = False
        keep = ids[free]
        waiting[keep] = False
        plots = trial[free]
        margins.append((s.STRtree(plots), 0.7))
        gardens.extend(zip(kind[keep].tolist(), plots))
        trees.extend(_shade(plots, kind[keep], noise[:, keep]))
    return trees, gardens
