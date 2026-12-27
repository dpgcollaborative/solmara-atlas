"""Dry-start, finite-volume surface routing for square local tiles.

See SURFACE.md for hydraulic assumptions, numerical limits and checks.
"""

import math

import numpy as np

ND = -9999


def _transfer(wet, drop, factor):
    """Unsigned depth transferred across one face in one time step."""
    trial = wet * np.cbrt(wet * wet) * np.sqrt(drop) * factor
    # Each cell shares at most four faces. Leave at least half the water
    # with a donor and at least half the weight on its own surface level.
    limit = np.minimum(wet, drop) / 8
    return np.minimum(trial, limit), np.count_nonzero(trial > limit)


def _outlets(z, active):
    """Count each outward face, extrapolating only descending bed slopes."""
    padded = np.pad(z, 1, constant_values=np.nan)
    north, south = padded[:-2, 1:-1], padded[2:, 1:-1]
    west, east = padded[1:-1, :-2], padded[1:-1, 2:]
    owners, falls, tiles = [], [], []
    for outside, inside in ((south, north), (north, south), (east, west), (west, east)):
        edge = np.isnan(outside)
        open_face = active & (edge | (outside == ND))
        back = inside[open_face]
        known = np.isfinite(back) & (back != ND)
        owners.append(np.flatnonzero(open_face))
        falls.append(np.where(known, np.maximum(back - z[open_face], 0), 0))
        tiles.append(edge[open_face])
    return np.concatenate(owners), np.concatenate(falls), np.concatenate(tiles)


def simulate(z, manning, rates, *, cell=25.0, seconds=1800.0, dt=1.0):
    """Return end depth in m and a JSON-compatible volume audit.

    Pass aligned terrain in m, positive Manning n and effective runoff in
    mm/h, all with the same -9999 mask. dt is a maximum step in seconds.
    """
    cell, seconds, dt = map(float, (cell, seconds, dt))
    if not all(math.isfinite(x) and x > 0 for x in (cell, seconds, dt)):
        raise ValueError("Cell width, duration and step must be positive and finite")
    z, n, rates = (np.asarray(a, dtype=float) for a in (z, manning, rates))
    active = z != ND
    if (
        z.ndim != 2
        or not active.any()
        or not np.isfinite(z).all()
        or not np.array_equal(n != ND, active)
        or not np.array_equal(rates != ND, active)
        or not np.isfinite(n).all()
        or not np.isfinite(rates).all()
        or np.any(n[active] <= 0)
        or np.any(rates[active] < 0)
    ):
        raise ValueError("Expected matching, finite 2D grids, n > 0 and runoff >= 0")

    steps = math.ceil(seconds / dt)
    dt = seconds / steps
    supply = np.where(active, rates * (dt / 3.6e6), 0)
    h = np.zeros(z.shape)
    factor = dt / cell**1.5
    owner, fall, tile = _outlets(z, active)
    edge_factor = factor / n.ravel()[owner]
    faces = []
    for a, b in ((np.s_[:-1, :], np.s_[1:, :]), (np.s_[:, :-1], np.s_[:, 1:])):
        live = active[a] & active[b]
        dz = np.where(live, z[a] - z[b], 0)
        scale = np.divide(2 * factor, n[a] + n[b], out=np.zeros_like(dz), where=live)
        faces.append((a, b, dz, np.minimum(dz, 0), np.maximum(dz, 0), scale))

    tile_loss = masked_loss = 0.0
    limited = 0
    change = np.empty_like(h)
    for _ in range(steps):
        h += supply
        change.fill(0)
        for a, b, dz, low, high, scale in faces:
            # Difference of free surfaces and wetted depth over the higher
            # bed. Using bed differences avoids cancellation in shallow water.
            head = dz + (h[a] - h[b])
            wet = np.maximum(h[a] + low, h[b] - high)
            moved, count = _transfer(wet, np.abs(head), scale)
            limited += count
            np.copysign(moved, head, out=moved)
            change[a] -= moved
            change[b] += moved
        edge = h.ravel()[owner]
        lost, count = _transfer(edge, fall + edge, edge_factor)
        limited += count
        tile_loss += lost[tile].sum()
        masked_loss += lost[~tile].sum()
        np.subtract.at(change.ravel(), owner, lost)
        h += change

    area = cell**2
    supplied = float(rates[active].sum() * (seconds * area / 3.6e6))
    stored = float(h.sum() * area)
    outflow = float((tile_loss + masked_loss) * area)
    residual = supplied - stored - outflow
    if (
        not math.isfinite(residual)
        or h.min() < 0
        or abs(residual) > 1e-10 * max(1, supplied)
    ):
        raise ArithmeticError("Invalid depth or water balance")
    h[~active] = ND
    return h, dict(
        input_m3=supplied,
        stored_m3=stored,
        outflow_m3=outflow,
        tile_m3=float(tile_loss * area),
        nodata_m3=float(masked_loss * area),
        residual_m3=residual,
        limited_faces=int(limited),
        cell_m=cell,
        seconds=seconds,
        steps=steps,
        dt_s=dt,
    )
