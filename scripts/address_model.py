"""Lay out fictional streets, compounds and access points in UTM 44S."""

from hashlib import blake2b
from math import radians
import numpy as np
import shapely as s

from national_homes import apportion as allocate  # noqa: F401

PILOTS = ("ST-0516", "ST-0649", "ST-0904", "ST-0739")


def identity(kind, place, slot):
    """Allocate once per inventory slot. Geometry and labels are mutable attributes."""
    return f"{kind}-{place[3:]}-{slot:05d}"


def random_stream(place, stage):
    seed = blake2b(f"{place}:{stage}".encode(), digest_size=8).digest()
    return np.random.default_rng(int.from_bytes(seed, "little"))


def frontage(shape, lot, target):
    """Face a visible wall towards a lane, with a separate yard entrance."""
    gate = s.get_point(s.shortest_line(lot.boundary, target), 0)
    door = s.get_point(s.shortest_line(shape, gate), 0)
    # A recessed wing can put the nearest point exactly on a corner.
    # Shift along a visible wall, leaving room for the door frame.
    vertices = s.get_coordinates(shape)
    if np.min(np.sum((vertices - s.get_coordinates(door)[0]) ** 2, axis=1)) < 1:
        delta = np.diff(vertices, axis=0)
        trim = delta * np.minimum(0.45, 1.05 / np.linalg.norm(delta, axis=1))[:, None]
        walls = s.linestrings(
            np.stack([vertices[:-1] + trim, vertices[1:] - trim], axis=1)
        )
        spans = s.shortest_line(walls, gate)
        for i in np.argsort(s.length(spans)):
            if spans[i].intersection(shape).length < 1e-6:
                return s.get_point(spans[i], 0), gate
        raise ValueError(f"No visible wall from {gate}")
    return door, gate


ROOTS = "Aro Bay Cedar Coral Dove Ember Fig Grove Hazel Iris Jade Kite Lime Myrtle North Olive Palm Quince Rain Salt Tamarind Upper Vine West Yarrow Anchor Basin Cotton Dune East Fern Gate Hill Inlet Jacaranda Kestrel Lantern Mill Net Oyster Pine Quarry Reed Sea Tide Vale Wharf Willow Amber Birch Copper Delta Elm Flint Garden Haven Island Juniper Laurel Moor Nettle Pepper Ribbon Spring Tower Birchwood Wind".split()
ENDS = "Lane Street Road Close Rise Way Row Avenue Terrace Drive".split()


