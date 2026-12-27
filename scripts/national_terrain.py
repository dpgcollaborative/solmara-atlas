"""Derive nested simulation terrain from Solmara's canonical 400 m grid."""

import argparse
import csv
from heapq import heapify, heappop, heappush
import json
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, gdal_array
from scipy import ndimage as nd

SOURCE = Path(__file__).resolve().parents[1] / "data/geography"
NODATA = -9999
D8 = np.ones((3, 3), bool)


def offsets(n):
    return [1, n + 1, n, n - 1, -1, -n - 1, -n, 1 - n]


def flood(z, fixed, minimum_drop=0.002):
    """Priority flood from ocean margins and already routed channels and lakes."""
    # Pad the region so even a cropped border can drain off the edge.
    z = np.pad(z, 1)
    fixed = np.pad(fixed, 1)
    wet = z == 0
    edge = ~wet & (fixed | nd.binary_dilation(wet, D8))
    # Lists avoid numpy scalar conversions for the inner loop.
    height = z.ravel().tolist()
    queue = [(height[k], k) for k in np.flatnonzero(edge).tolist()]
    heapify(queue)
    seen = (wet | edge).ravel().tolist()
    delta = offsets(z.shape[1])
    cols = z.shape[1]
    wall = fixed.ravel().tolist()
    while queue:
        level, k = heappop(queue)
        for step in delta:
            q = k + step
            if seen[q]:
                continue
            if not wall[k] and abs(step) not in (1, cols):
                sign = 1 if step > 0 else -1
                if wall[k + sign * cols] and wall[q - sign * cols]:
                    continue
            seen[q] = True
            height[q] = max(height[q], level + minimum_drop)
            heappush(queue, (height[q], q))
    return np.array(height, dtype="f4").reshape(z.shape)[1:-1, 1:-1].copy()


def accumulate(receiver):
    """Count cells from divides downwards. Trace each catchment back from the ocean."""
    active = receiver >= 0
    waiting = np.bincount(receiver[active], minlength=receiver.size)
    area = active.astype("i4")
    level = np.flatnonzero(active & (waiting == 0))
    order = []
    while level.size:
        order.append(level)
        q = receiver[level]
        np.add.at(area, q, area[level])
        np.subtract.at(waiting, q, 1)
        level = np.unique(q[active[q] & (waiting[q] == 0)])
    if waiting.any():
        raise ValueError("Receiver cycle")
    outlet = np.arange(receiver.size, dtype="i4")
    for level in reversed(order):
        outlet[level] = outlet[receiver[level]]
    return area, outlet


def transform(gt, row=0, col=0):
    """Quarter both steps while preserving co-located pixel centres."""
    x, dx, _, y, _, dy = gt
    return (x + (col + 0.375) * dx, dx / 4, 0, y + (row + 0.375) * dy, 0, dy / 4)


def cells(gt, xy):
    x, y = np.asarray(xy).T
    return np.array([(y - gt[3]) / gt[5] - 0.5, (x - gt[0]) / gt[1] - 0.5]).T


def mask(layer, shape, gt, projection, attribute=None):
    ds = gdal.GetDriverByName("MEM").Create("", *shape[::-1], 1, gdal.GDT_Float32)
    ds.SetGeoTransform(gt)
    ds.SetProjection(projection)
    if attribute:
        gdal.RasterizeLayer(ds, [1], layer, options=[f"ATTRIBUTE={attribute}"])
    else:
        gdal.RasterizeLayer(ds, [1], layer, burn_values=[1])
    return ds.ReadAsArray()


def refine(parent, seed):
    """Coherent roughness conditioned on the known heights and local relief."""
    shape = np.array(parent.shape) * 4 - 3
    scale = shape / parent.shape

    def interpolate(field):
        return nd.zoom(field, scale, order=3)

    base = interpolate(parent)
    roughness = nd.maximum_filter(parent, 3) - nd.minimum_filter(parent, 3)
    # Generate structure at two scales and remove the part observable on
    # the parent grid. This keeps points fixed without radial bumps.
    rng = np.random.default_rng(seed)
    noise = np.zeros_like(base)
    for sigma, weight in [(1.8, 1), (0.72, 0.34)]:
        detail = nd.gaussian_filter(rng.standard_normal(base.shape, dtype="f4"), sigma)
        noise += detail * (weight / detail.std())
    noise -= interpolate(noise[::4, ::4])
    amplitude = nd.zoom(roughness, scale, order=1) * 0.025
    return np.clip(base + noise * amplitude, 0.05, parent.max()).astype("f4")


