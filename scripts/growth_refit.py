"""Fit whole buildings to inherited, clipped plots without changing their gates."""

import numpy as np
import shapely as s


def clipped(plan):
    """Distinguish a diagonal cut or taper from a square recessed wing."""
    ring = s.get_coordinates(plan.simplify(0.18))
    edges = np.diff(ring, axis=0)
    unit = edges / np.linalg.norm(edges, axis=1)[:, None]
    return bool(
        (
            np.abs((unit * np.roll(unit, 1, axis=0)).sum(axis=1))
            > np.sin(np.deg2rad(6))
        ).any()
    )


def _bands(yard, target, required):
    """Try one main block or a small number of adjoining rectangular wings.

    At each possible division across the plot, take the common height available
    at both ends of a band. Final polygon containment also catches concavities.
    """
    ring = s.get_coordinates(yard)
    x, y = ring.T
    left, right = x.min() + 0.02, x.max() - 0.02
    ends = np.array([0, 0.025, 0.055, 0.10, 0.16, 0.22, 0.29, 0.36])
    a, b = np.meshgrid(left + ends * (right - left), right - ends * (right - left))
    starts, stops = a.ravel(), b.ravel()
    dx = np.diff(x)
    use = np.abs(dx) > 1e-8
    slope = np.diff(y)[use] / dx[use]
    base = x[:-1][use]
    low = np.minimum(base, x[1:][use])
    high = np.maximum(base, x[1:][use])
    for n in (1, 2, 3, 4):
        positions = np.linspace(starts, stops, n + 1, axis=1)
        z = positions[:, :, None]
        h = (z - base) * slope + y[:-1][use]
        valid = (z >= low) & (z <= high)
        lower = np.min(np.where(valid, h, np.inf), axis=-1)
        upper = np.max(np.where(valid, h, -np.inf), axis=-1)
        bottom = np.maximum(lower[:, :-1], lower[:, 1:]) + 0.01
        top = np.minimum(upper[:, :-1], upper[:, 1:]) - 0.01
        # Align nearly coincident walls instead of adding tiny returns.
        ceiling = -top
        for heights in (bottom, ceiling):
            for i in range(1, n):
                snap = np.abs(heights[:, i] - heights[:, i - 1]) < 2.5
                heights[snap, i - 1 : i + 1] = heights[snap, i - 1 : i + 1].max(
                    axis=1, keepdims=True
                )
        top = -ceiling
        width = np.diff(positions, axis=1)
        depth = top - bottom
        area = (width * depth).sum(axis=1)
        ok = (
            (width.min(axis=1) >= 3.4)
            & (depth.min(axis=1) >= 3.4)
            & (area >= max(required, target * 0.70))
        )
        if n > 1:
            overlap = np.minimum(top[:, :-1], top[:, 1:]) - np.maximum(
                bottom[:, :-1], bottom[:, 1:]
            )
            ok &= (overlap >= 3.0).all(axis=1)
        # Keep close to the housing capacity estimate. Prefer a simple plan
        # where an extra wing would buy little floor space.
        returns = np.count_nonzero(np.diff(top, axis=1), axis=1) + np.count_nonzero(
            np.diff(bottom, axis=1), axis=1
        )
        score = (
            np.minimum(area / target, 1.0)
            - 0.075 * returns
            - 0.2 * np.maximum(area / target - 1, 0)
        )
        for i in np.argsort(-score[ok], kind="stable")[:5]:
            j = np.flatnonzero(ok)[i]
            yield (
                score[j],
                s.union_all(
                    s.box(positions[j, :-1], bottom[j], positions[j, 1:], top[j])
                ).simplify(0.001),
            )


def _entrance(plan, gate):
    """Place the door on a visible wall, clear of the corners."""
    ring = s.get_coordinates(plan)
    walls = s.linestrings(np.stack((ring[:-1], ring[1:]), axis=1))
    lengths = s.length(walls)
    if lengths.min() < 1.8:
        return None
    along = np.clip(s.line_locate_point(walls, gate), 0.85, lengths - 0.85)
    entries = s.line_interpolate_point(walls, along)
    for i in np.argsort(s.distance(entries, gate), kind="stable"):
        if not s.LineString([entries[i], gate]).intersects(plan.buffer(-0.0001)):
            return entries[i]
    return None


def fit(old, lot, gate, required):
    """Return a plan and entrance. Never extend the lot or reduce capacity."""
    edges = np.diff(s.get_coordinates(old), axis=0)
    angles = np.arctan2(edges[:, 1], edges[:, 0])
    sizes = np.linalg.norm(edges, axis=1)
    support = (np.abs(np.cos(2 * (angles[:, None] - angles))) > 0.999) @ sizes
    choices = []
    for j in np.argsort(-support - 0.001 * sizes, kind="stable"):
        if not any(abs(np.sin(2 * (angles[j] - a))) < 0.03 for a in choices):
            choices.append(angles[j])
        if len(choices) == 3:
            break
    origin = s.get_coordinates(old.centroid)[0]
    for clearance in (0.65, 0.25):
        inner = lot.buffer(-clearance, join_style="mitre")
        candidates = []
        for i, a in enumerate(choices):
            for theta in (a, a + np.pi / 2):
                c, t = np.cos(theta), np.sin(theta)
                axes = np.array([[c, -t], [t, c]])
                yard = s.transform(inner, lambda xy: (xy - origin) @ axes)
                for score, plan in _bands(yard, old.area, required):
                    candidates.append((score - 0.015 * i, plan, axes))
        best = None
        for score, plan, axes in sorted(candidates, key=lambda v: -v[0]):
            if best and score < best[0]:
                break
            if plan.geom_type != "Polygon" or not plan.is_valid:
                continue
            plan = s.Polygon(s.get_coordinates(plan)[:-1] @ axes.T + origin)
            if not lot.contains(plan) or plan.area < required:
                continue
            door = _entrance(plan, gate)
            if door is None:
                continue
            spur = s.LineString([gate, door])
            if lot.covers(s.LineString([spur.interpolate(0.0001), door])):
                score -= 0.007 * spur.length
                if best is None or score > best[0]:
                    best = score, plan, door
        if best:
            return best[1:]
    raise ValueError("No complete plan fits this lot and household count")