def street(i, offset):
    return (
        ROOTS[(i + offset) % len(ROOTS)]
        + " "
        + ENDS[(i // len(ROOTS) + offset) % len(ENDS)]
    )


def layout(key, area, clear, angle, target, urban, hill, island):
    """Bend paired frontages along a common spine. Keep breaks for cross streets.

    Returns (roof, lot, frontage point, row, side, station, inventory slot) records and
    (row, kind, line) centre lines before removing existing obstacles.
    """
    rng = random_stream(key, "blocks")
    x0, y0, x1, y1 = area.bounds
    ox, oy = (x0 + x1) / 2, (y0 + y1) / 2
    a = radians(angle)
    c, t = np.cos(a), np.sin(a)
    # A monotone deformation keeps adjacent lots disjoint. Closely-spaced
    # inflections hug hillsides, broad turns follow coastal roads.
    step = 13 if key == "ST-0649" else 15 if urban else 19 if hill else 20
    depth = 17 if urban else 23
    gap = 3.0 if urban else 1.8
    phase = rng.uniform(0, 6.28)
    wave = 52 if hill else 165 if urban else 86
    amp = 1 if key == "ST-0012" else (11 if hill else 8 if urban else 15)

    def xy(x, y):
        x, y = np.broadcast_arrays(x, y)
        u = x + (2 if urban else 7) * np.sin(y / 119 + phase)
        v = (
            y
            + amp * np.sin(u / wave + phase)
            + 0.055 * u * np.sin(y / 370 + phase) * min(1, 600 / max(x1 - x0, y1 - y0))
        )
        return np.stack((ox + c * u - t * v, oy + t * u + c * v), axis=-1)

    left = ((x1 - x0) * abs(c) + (y1 - y0) * abs(t)) / 2 + 35
    top = ((y1 - y0) * abs(c) + (x1 - x0) * abs(t)) / 2 + 40
    pitch = (depth + gap + 1.5) * 2
    rows = np.arange(-top, top + pitch, pitch)
    rows += rng.uniform(-1, 1, len(rows))
    spacing = step * (9 if urban else 7)
    columns = np.arange(-left, left + spacing, spacing)
    # Shift different blocks, varying plot widths and lengths within a row.
    n = 9 if urban else 7
    j, i, k, side = np.indices((len(rows), len(columns) - 1, n, 2)).reshape(4, -1)
    sign = 2 * side - 1
    cuts = np.linspace(4, spacing - 4, n + 1) + rng.uniform(
        -1.4, 1.4, (len(rows), len(columns) - 1, 2, n + 1)
    )
    start = columns[i] + cuts[j, i, side, k]
    end = columns[i] + cuts[j, i, side, k + 1]
    x = (start + end) / 2
    y = rows[j] + sign * (gap + depth / 2)
    if not urban:
        y += sign * rng.uniform(-0.45, 0.45, len(x))
    # A recent, less regular fringe in the west of the port. Reduce
    # setbacks unevenly there and offset houses within the remaining yard.
    fringe = (xy(x, y)[:, 0] < ox - 0.29 * (x1 - x0)) & (key == "ST-0649")
    w = (end - start) / 2 - 0.65
    h = depth / 2 - rng.uniform(0.25, 1.25, len(x))

    def polygon(x, y, w, h, notch=False):
        if notch:
            dx = np.array([-1, 1, 1, 0.28, 0.28, -1])
            dy = np.array([-1, -1, 0.54, 0.54, 1, 1])
        else:
            dx = np.array([-1, 1, 1, -1])
            dy = np.array([-1, -1, 1, 1])
        return s.polygons(
            xy(x[:, None] + w[:, None] * dx, y[:, None] + h[:, None] * dy)
        )

    pads = polygon(x, y, w, h)
    s.prepare(clear)
    ids = np.flatnonzero(s.contains_properly(clear, pads))
    # Keep clusters together on sparse outskirts. In towns, leave room for
    # mixed uses and multi-unit buildings rather than filling every parcel.
    if len(ids) > target:
        cluster = rng.random((len(rows), len(columns) - 1, 2))
        score = (
            0.6 * cluster[j, i, side]
            + 0.4 * rng.random(len(x))
            - 0.14 * np.hypot(x / left, y / top)
        )
        ids = np.sort(ids[np.argsort(-score[ids], kind="stable")[:target]])
    u, v = x[ids], y[ids]
    width = np.minimum(7.5, w[ids] * rng.uniform(0.62, 0.85, len(u)))
    height = h[ids] * rng.uniform(0.54, 0.77, len(u))
    bx = u + rng.uniform(-0.42, 0.42, len(u))
    by = v - sign[ids] * rng.uniform(0.1, 0.8, len(u))
    on_edge = fringe[ids]
    width[on_edge] *= 0.8
    height[on_edge] *= 0.78
    bx[on_edge] += rng.uniform(-1.1, 1.1, on_edge.sum())
    by[on_edge] += rng.uniform(-1.6, 1.6, on_edge.sum())
    shapes = polygon(bx, by, width, height)
    ell = np.flatnonzero(rng.random(len(u)) < 0.32)
    shapes[ell] = polygon(bx[ell], by[ell], width[ell], height[ell], True)
    good = s.contains_properly(pads[ids], shapes)
    ids, shapes = ids[good], shapes[good]
    targets = s.points(xy(x[ids], rows[j[ids]]))
    lots = list(
        zip(
            shapes,
            pads[ids],
            targets,
            j[ids],
            sign[ids],
            x[ids],
            100000 + ids,
            strict=True,
        )
    )
    lines = []
    # Truncate spurs at the last inhabited plot, extend to join cross streets.
    for row in np.unique(j[ids]):
        q = ids[j[ids] == row]
        xx = np.linspace(
            columns[i[q].min()], columns[i[q].max() + 1], int(np.ptp(x[q]) / 14) + 12
        )
        line = s.LineString(xy(xx, rows[row]))
        lines.append((int(row), "path" if hill or island else "lane", line))
    for col in np.unique(i[ids]):
        q = ids[(i[ids] == col) | (i[ids] == col - 1)]
        if len(q) < 3:
            continue
        yy = np.linspace(
            rows[j[q].min()] - depth,
            rows[j[q].max()] + depth,
            int(np.ptp(y[q]) / 14) + 6,
        )
        lines.append(
            (
                -1 - int(col),
                "steps" if hill else "path" if island else "lane",
                s.LineString(xy(columns[col], yy)),
            )
        )
    return lots, lines


def numbers(fronts, reserved):
    """Issue odds and evens independently along a street, preserving old labels."""
    result = [None] * len(fronts)
    previous = {}
    for i in sorted(range(len(fronts)), key=fronts.__getitem__):
        street_name, side, _ = fronts[i]
        n = previous.get((street_name, side), 0 if side > 0 else -1) + 2
        while (street_name, str(n)) in reserved:
            n += 2
        previous[street_name, side] = n
        result[i] = str(n)
    return result


def outward_gate(shape, lot, door):
    """Continue through the original door, avoiding tangency with a side wall."""
    a = s.get_coordinates(shape.centroid)[0]
    b = s.get_coordinates(door)[0]
    ray = s.LineString([b, b + (b - a) * 100])
    gate = s.get_point(s.shortest_line(door, lot.boundary.intersection(ray)), 1)
    if s.LineString([door, gate]).intersection(shape).length < 1e-6:
        return gate
    # In a recessed doorway the ray can run back through the same building.
    # Choose the nearest visible portion of the yard boundary.
    theta = np.arange(128) * np.pi / 64
    ends = b + lot.length * np.stack([np.cos(theta), np.sin(theta)], axis=1)
    rays = s.linestrings(np.stack([np.broadcast_to(b, ends.shape), ends], axis=1))
    hits = s.intersection(rays, lot.boundary)
    candidates = s.shortest_line(door, hits)
    for idx in np.argsort(s.length(candidates)):
        spur = candidates[idx]
        if (
            spur.intersection(shape).length < 1e-6
            and spur.interpolate(0.0001).distance(shape) > 1e-6
        ):
            return s.get_point(spur, 1)
    raise ValueError(f"No visible yard boundary from {door}")