def reaches(layer, gt, z, lake):
    """Rasterise ordered bends as one-cell paths. Respect knots and shared ends."""
    n = z.shape[1]
    receiver = np.full(z.size, -1, "i4")
    for feature in layer:
        if feature["kind"] != "river":
            continue
        points = cells(gt, feature.geometry().GetPoints()).round().astype(int)
        path = [points[0]]
        for a, b in zip(points, points[1:]):
            path.extend(np.linspace(a, b, 1 + max(abs(a - b)))[1:].round().astype(int))
        path = np.asarray(path)
        keys = path[:, 0] * n + path[:, 1]
        # Cut a channel at the first receiving sea sample or lake. Begin
        # an outflow at its last open-water sample.
        stop = np.flatnonzero(z.flat[keys] == 0)
        if stop.size:
            keys = keys[: stop[0] + 1]
        water = np.flatnonzero(lake.flat[keys])
        if water.size:
            keys = keys[water[-1] :] if not water[0] else keys[: water[0] + 1]
        if len(keys) < 2:
            raise ValueError(feature["reach_id"])
        existing = receiver[keys[:-1]]
        if np.any((existing >= 0) & (existing != keys[1:])):
            raise ValueError(f"Conflicting receivers at {feature['reach_id']}")
        receiver[keys[:-1]] = keys[1:]
        # Preserve the parent's heights wherever a path hits an original
        # vertex. Other heights follow a monotone grade between these knots.
        y, x = np.divmod(keys, n)
        knots = np.flatnonzero((y % 4 == 0) & (x % 4 == 0))
        knots = np.unique(np.r_[0, knots, len(keys) - 1])
        height = z.flat[keys[knots]]
        if np.any(np.diff(height) >= 0):
            raise ValueError(f"Channel grade at {feature['reach_id']}")
        distance = np.r_[0, np.hypot(np.diff(x), np.diff(y)).cumsum()]
        # Sample the original facets on the snapped centreline. Clamp
        # interpolation errors between consecutive immutable knots, then
        # resolve rounding ties with a small share of the linear grade.
        r, c = y // 4, x // 4
        v, u = (y % 4) / 4, (x % 4) / 4
        a = z[r * 4, c * 4]
        b = z[r * 4, c * 4 + 4]
        d = z[r * 4 + 4, c * 4]
        e = z[r * 4 + 4, c * 4 + 4]
        profile = np.where(
            u + v <= 1,
            a * (1 - u - v) + b * u + d * v,
            e * (u + v - 1) + b * (1 - v) + d * (1 - u),
        )
        profile[knots] = height
        for lo, hi in zip(knots, knots[1:]):
            section = profile[lo : hi + 1]
            section[:] = np.maximum(np.minimum.accumulate(section), section[-1])
        z.flat[keys] = 0.995 * profile + 0.005 * np.interp(
            distance, distance[knots], height
        )
    # Each connected lake has one authorised exit. Expand over the level
    # surface from this cell, accepting inflows anywhere on its shore.
    labels, count = nd.label(lake, D8)
    for index in range(1, count + 1):
        inside = (labels == index).ravel()
        (spill,) = np.flatnonzero(inside & (receiver >= 0)).tolist()
        queue = [spill]
        for k in queue:
            for d in offsets(n):
                q = k + d
                if inside[q] and receiver[q] < 0:
                    receiver[q] = k
                    queue.append(q)
        if len(queue) != inside.sum():
            raise ValueError("Disconnected lake")
    return receiver.reshape(z.shape)


def route(z, fixed):
    """Steepest descending D8 on hillsides, ordered receivers on channels."""
    receiver = fixed.ravel().copy()
    k = np.flatnonzero((receiver < 0) & (z.ravel() > 0))
    heights = z.flat[k]
    best = np.zeros_like(heights)
    for i, step in enumerate(offsets(z.shape[1])):
        grade = (heights - z.flat[k + step]) / (np.sqrt(2) if i % 2 else 1)
        if i % 2:
            offset = z.shape[1] * (1 if step > 0 else -1)
            blocked = (
                (fixed.flat[k + offset] >= 0)
                & (fixed.flat[k + step - offset] >= 0)
                & (fixed.flat[k + step] < 0)
            )
            grade[blocked & (z.flat[k + step] > 0)] = 0
        take = grade > best
        best[take] = grade[take]
        receiver[k[take]] = k[take] + step
    if np.min(best) <= 0:
        raise ValueError("Unresolved sink in fine grid")
    return receiver


