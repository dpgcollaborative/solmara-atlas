"""Fit registered plan outlines to streets without changing unit identities.

Each trial is a rigid rotation about the lot gate followed by a translation.
The same transform applies to the house, front door, private path and lot.
"""

from types import SimpleNamespace
import numpy as np
import shapely as s
from scipy.spatial import cKDTree
import navaro_layout as layout


def distance_limit(city):
    # The façade line is measured from the road centre. Allow front gardens
    # at home, gather shops at the kerb and leave civic aprons.
    door = ((city.doors - city.gates) * city.face).sum(axis=1)
    target = np.select(
        [
            city.kind == "shop-house",
            city.district == "port",
            city.district == "civic",
            city.district == "courts",
            city.district == "hills",
        ],
        [4.1, 4.9, 8.5, 5.9, 6.6],
        default=7.6,
    )
    return np.maximum(3.35, target - np.clip(door, 0, 4))


def change(plan, idx, centres, face, lots):
    plan.gates[idx] = centres
    plan.face[idx] = face
    plan.lots[idx] = lots
    plan.moved[idx] = True


def clear(tree, shapes, margin):
    blank = np.ones(len(shapes), bool)
    rows, _ = tree.query(shapes, predicate="dwithin", distance=margin)
    blank[rows] = False
    return blank


def stations(lanes, spacing):
    lengths = s.length(lanes)
    counts = np.maximum(1, np.ceil(lengths / spacing).astype(int))
    ix = np.repeat(np.arange(len(lanes)), counts)
    position = np.arange(len(ix)) - np.repeat(np.cumsum(counts) - counts, counts)
    m = lengths[ix] * (position + 0.5) / counts[ix]

    def at(offset):
        return s.get_coordinates(
            s.line_interpolate_point(lanes[ix], np.clip(m + offset, 0, lengths[ix]))
        )

    return ix, at(0), layout.unit(at(8) - at(-8))


