"""Fit orthogonal plans to the street edges of curved, paired rows of lots."""

import numpy as np
import shapely as s

from address_model import random_stream


def refine(stock, key, urban):
    """Replace only generated shapes, after occupancy has been apportioned."""
    new = [r for r in stock if r["existing"] is None]
    n = len(new)
    if not n:
        return
    rng = random_stream(key, "footprints")
    lots = [r["lot"] for r in new]
    area = s.area([r["shape"] for r in new])

    # The first edge faces the lane on one side of the street, the third on
    # the other. Work in metres along the frontage and back into the yard.
    corners = s.get_coordinates(lots).reshape(n, 5, 2)[:, :4]
    reverse = np.array([r["side"] < 0 for r in new])
    corners[reverse] = np.roll(corners[reverse], 2, axis=1)
    origin = corners[:, 0]
    axis = corners[:, 1] - origin
    span = np.linalg.norm(axis, axis=1)
    along = axis / span[:, None]
    inward = np.stack((-along[:, 1], along[:, 0]), axis=1)
    back = (corners[:, 2:] - origin[:, None]) @ np.stack((along, inward), axis=2)
    height = back[:, :, 1].min(axis=1)
    left = back[:, 1, 0] / back[:, 1, 1]
    right = (back[:, 0, 0] - span) / back[:, 0, 1]

    # At full depth the most restrictive side boundaries give a conservative
    # width. Reserve room for a path, narrowing it only on very tight lots.
    extent = span + height * (np.minimum(0, right) - np.maximum(0, left))
    margin = np.where((height - 1.3) * (extent - 1.3) >= area, 0.65, 0.25)
    max_depth = height - 2 * margin
    safe_width = extent - 2 * margin
    capacity = safe_width * max_depth

    # A recessed entry or a rear wing uses a larger envelope for the same
    # floor area. Keep a plain rectangle where a wing would squeeze occupants.
    cut_x, cut_y = rng.uniform(0.22, 0.48, (2, n))
    envelope = area / (1 - cut_x * cut_y)
    wing = (rng.random(n) < (0.34 if urban else 0.46)) & (envelope <= capacity)
    size = np.where(wing, envelope, np.minimum(area, capacity))
    aspect = rng.uniform(0.78, 2.0, n) if urban else rng.uniform(0.60, 1.65, n)
    depth = np.clip(np.sqrt(size * aspect), size / safe_width, max_depth)
    width = size / depth
    y = margin + (max_depth - depth) * rng.uniform(0.05, 0.83 if urban else 0.95, n)

    # Evaluate both side boundaries over the actual depth of each house.
    # Skewed parcels can give back some width for an asymmetric side garden.
    lo = margin + left * y + np.maximum(0, left) * depth
    hi = span - margin + right * y + np.minimum(0, right) * depth
    x = lo + (hi - lo - width) * rng.uniform(0.03, 0.97, n)
    # On a strongly slanted hillside the full-depth rectangle may be too
    # small. Extend the front or rear half into the wider side of the lot.
    # If an edge drifts by k metres, its midpoint offers k/2 metres to use.
    flip_x, flip_y = rng.random((2, n)) < 0.5
    tight = area > capacity
    if tight.any():
        side = np.abs(left) > np.abs(right)
        slope = np.where(side, left, right)
        gain = np.abs(slope) * depth / 2
        # Keep the jog wide enough to form a room even for a small shortfall.
        extension = np.minimum(gain, np.maximum(1.8, 2 * (area - capacity) / depth))
        trim = np.maximum(0, width + extension / 2 - area / depth)
        width[tight] += (extension - trim)[tight]
        x[tight] += np.where(side, -extension, trim)[tight]
        cut_x[tight] = extension[tight] / width[tight]
        cut_y[tight] = 0.5
        flip_x[tight] = side[tight]
        flip_y[tight] = (slope[tight] > 0) ^ side[tight]
        wing[tight] = True
    start = origin + along * x[:, None] + inward * y[:, None]
    u = along * width[:, None]
    v = inward * depth[:, None]
    shapes = s.polygons(np.stack((start, start + u, start + u + v, start + v), axis=1))
    if wing.any():
        # Mirror a single local plan into all four corners, retaining CCW winding.
        a, b = 1 - cut_x[wing], 1 - cut_y[wing]
        zero, one = np.zeros_like(a), np.ones_like(a)
        px = np.stack((zero, one, one, a, a, zero), axis=1)
        py = np.stack((zero, zero, b, b, one, one), axis=1)
        flip_x, flip_y = flip_x[wing], flip_y[wing]
        px[flip_x] = 1 - px[flip_x]
        py[flip_y] = 1 - py[flip_y]
        xy = (
            start[wing, None]
            + px[:, :, None] * u[wing, None]
            + py[:, :, None] * v[wing, None]
        )
        flip = flip_x ^ flip_y
        xy[flip] = xy[flip, ::-1]
        shapes[wing] = s.polygons(xy)
    if not s.contains_properly(lots, shapes).all():
        raise ValueError(f"{key}: house extends beyond its parcel")
    for item, shape in zip(new, shapes, strict=True):
        item["shape"] = shape
