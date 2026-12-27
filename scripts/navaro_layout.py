"""Plan street fronts in projected metres. Source geometry stays immutable."""

import numpy as np
import shapely as s


def clear_of(shapes, obstacles, margin):
    result = np.ones(len(shapes), dtype=bool)
    if len(obstacles) and len(shapes):
        i, _ = s.STRtree(obstacles).query(
            np.asarray(shapes), predicate="dwithin", distance=margin
        )
        result[i] = False
    return result


def normals(rings, points):
    """Inward unit normal at the nearest edge, independent of vertex order."""
    out = np.zeros((len(points), 2))
    sizes = np.array([len(ring) for ring in rings])
    for n in np.unique(sizes):
        idx = np.flatnonzero(sizes == n)
        ring = np.asarray([rings[i] for i in idx], float)
        edge = np.roll(ring, -1, axis=1) - ring
        offset = np.asarray(points)[idx, None] - ring
        fraction = np.sum(edge * offset, axis=2) / np.maximum(
            1e-8, np.sum(edge * edge, axis=2)
        )
        d2 = np.sum((offset - np.clip(fraction, 0, 1)[:, :, None] * edge) ** 2, axis=2)
        pair = edge[np.arange(len(idx)), d2.argmin(axis=1)]
        winding = np.sign(
            np.sum(
                ring[:, :, 0] * edge[:, :, 1] - ring[:, :, 1] * edge[:, :, 0], axis=1
            )
        )
        out[idx] = (
            np.column_stack([-pair[:, 1], pair[:, 0]])
            * winding[:, None]
            / np.linalg.norm(pair, axis=1)[:, None]
        )
    return out


def fronts(rings, doors, gates, lots):
    face = normals(rings, doors)
    # A gate can sit on a chamfer, and a door on a house corner. Choose
    # between the actual two walls. A diagonal yard edge is not a façade.
    yard = normals([np.asarray(p.exterior.coords)[:-1] for p in lots], gates)
    for i, (vertices, point) in enumerate(zip(rings, doors)):
        ring = np.asarray(vertices)
        distance = np.sum((ring - point) ** 2, axis=1)
        j = distance.argmin()
        if distance[j] >= 0.0025:
            continue
        edges = np.roll(ring, -1, axis=0) - ring
        centred = ring - ring[0]
        winding = np.sign(
            np.sum(centred[:, 0] * edges[:, 1] - centred[:, 1] * edges[:, 0])
        )
        adjacent = edges[[j - 1, j]]
        possible = winding * unit(adjacent[:, ::-1] * [-1, 1])
        lengths = np.linalg.norm(adjacent, axis=1)
        scores = possible @ yard[i] + 0.08 * lengths / lengths.max()
        face[i] = possible[np.argmax(scores)]
    return face


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


def bearing_error(face, along):
    return np.degrees(
        np.arcsin(np.clip(np.abs(np.sum(unit(face) * unit(along), axis=-1)), 0, 1))
    )


def road_frames(gates, streets):
    gates = np.asarray(gates)
    tree = s.STRtree(streets)
    pts = s.points(gates)
    near = tree.nearest(pts)
    lane = tree.geometries[near]
    m = s.line_locate_point(lane, pts)
    length = s.length(lane)
    foot = s.get_coordinates(s.line_interpolate_point(lane, m))

    def sample(ds):
        return s.get_coordinates(
            s.line_interpolate_point(lane, np.clip(m + ds, 0, length))
        )

    along = unit(sample(5) - sample(-5))
    normal = np.column_stack([-along[:, 1], along[:, 0]])
    normal[(normal * (gates - foot)).sum(axis=1) < 0] *= -1
    return near, foot, along, normal


def frontage(gates, face, streets):
    _, foot, along, _ = road_frames(gates, streets)
    return (
        (np.linalg.norm(gates - foot, axis=1) <= 10)
        & (bearing_error(face, along) <= 10)
        & (np.sum((gates - foot) * face, axis=1) > 0)
    )


def rotate(old, new):
    a, b = np.moveaxis(old, -1, 0)
    x, y = np.moveaxis(new, -1, 0)
    cos = a * x + b * y
    sin = a * y - b * x
    return np.stack(
        [np.stack([cos, sin], axis=-1), np.stack([-sin, cos], axis=-1)], axis=-2
    )


def reorient(shape, gate, old, dest, new):
    return (np.asarray(shape) - np.asarray(gate)) @ rotate(old, new) + dest