def rebuild_blocks(c, p, area):
    # Set out whole blocks around new through streets. Larger footprints are
    # harder to fit and are assigned first. The remaining fronts take the
    # intervals between them. Through traffic and permissions stay on G2.
    if not np.any(area):
        return
    keep = s.STRtree([*c.exclusions, *c.lots[~area]])
    origin = s.get_coordinates(s.centroid(c.lots))
    in_range = np.unique(
        p.network.query(c.lots[area], predicate="dwithin", distance=105)[1]
    )
    ix, foot, along = stations(p.lanes[in_range], 0.95)
    street = in_range[ix]
    spine = cKDTree(foot)
    across = np.column_stack([-along[:, 1], along[:, 0]])
    occupied = []
    approach = []
    size = s.area(c.lots)
    sequence = np.flatnonzero(area)
    sequence = sequence[np.lexsort((sequence, -size[sequence]))]
    for i in sequence:
        rel = np.asarray(c.lots[i].exterior.coords)[:-1] - c.gates[i]
        centre = origin[i]
        used = s.STRtree([*occupied, *approach])
        setback = p.setback[i]
        for radius, depths in [(38, [0]), (62, [0, 3.8]), (82, [0, 5, 12, 17, 23])]:
            slots = spine.query_ball_point(centre, radius, return_sorted=True)
            if not len(slots):
                continue
            selected = np.tile(slots, len(depths) * 2)
            v = np.repeat([1, -1], len(selected) // 2)
            offset = np.tile(np.repeat(depths, len(slots)), 2)
            direction = across[selected] * v[:, None]
            turns = np.round(layout.rotate(c.face[i], direction), 7)
            dest = np.round(foot[selected] + direction * (offset + setback)[:, None], 2)
            mid = (centre - c.gates[i]) @ turns + dest
            dist = np.linalg.norm(mid - centre, axis=1)
            shift = np.linalg.norm(dest - c.gates[i], axis=1)
            priority = dist + 0.15 * shift + 1.6 * offset
            orig = street[selected]
            priority += np.where(orig == p.near[i], -6, 0)
            priority += np.where((direction * c.face[i]).sum(axis=1) < -0.1, 3.0, 0)
            viable = np.flatnonzero(
                (shift <= 88)
                & (dist <= radius)
                & (np.linalg.norm(direction, axis=1) > 0.999)
            )
            order = viable[np.argsort(priority[viable], kind="stable")]
            winner = None
            for batch in range(0, len(order), 120):
                ids = order[batch : batch + 120]
                lots = s.polygons(np.round(rel @ turns[ids] + dest[ids, None], 2))
                free = (
                    clear(p.network, lots, 2.88)
                    & clear(used, lots, 0.24)
                    & clear(keep, lots, 0.28)
                    & s.contains(c.land, lots)
                )
                idx = np.flatnonzero(free)
                if not len(idx):
                    continue
                ids = ids[idx]
                links = s.linestrings(
                    np.stack([dest[ids], foot[selected[ids]]], axis=1)
                )
                ok = clear(used, links, 0.34) & clear(keep, links, 0.34)
                if np.any(ok):
                    j = np.flatnonzero(ok)[0]
                    winner = ids[j], lots[idx[j]], links[j]
                    break
            if winner is not None:
                j, lot, lead = winner
                change(p, i, dest[j], direction[j], lot)
                occupied.append(lot)
                approach.append(lead)
                break
        else:
            raise ValueError(f"No street plot available for {c.doc[i]} at {i}")


def rebuild(c, links):
    lanes = np.asarray([*c.lanes, *links])
    p = SimpleNamespace(
        gates=c.gates.copy(),
        face=c.face.copy(),
        lots=c.lots.copy(),
        moved=np.zeros(len(c.lots), bool),
        lanes=lanes,
        network=s.STRtree(lanes),
        near=s.STRtree(c.lanes).nearest(s.points(c.gates)),
        setback=distance_limit(c),
    )
    proposed = s.STRtree(links)
    if not np.all(clear(proposed, c.lots[c.locked], 2.65)):
        raise ValueError("A proposed connection intersects a protected site")
    area = ~c.locked & ~clear(proposed, c.lots, 32)
    rebuild_blocks(c, p, area)
    fit_fronts(c, p, ~c.locked & ~area)
    # A degenerate tangent at an endpoint must never turn a rigid move into
    # a zero-area polygon, even if a spatial predicate accepts that polygon.
    if not np.allclose(np.linalg.norm(p.face, axis=1), 1) or not np.all(
        s.is_valid(p.lots)
    ):
        raise ValueError("Invalid direction or lot outline in the proposed street plan")
    if not np.allclose(s.area(c.lots), s.area(p.lots), rtol=0.003, atol=0.2):
        raise ValueError("A relocated lot changed shape")
    return p


def local_bearing(old, new, characters):
    # Retain part of the existing bearing. Hillside approaches and the back
    # of a court have more freedom than a continuous parade of shops.
    turn = np.arctan2(old[:, 1], old[:, 0]) - np.arctan2(new[:, 1], new[:, 0])
    turn = (turn + np.pi / 4) % (np.pi / 2) - np.pi / 4
    form = [
        characters == "port",
        characters == "civic",
        characters == "courts",
        characters == "hills",
    ]
    amount = np.select(form, [0.16, 0.11, 0.58, 0.82], default=0.32)
    limit = np.radians(np.select(form, [2.0, 1.8, 9.0, 15.0], default=4.8))
    alpha = np.clip(amount * turn, -limit, limit)
    d = np.column_stack([-new[:, 1], new[:, 0]])
    return new * np.cos(alpha)[:, None] + d * np.sin(alpha)[:, None]


def fit_fronts(c, p, free):
    """Offer the first row to each street, then align the rear courtyards.

    Each round reserves all existing plots, excluding only the applicant's
    own. Conflicting bids yield in door order, so a failed relocation keeps
    its earlier home without displacing any other entrance.
    """
    base = c.gates
    near, foot, along, normal = layout.road_frames(base, p.lanes)
    routes = p.lanes[near]
    position = s.line_locate_point(routes, s.points(base))
    length = s.length(routes)
    obstacles = s.STRtree(c.exclusions)
    sizes = s.get_num_coordinates(c.lots)
    relative = {}
    for n in np.unique(sizes[free]):
        group = np.flatnonzero(sizes == n)
        relative[n] = (
            group,
            s.get_coordinates(c.lots[group]).reshape(len(group), n, 2)[:, :-1]
            - base[group, None],
        )
    distance = np.linalg.norm(base - foot, axis=1)
    original = np.sum((normal * c.face), axis=1)
    # Sheltered courts and western hillside lanes retain more second rows.
    limit = np.select(
        [c.district == "hills", c.district == "courts"], [16, 20], default=29
    )
    for rear, step in [
        (False, v) for v in (0, -1.6, 1.6, -3.3, 3.3, -5.7, 5.7, -9, 9, -12, 12)
    ] + [(True, v) for v in (0, -1.4, 1.4, -3.3, 3.3)]:
        ids = np.flatnonzero(free & ~p.moved)
        if not len(ids):
            break
        if rear:
            ids = ids[(original[ids] > 0.75) & (distance[ids] > 3)]
        else:
            ids = ids[distance[ids] <= limit[ids]]
        if not len(ids):
            continue
        ids = ids[(position[ids] + step >= 0) & (position[ids] + step <= length[ids])]
        if not len(ids):
            continue
        pos = position[ids] + step
        road = routes[ids]

        def at(ds):
            return s.get_coordinates(
                s.line_interpolate_point(road, np.clip(pos + ds, 0, length[ids]))
            )

        path = at(0)
        tangent = layout.unit(at(6) - at(-6))
        direction = np.column_stack([-tangent[:, 1], tangent[:, 0]])
        direction[(direction * normal[ids]).sum(axis=1) < 0] *= -1
        target = distance[ids] if rear else p.setback[ids]
        direction = local_bearing(c.face[ids], direction, c.district[ids])
        gates = np.round(path + direction * target[:, None], 2)
        turns = np.round(layout.rotate(c.face[ids], direction), 7)
        trial = np.empty(len(ids), object)
        for n, (group, delta) in relative.items():
            local = np.flatnonzero(sizes[ids] == n)
            if not len(local):
                continue
            coordinates = (
                delta[np.searchsorted(group, ids[local])] @ turns[local]
                + gates[local, None]
            )
            trial[local] = s.polygons(np.round(coordinates, 2))

        ok = (
            clear(p.network, trial, 2.77)
            & clear(obstacles, trial, 0.18)
            & s.contains(c.land, trial)
        )
        ok &= np.linalg.norm(direction, axis=1) > 0.999
        prior = s.STRtree(p.lots)
        a, b = prior.query(trial, predicate="dwithin", distance=0.22)
        ok[a[ids[a] != b]] = False
        if not rear:
            links = s.linestrings(np.stack([gates, path], axis=1))
            a, b = prior.query(links, predicate="dwithin", distance=0.3)
            ok[a[ids[a] != b]] = False
            ok &= clear(obstacles, links, 0.3)
        winners = np.flatnonzero(ok)
        if not len(winners):
            continue
        a, b = s.STRtree(trial[winners]).query(
            trial[winners], predicate="dwithin", distance=0.22
        )
        ok[winners[a[a > b]]] = False
        change(p, ids[ok], gates[ok], direction[ok], trial[ok])