def banks(z, lake, channels):
    """Raise unresolved banks above still water except at the spill channel."""
    adjacent = nd.maximum_filter(lake, 3)
    land = (adjacent > 0) & (lake == 0) & ~channels
    z[land] = np.maximum(z[land], adjacent[land] + 0.04)


def valley_floor(z, fixed, lake, sites):
    """Fit the bed and both banks together, preserving every shared height.

    In tight bends a D8 centreline can cut across an interpolated hillside.
    Grade upstream from the next fixed knot, then feather residual fills
    out from the bank. Use the same slope direction as the receiver grid.
    """
    n = len(z)
    cells = np.flatnonzero((fixed >= 0) & (lake == 0))
    next_cell = fixed.flat[cells]
    dr, dc = next_cell // n - cells // n, next_cell % n - cells % n
    across = dc * n - dr
    locked = (z <= 0) | (lake > 0)
    locked[::4, ::4] = True
    minimum = np.full(z.size, np.inf, "f4")
    for bank in (cells - across, cells + across):
        valid = (fixed.flat[bank] < 0) & (z.flat[bank] > 0)
        # Prefer incision where a bank is fixed. Otherwise share the
        # adjustment with the bank, leaving room for the hillside.
        blend = np.where(locked.flat[bank], 1.0, 0.54)
        grade = z.flat[cells] + blend * np.minimum(
            z.flat[bank] - z.flat[cells] - 0.18, 0
        )
        grade = np.maximum(grade, z.flat[cells] - 18.0)
        np.minimum.at(minimum, cells[valid], grade[valid])
        next_grade = np.where(locked.flat[bank], z.flat[bank] - 0.08, grade - 0.01)
        np.minimum.at(minimum, next_cell[valid], next_grade[valid])
    # Before fitting, channel vertices are already in strict height order.
    # A branch that descends to a shared confluence can never displace it
    # above its previous level.
    for i in np.argsort(z.flat[cells]):
        k, q = cells[i], next_cell[i]
        if not locked.flat[k]:
            z.flat[k] = min(z.flat[k], max(z.flat[q] + 0.01, minimum[k], 0.05))
    fill = np.zeros_like(z)
    for bank in (cells - across, cells + across):
        desired = (
            np.minimum(
                z.flat[next_cell] + 0.16 * (z.flat[cells] - z.flat[next_cell]),
                z.flat[next_cell] + 1.5,
            )
            + 0.08
        )
        np.maximum.at(fill.ravel(), bank, desired - z.flat[bank])
    locked |= fixed >= 0
    fill[locked] = 0
    fill = np.maximum(fill, nd.maximum_filter(fill, 3) * 0.32)
    fill[locked] = 0
    fill[tuple(sites.T)] = np.minimum(fill[tuple(sites.T)], 1.0)
    z += fill
    margins = np.zeros_like(z)
    for bank in (cells - across, cells + across):
        np.maximum.at(margins.ravel(), bank, z.flat[next_cell])
    margins[locked] = 0
    return margins


def bank_notch(z, filled, fixed, start, margins):
    """Choose a short escape around a bank instead of cutting through it."""
    n = len(z)
    steps = offsets(n)
    queue = [(0.0, [start])]
    seen = set()
    while queue:
        cost, path = heappop(queue)
        k = path[-1]
        if k in seen:
            continue
        seen.add(k)
        if len(path) > 10:
            continue
        level = z.flat[start] - len(path) * 0.015
        for direction, d in enumerate(steps):
            q = k + d
            if q in seen or q < 0 or q >= z.size:
                continue
            if (
                direction % 2
                and fixed.flat[k + steps[direction - 1]] >= 0
                and fixed.flat[k + steps[(direction + 1) % 8]] >= 0
            ):
                continue
            if filled.flat[q] < level:
                # A shallow, descending sill, then the natural lower exit.
                return path[1:]
            if (
                fixed.flat[q] >= 0
                or margins.flat[q] > level
                or (q // n % 4 == 0 and q % n % 4 == 0)
            ):
                continue
            heappush(queue, (cost + 1 + max(0.0, z.flat[q] - level), path + [q]))
    return None


def condition(z, fixed, parent_flow, minimum_drop=0.002, margins=None):
    # A saddle created by finer sampling can sever the last downhill path
    # from a known parent height. Restore a graded notch only at such saddles.
    result = flood(z, fixed >= 0, minimum_drop)
    blocked = np.flatnonzero(result[::4, ::4] > z[::4, ::4])

    n = z.shape[1]
    for k in blocked:
        row, col = divmod(k, parent_flow.shape[1])
        start = row * 4 * n + col * 4
        step = offsets(n)[parent_flow[row, col] - 1]
        path = start + np.arange(5) * step
        stop = np.flatnonzero((z.flat[path] == 0) | (fixed.flat[path] >= 0))
        if stop.size:
            path = path[: stop[0] + 1]
        heights = np.linspace(z.flat[start], z.flat[path[-1]], len(path))
        if margins is not None and np.any(heights[1:-1] < margins.flat[path[1:-1]]):
            bypass = bank_notch(z, result, fixed, start, margins)
            if bypass is not None:
                grades = z.flat[start] - 0.015 * np.arange(1, len(bypass) + 1)
                z.flat[bypass] = np.minimum(z.flat[bypass], grades)
                continue
        z.flat[path[1:-1]] = np.minimum(z.flat[path[1:-1]], heights[1:-1])
    if blocked.size:
        result = flood(z, fixed >= 0, minimum_drop)
    diff = result[::4, ::4] - z[::4, ::4]
    if np.any(diff):
        raise ValueError(
            f"{np.count_nonzero(diff)} blocked parent heights, max {diff.max()}"
        )
    return result


def write_grid(path, gt, projection, grid, description):
    ds = gdal.GetDriverByName("GTiff").Create(
        str(path),
        *grid.shape[::-1],
        1,
        gdal_array.NumericTypeCodeToGDALTypeCode(grid.dtype),
        options=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=2"],
    )
    ds.SetGeoTransform(gt)
    ds.SetProjection(projection)
    ds.SetMetadataItem("DESCRIPTION", description)
    ds.GetRasterBand(1).SetNoDataValue(NODATA)
    ds.GetRasterBand(1).WriteArray(grid)
    ds.FlushCache()


def hillslope(z, step):
    return np.hypot(*np.gradient(z, step))


def gullies(z, area, fixed):
    # Scour small tributaries in steep terrain. The first routing pass
    # supplies contributing area, without assigning water volumes.
    gradient = nd.gaussian_filter(hillslope(z, 100), 1.5)
    energy = np.sqrt(np.minimum(area, 2)) * gradient
    incision = nd.gaussian_filter(14 * np.tanh(energy * 5), 0.65)
    incision -= nd.zoom(
        incision[::4, ::4],
        np.array(z.shape) / np.array(incision[::4, ::4].shape),
        order=3,
    )
    incision[fixed | (z <= 0)] = 0
    return np.where(z > 0, np.clip(z - incision, 0.05, z.max()), 0)


def local_surface(result, gt, centre, layer, projection, seed, direction, water):
    r, c = cells(gt, centre).round().astype(int) - 60
    local_gt = transform(gt, r, c)
    parent = result[r : r + 121, c : c + 121]
    z = refine(parent, seed)
    shore = mask(layer("islands"), z.shape, local_gt, projection)
    lake = mask(layer("lakes"), z.shape, local_gt, projection, "level_m")
    z[shore == 0] = 0
    z[lake > 0] = lake[lake > 0]
    z[::4, ::4] = parent
    flow = direction[r : r + 121, c : c + 121]
    streams = water[r : r + 121, c : c + 121]
    locks = np.full(z.shape, -1, "i4")
    # Keep local reaches tied to the same downstream cells at common
    # centres. The edge of a cropped region is an open boundary.
    for row, col in zip(*np.where(streams > 0)):
        start = row * 4 * z.shape[1] + col * 4
        step = offsets(z.shape[1])[flow[row, col] - 1]
        if min(row, col, 120 - row, 120 - col) == 0:
            continue
        path = start + np.arange(5) * step
        if streams[row, col] == 2:
            # Descend from the last open-water sample at the spillway.
            # Otherwise the automatic bank lip dams the local lake outlet.
            if lake.flat[path[-1]] > 0:
                continue
            path = path[np.flatnonzero(lake.flat[path] > 0)[-1] :]
        else:
            stop = np.flatnonzero((z.flat[path] == 0) | (lake.flat[path] > 0))
            if stop.size:
                path = path[: stop[0] + 1]
        z.flat[path] = np.linspace(z.flat[start], z.flat[path[-1]], len(path))
        locks.flat[path[:-1]] = path[1:]
    banks(z, lake, locks >= 0)
    locks[lake > 0] = 0
    locks[[0, -1], :] = 0
    locks[:, [0, -1]] = 0
    z[::4, ::4] = parent
    z = condition(z, locks, flow, 0.00015)
    return np.where(z > 0, z, NODATA), local_gt


def crosswalk(directory, active, water, sea):
    """Measure many-to-many overlap, keeping partial coastal cells explicit."""
    parent = gdal.Open(str(SOURCE / "outlet.tif")).ReadAsArray()
    cover = gdal.Open(str(SOURCE / "landcover.tif")).ReadAsArray()
    r, c = np.nonzero(active)
    # Halfway cases use the cell to the east or south.
    rows, cols = (r + 2) // 4, (c + 2) // 4
    coarse = parent[rows, cols]
    common = (r % 4 == 0) & (c % 4 == 0) & (water[r, c] == 0) & (cover[rows, cols] > 1)
    pairs, inverse, counts = np.unique(
        np.column_stack((sea[r, c], coarse)),
        axis=0,
        return_inverse=True,
        return_counts=True,
    )
    dry = np.bincount(inverse.ravel()[common], minlength=len(counts))
    with (directory / "basin_crosswalk.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["outlet_100m", "basin_id", "count", "shared_dry_count"])
        for (outlet, basin), n, d in zip(pairs, counts, dry):
            writer.writerow([outlet, f"BAS-{basin}" if basin >= 0 else "", n, d])
    # Compute splits only at exactly coincident dry centres. A single
    # parent outlet can feed several new exits cut through a finer shore.
    selected = dry > 0
    sizes = np.bincount(pairs[selected, 1], weights=dry[selected]).astype(int)
    largest = np.zeros_like(sizes)
    np.maximum.at(largest, pairs[selected, 1], dry[selected])
    return {
        "pairs": len(pairs),
        "nearest_parent_offshore": int((coarse < 0).sum()),
        "shared_dry_count": int(dry.sum()),
        "parent_basins_with_shared_dry": int(np.count_nonzero(sizes)),
        "split_parent_basins": int(np.sum(sizes > largest)),
        "shared_dry_outside_largest_overlap": int(np.sum(sizes - largest)),
    }


def build(output):
    gdal.UseExceptions()
    ogr.UseExceptions()
    src = gdal.Open(str(SOURCE / "elevation.tif"))
    gt = transform(src.GetGeoTransform())
    projection = src.GetProjection()
    parent = src.ReadAsArray().clip(0)
    flow = gdal.Open(str(SOURCE / "flow_direction.tif")).ReadAsArray()
    db = ogr.Open(str(SOURCE / "solmara.gpkg"), 0)
    layer = db.GetLayerByName
    z = refine(parent, 202605)
    lake = mask(layer("lakes"), z.shape, gt, projection, "level_m")
    active = (mask(layer("islands"), z.shape, gt, projection) > 0) | (lake > 0)
    locations = list(layer("places"))
    sites = (
        cells(gt, [f.geometry().GetPoint_2D(0) for f in locations]).round().astype(int)
    )
    support = np.flatnonzero(~active[tuple(sites.T)])
    active[tuple(sites.T)] = True
    z[~active] = 0
    z[::4, ::4] = parent * active[::4, ::4]
    # The western bank of Lake Indara narrows to <100 m beside a
    # lower parent sample. Reserve a one-cell lip along the low side.
    low = np.zeros_like(active)
    low[::4, ::4] = parent < nd.maximum_filter(lake, 3)[::4, ::4]
    # Exempt the existing lake's downstream channel from bank raising.
    channel = mask(layer("water_reaches"), z.shape, gt, projection) > 0
    reserved = (lake > 0) & nd.binary_dilation(low & ~channel, D8)
    lake[reserved] = 0
    z[lake > 0] = lake[lake > 0]
    fixed = reaches(layer("water_reaches"), gt, z, lake)
    banks(z, lake, fixed >= 0)
    result = condition(z, fixed, flow)
    area, _ = accumulate(route(result, fixed))
    z = gullies(result, area.reshape(z.shape) / 100, fixed >= 0).astype("f4")
    margins = valley_floor(z, fixed, lake, sites)
    banks(z, lake, fixed >= 0)
    result = condition(z, fixed, flow, margins=margins)
    receiver = route(result, fixed)
    count, outlet = accumulate(receiver)
    k = np.flatnonzero(active)
    q = receiver[k]
    if np.any((result.flat[k] <= result.flat[q]) & (lake.flat[k] == 0)):
        raise ValueError("Non-descending channel")
    if np.any((result > 0) != active):
        raise ValueError("Changed coastline")
    slope = np.rad2deg(np.arctan(hillslope(result, 100)))
    slope[lake > 0] = 0
    water = np.where(lake > 0, 2, (fixed >= 0).astype("i2"))
    direction = np.full(z.size, NODATA, "i2")
    for code, step in enumerate(offsets(z.shape[1]), 1):
        direction[k[q - k == step]] = code
    previous = np.array([f["elevation_m"] for f in locations])
    sample = result[tuple(sites.T)]
    report = {
        "parent": "Solmara 2026.5",
        "crs": "EPSG:4326",
        "nodata": NODATA,
        "vertical_reference": "metres above fictional mean sea level",
        "nominal_spacing_m": 100,
        "size": len(result),
        "active_cells": len(k),
        "sea_receivers": int(np.unique(outlet[k]).size),
        "parent_heights": int(active[::4, ::4].sum()),
        "parent_excluded_offshore": int(np.sum((parent > 0) & ~active[::4, ::4])),
        "parent_max_abs_error_m": float(
            np.abs(result[::4, ::4] - parent * active[::4, ::4]).max()
        ),
        "places_nearest_abs_error_m_p50_p95_max": np.quantile(
            np.abs(previous - sample), [0.5, 0.95, 1]
        )
        .round(3)
        .tolist(),
        "coastal_support": [
            dict(
                place=locations[i]["name"],
                source_m=previous[i],
                fine_m=round(float(sample[i]), 3),
            )
            for i in support
        ],
        "reserved_lake_bank_samples": int(reserved.sum()),
        "grids": {},
    }
    output.mkdir(parents=True, exist_ok=True)
    report["basin_crosswalk.csv"] = crosswalk(
        output, active, water, outlet.reshape(z.shape)
    )
    for name, value, description in (
        ("elevation", result, "Simulated elevation including level lakes (m)"),
        ("slope", slope, "Central-difference terrain slope in degrees"),
        ("water", water, "0 land, 1 routed channel, 2 lake"),
        ("flow_direction", direction, "D8 receiver 1 to 8, east then clockwise"),
        (
            "contributing_area",
            count.astype("f4") / 100,
            "Upstream area including this cell (nominal km²)",
        ),
        ("outlet", outlet, "Receiving ocean cell, 100 m row × 1441 + column"),
    ):
        filename = name + "_100m.tif"
        report["grids"][filename] = description
        write_grid(
            output / filename,
            gt,
            projection,
            np.where(active, value.reshape(z.shape), NODATA),
            description,
        )
    for name, table, key, target, seed in [
        ("marindi", "services", "id", "MK-001", 502),
        ("orvan", "places", "place_id", "ST-0904", 904),
    ]:
        anchor = next(f for f in layer(table) if f[key] == target)
        surface, t = local_surface(
            result,
            gt,
            anchor.geometry().GetPoint_2D(0),
            layer,
            projection,
            seed,
            direction.reshape(z.shape),
            water,
        )
        filename = name + "_25m.tif"
        description = f"{name.title()} 25 m nested relief (m), no local flow graph"
        write_grid(output / filename, t, projection, surface, description)
        report["grids"][filename] = description
    (output / "terrain.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    build(parser.parse_args().directory)
