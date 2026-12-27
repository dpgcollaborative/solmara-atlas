"""Event runoff and GRASS watershed checks for the 100 m national model.

Run with QGIS Python, GDAL, SciPy, NumPy and pyproj. Docker supplies GRASS.
The working DEM is projected and disposable. The national surface stays intact.
"""

import argparse
import csv
import json
from pathlib import Path
import subprocess
import shutil
import tempfile

import numpy as np
from scipy import ndimage as nd
from osgeo import gdal, ogr
from pyproj import Transformer

gdal.UseExceptions()
ogr.UseExceptions()
ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/national"
ND = -9999
TO_UTM = Transformer.from_crs(4326, 32744, always_xy=True).transform
EVENTS = {"rainy": (50, "B"), "cyclone": (130, "C"), "drained": (130, "B")}
# Initial loss (mm). Lake, built, crops, scrub, forest, exposed rock.
# B and C are alternatives across the same catchments, not a soil survey.
INITIAL = {"B": [0, 0, 4, 14, 32, 42, 6], "C": [0, 0, 4, 9, 18, 22, 4]}


def runoff(p, ia):
    """SCS event excess with Ia = 0.2 S. Inputs and outputs are in mm."""
    return np.maximum(0, np.asarray(p) - ia) ** 2 / np.maximum(1e-12, p + 4 * ia)


def exposure(z):
    """Wind from the southeast. Positive gradient when climbing towards NW."""
    smooth = nd.gaussian_filter(np.maximum(0, z).astype("f8"), 20)
    gy, gx = np.gradient(smooth, 100)
    uplift = np.tanh(-(gy + gx) / (0.032 * np.sqrt(2)))
    return 0.89 + 0.9 * (1 - np.exp(-smooth / 900)) + 0.39 * uplift


def route(q, area, dest):
    """Sum a spatial field once per upstream cell. Sea cells collect the outlets."""
    ordered = np.flatnonzero(area > 0)
    if np.any((dest[ordered] < 0) | (dest[ordered] >= dest.size)):
        raise ValueError("Missing receiver")
    u = area[dest[ordered]]
    if np.any((u > 0) & (u <= area[ordered])):
        raise ValueError("Invalid receiver order")
    flow = q.astype(float).copy().ravel()
    nxt = dest.tolist()
    total = flow.tolist()
    for i in ordered[np.argsort(area[ordered])].tolist():
        total[nxt[i]] += total[i]
    return np.asarray(total)


def read(path):
    with gdal.Open(str(path)) as ds:
        return ds.ReadAsArray(), ds.GetGeoTransform(), ds.GetProjection()


def save(path, array, t, wkt, kind=gdal.GDT_Float32):
    h, w = array.shape
    with gdal.GetDriverByName("GTiff").Create(
        str(path),
        w,
        h,
        1,
        kind,
        options=[
            "TILED=YES",
            "COMPRESS=DEFLATE",
            "PREDICTOR=3" if kind == gdal.GDT_Float32 else "PREDICTOR=2",
        ],
    ) as out:
        out.SetGeoTransform(t)
        out.SetProjection(wkt)
        band = out.GetRasterBand(1)
        band.SetNoDataValue(ND)
        band.WriteArray(array)
        band.FlushCache()


def project(path, ref, method="near"):
    h, w = ref[0].shape
    geo = ref[1]
    with gdal.Warp(
        "",
        str(path),
        format="MEM",
        dstSRS=ref[2],
        outputBounds=(geo[0], geo[3] + h * geo[5], geo[0] + geo[1] * w, geo[3]),
        width=w,
        height=h,
        resampleAlg=method,
        dstNodata=ND,
        outputType=gdal.GDT_Float32,
    ) as ds:
        return ds.ReadAsArray()


def centers(t, xy):
    x, y = np.asarray(xy).T
    return np.array([(y - t[3]) / t[5] - 0.5, (x - t[0]) / t[1] - 0.5])


def sample(grid, t, xy):
    rr, cc = np.rint(centers(t, xy)).astype(int)
    return grid[rr, cc]


def mask(path, shape, t, wkt, layer=None):
    out = gdal.GetDriverByName("MEM").Create("", shape[1], shape[0], 1, gdal.GDT_Byte)
    out.SetGeoTransform(t)
    out.SetProjection(wkt)
    with ogr.Open(str(path)) as db:
        source = db.GetLayerByName(layer) if layer else db.GetLayer(0)
        gdal.RasterizeLayer(out, [1], source, burn_values=[1])
    return out.ReadAsArray().astype(bool)


def cover(base, z, t, wkt):
    land = project(base / "landcover.tif", (z, t, wkt)).astype(int)
    lost = (land <= 1) & (z > 0)
    nearest = nd.distance_transform_edt(
        land <= 1, return_distances=False, return_indices=True
    )
    land[lost] = land[tuple(nearest[:, lost])]
    for name, value in [("farmland", 3), ("built-up", 2)]:
        land[mask(base.parent / "country" / (name + ".geojson"), z.shape, t, wkt)] = (
            value
        )
    water = read(base / "water_100m.tif")[0]
    land[water == 2] = 1
    land[z <= 0] = 0
    return land


def records(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        w = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def row_areas(t, rows):
    """WGS84 cell areas by row in m². This grid has no skew."""
    from pyproj import Geod

    geod = Geod(ellps="WGS84")
    x, dx, _, y, _, dy = t
    areas = []
    for row in range(rows):
        top = y + row * dy
        area, _ = geod.polygon_area_perimeter(
            [x, x + dx, x + dx, x], [top, top, top + dy, top + dy]
        )
        areas.append(abs(area))
    return np.array(areas)[:, None]


def hydrology(base, out):
    z, t, wkt = read(base / "elevation_100m.tif")
    wet = read(base / "water_100m.tif")[0]
    active = z > 0
    land = cover(base, z, t, wkt)
    area = read(base / "contributing_area_100m.tif")[0].ravel()
    direction = read(base / "flow_direction_100m.tif")[0].ravel()
    dest = np.full(z.size, -1)
    w = z.shape[1]
    live = np.flatnonzero(active)
    dest[live] = (
        live
        + np.array([0, 1, w + 1, w, w - 1, -1, -w - 1, -w, -w + 1])[direction[live]]
    )
    weights = exposure(z)
    weights /= np.mean(weights[active])
    with ogr.Open(str(base / "national.gpkg")) as db:
        places = [
            (f["place_id"], f.geometry().GetPoint_2D(0))
            for f in db.GetLayerByName("places")
        ]
    cells = np.rint(centers(t, [p for _, p in places])).astype(int)
    cell_m2 = row_areas(t, z.shape[0])
    report = dict(
        geodesic_km2=round(float((cell_m2 * active).sum()) / 1e6, 3),
        active_cells=int(active.sum()),
        events={},
        land_cells=np.bincount(land[active]).tolist(),
    )
    rows = []
    aggregates = {}
    save(out / "cover.tif", np.where(active, land, ND), t, wkt, gdal.GDT_Int16)
    for name, (mean, soil) in EVENTS.items():
        rain = np.where(active, mean * weights, 0)
        excess = runoff(rain, np.array(INITIAL[soil])[land])
        rain = rain.astype("f4")
        excess = excess.astype("f4")
        for suffix, field in [("_mm", rain), ("_excess_mm", excess)]:
            save(out / (name + suffix + ".tif"), np.where(active, field, ND), t, wkt)
        # 1 mm on a nominal 100 m square is ten cubic metres.
        q = route(excess * 10.0, area, dest).reshape(z.shape)
        volume = float(q[~active].sum())
        if not np.isclose(volume, excess.sum(dtype=float) * 10, rtol=1e-6):
            raise ValueError("Event does not conserve direct runoff")
        aggregates[name] = q
        report["events"][name] = dict(
            soil=soil,
            mean_rain_mm=mean,
            range_mm=[round(float(f), 2) for f in np.quantile(rain[active], [0, 1])],
            rain_m3=round(float(rain.sum(dtype=float)) * 10, 2),
            outflow_m3=round(volume, 2),
            wgs84_excess_m3=round(float((cell_m2 * excess).sum()) / 1000, 2),
            wgs84_rain_m3=round(float((cell_m2 * rain).sum()) / 1000, 2),
            coefficient=round(
                float(excess.sum(dtype=float) / rain.sum(dtype=float)), 4
            ),
        )
        for (key, _), (i, j) in zip(places, cells.T):
            if wet[i, j] != 0:
                raise ValueError("A settlement does not sample a dry point")
            rows.append(
                dict(
                    place_id=key,
                    scenario=name,
                    soil=soil,
                    cover=int(land[i, j]),
                    rain_mm=round(float(rain[i, j]), 2),
                    excess_mm=round(float(excess[i, j]), 2),
                )
            )
    records(out / "places.csv", rows)
    return report, aggregates


def prepare(base, out, work, sites):
    """Match the 100 m projected lattice of the visibility study exactly."""
    ref = read(base / "visibility.tif")
    _, t, wkt = ref
    z = project(base / "elevation_100m.tif", ref, "bilinear")
    water = project(base / "water_100m.tif", ref)
    curve = project(out / "cyclone_excess_mm.tif", ref)
    # A two-metre incision is an alternate drainage-sensitivity surface only.
    # Strictly positive elevation retains coastal channels on low land.
    channel = (water == 1) & (z > 0)
    conditioned = np.where(channel, np.maximum(z * 0.1, z - 2), z)
    for name, field in [
        ("ground", z),
        ("conditioned", conditioned),
        ("excess", np.where(z > 0, curve * 10, ND)),
    ]:
        save(work / (name + ".tif"), field, t, wkt)
    for site in sites:
        # Project a native local tile on a 25 m lattice. Make fields for
        # two half-hour pulses using the wettest half-hour of an event.
        source = base / (site + "_25m.tif")
        with gdal.Warp(
            "",
            str(source),
            format="MEM",
            dstSRS=wkt,
            xRes=25,
            yRes=25,
            targetAlignedPixels=True,
            dstNodata=ND,
            resampleAlg="bilinear",
        ) as grid:
            data = grid.ReadAsArray()
            gt = grid.GetGeoTransform()
        target = (data, gt, wkt)
        classes = project(out / "cover.tif", target)
        water = project(base / "water_100m.tif", target)
        live = (data > 0) & (classes > 1)
        rough = np.array([0.0, 0.03, 0.04, 0.11, 0.16, 0.35, 0.04])

        def tile(name, a):
            save(work / (site + "_" + name + ".tif"), np.where(live, a, ND), gt, wkt)

        tile("dem", data)
        tile(
            "rough",
            np.where(water == 1, 0.035, rough[np.maximum(classes, 0).astype(int)]),
        )
        for key, event in [("light", "rainy"), ("severe", "cyclone")]:
            # Apply one sixth of the event excess over 30 minutes. Infiltration
            # was deducted once, before the distributed surface-flow simulation.
            tile(
                key,
                np.maximum(0, project(out / (event + "_excess_mm.tif"), target)) / 3,
            )


def grass(work, program, sites):
    shutil.copyfile(
        Path(__file__).with_name("grass_runoff.py"), work / "grass_runoff.py"
    )
    if program.startswith("container:"):
        cmd = ["docker", "exec", program.removeprefix("container:"), "grass"]
        script = "/analysis/" + work.name + "/grass_runoff.py"
    elif program.startswith("docker:"):
        image = program.removeprefix("docker:")
        cmd = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--platform",
            "linux/amd64",
            "--entrypoint",
            "grass",
            "--mount",
            f"type=bind,src={work.resolve()},dst=/calculation",
            image,
        ]
        script = "/calculation/grass_runoff.py"
    else:
        cmd = [program]
        script = str(work.resolve() / "grass_runoff.py")
    subprocess.run(
        [*cmd, "--tmp-project", "EPSG:32744", "--exec", "python3", script, *sites],
        check=True,
    )
    return json.loads((work / "grass_version.json").read_text())["version"]


def section(depth, bed, slope, n):
    """Steady Manning conveyance for a trapezoid with unit side slopes."""
    area = (bed + depth) * depth
    radius = area / (bed + 2 * np.sqrt(2) * depth)
    return area * radius ** (2 / 3) * np.sqrt(slope) / n


def stage(discharge, bed, slope, n):
    from scipy.optimize import brentq

    if discharge == 0:
        return 0
    return brentq(lambda depth: section(depth, bed, slope, n) - discharge, 0, 100)


def exceeds(row, multiplier, min_grade):
    """Does the widest tested bank section pass the daily mean runoff?"""
    q = section(
        row["bank_m"],
        1.25 * row["bed_m"],
        max(row["slope"], min_grade),
        row["manning"] * multiplier,
    )
    return row["runoff_m3"] > 86400 * q


def sensitivity(rows):
    groups = {}
    for name, multiplier, grade in [
        ("default", 1, 0.001),
        ("smoother", 0.9, 0.001),
        ("rougher", 1.1, 0.001),
        ("steeper_floor", 1, 0.002),
    ]:
        keys = {
            case: {
                r["crossing_id"]
                for r in rows
                if r["scenario"] == case and exceeds(r, multiplier, grade)
            }
            for case in ("drained", "cyclone")
        }
        groups[name] = dict(
            manning_multiplier=multiplier,
            min_grade=grade,
            combined=sorted(keys["cyclone"] & keys["drained"]),
            expanded=sorted(keys["cyclone"]),
        )
    return groups


def sections(base, out, flows):
    """Compare event volumes with synthetic sections at all channel crossings.

    Neither the peak multipliers nor the dimensions are observations. Screen
    fragility by varying both factors rather than labelling structures safe.
    """
    from scipy.spatial import cKDTree

    z, t, _ = read(base / "elevation_100m.tif")
    wet = read(base / "water_100m.tif")[0]
    area = read(base / "contributing_area_100m.tif")[0].ravel()
    dr = read(base / "flow_direction_100m.tif")[0].ravel()
    w = z.shape[1]
    ids = np.flatnonzero(wet == 1)
    rows, cols = np.divmod(ids, w)
    tree = cKDTree(np.stack([rows, cols], axis=1))
    steps = np.array([0, 1, w + 1, w, w - 1, -1, -w - 1, -w, -w + 1])
    links = {i: i + steps[dr[i]] for i in ids}
    above = {}
    for i, j in links.items():
        if j not in above or area[i] > area[above[j]]:
            above[j] = i
    records_out = []
    with ogr.Open(str(base / "national.gpkg")) as db:
        for f in db.GetLayerByName("net_crossings"):
            if f["kind"] == "causeway":
                continue
            distance, index = tree.query(centers(t, f.geometry().GetPoint_2D(0)))
            if distance > 1.01:
                raise ValueError(f"Crossing outside river {f['id']}")
            key = ids[index]
            a = b = key
            length = 0
            for _ in range(3):
                if a in above:
                    length += 100 * (np.sqrt(2) if dr[above[a]] % 2 == 0 else 1)
                    a = above[a]
                if b in links and wet.flat[links[b]] == 1:
                    length += 100 * (np.sqrt(2) if dr[b] % 2 == 0 else 1)
                    b = links[b]
            raw = float(z.flat[a] - z.flat[b]) / max(length, 1)
            slope = min(0.04, max(0.001, raw))
            catchment = float(area[key])
            bed = 2.2 * (1 + catchment) ** 0.45
            bank = 0.6 + 0.38 * catchment**0.24
            roughness = 0.045 if slope < 0.015 else 0.06
            qbank = section(bank, bed, slope, roughness)
            for name, run in flows.items():
                volume = run.flat[key]
                q = volume / 86400
                nominal = stage(3 * q, bed, slope, roughness)
                high = stage(6 * q, bed * 0.75, slope, roughness)
                low = stage(q, bed * 1.25, slope, roughness)
                records_out.append(
                    dict(
                        crossing_id=f["id"],
                        scenario=name,
                        reach_id=f["reach_id"],
                        kind=f["kind"],
                        modelled=f["modelled"],
                        offset_m=round(100 * distance, 1),
                        area_km2=round(catchment, 2),
                        bed_m=round(bed, 6),
                        bank_m=round(bank, 6),
                        raw_grade=round(raw, 6),
                        slope=round(slope, 10),
                        manning=roughness,
                        runoff_m3=round(volume, 1),
                        bankfull_m3s=round(float(qbank), 3),
                        lower_m=round(low, 6),
                        stage_m=round(nominal, 6),
                        upper_m=round(high, 6),
                        flag="all"
                        if low > bank
                        else "central"
                        if nominal > bank
                        else "upper"
                        if high > bank
                        else "none",
                    )
                )
    records(out / "crossings.csv", records_out)
    return {
        case: {
            k: sum(r["flag"] == k and r["scenario"] == case for r in records_out)
            for k in ("all", "central", "upper", "none")
        }
        for case in EVENTS
    }


def anchors(base):
    with ogr.Open(str(base / "national.gpkg")) as db:
        return [
            (f["source_id"], f["name"], *f.geometry().GetPoints()[-1][:2])
            for f in db.GetLayerByName("rivers")
            if str(f["importance"]) == "1" and f["end_kind"] == "mouth"
        ]


def group_exits(x, y, xy, weights, radius):
    from scipy.spatial import cKDTree

    d, i = cKDTree(xy).query(np.stack([x, y], axis=-1))
    nearby = d <= radius
    return np.bincount(i[nearby], weights=weights[nearby], minlength=len(xy))


def aligned(grid, reference):
    from osgeo import osr

    a, t, wkt = grid
    b, u, other = reference
    if (
        a.shape != b.shape
        or not np.allclose(t, u, rtol=0, atol=1e-5)
        or (
            wkt != other
            and not osr.SpatialReference(wkt=wkt).IsSame(
                osr.SpatialReference(wkt=other)
            )
        )
    ):
        raise ValueError("Invalid grid alignment")
    return grid


def exit_cells(a, d):
    valid = a != ND
    if (
        not np.array_equal(valid, d != ND)
        or not np.all(np.isfinite(a))
        or not np.isin(
            d[valid], [-8, -7, -6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6, 7, 8]
        ).all()
        or not np.any(valid & (d < 0))
    ):
        raise ValueError("Invalid GRASS direction or outlet set")
    return valid & (d < 0)


def ocean_cells(z, scaled, direction):
    # GRASS may export null weights as zero, especially outside the DEM.
    # Count the land only for total input and the coastal terminals for output.
    land = z != ND
    positive = scaled > 0
    ring = nd.binary_dilation(land, structure=np.ones((3, 3), bool))
    if (
        not np.all(np.isfinite(scaled))
        or np.any(land & ~positive)
        or np.any(positive & ~ring)
    ):
        raise ValueError("Invalid coastal support in GRASS accumulation")
    volumes = np.where(positive, scaled * 1e6, ND)
    exits = exit_cells(volumes, np.where(positive, direction, ND))
    if (exits & land).any():
        raise ValueError("Unexpected inland exit")
    return volumes, exits


def compare(base, work, out, report, flows):
    """Group adjacent exits at the mouths. Each exit has at most one owner."""
    source = anchors(base)
    lon, lat = np.array([r[2:] for r in source]).T
    xy = np.stack(TO_UTM(lon, lat), axis=-1)
    z, t, _ = read(base / "elevation_100m.tif")
    outlet = read(base / "outlet_100m.tif")[0]
    ids, count = np.unique(outlet[outlet >= 0], return_counts=True)
    rr, cc = np.divmod(ids, z.shape[1])
    x, y = TO_UTM(t[0] + (cc + 0.5) * t[1], t[3] + (rr + 0.5) * t[5])
    distances = (300, 700, 800, 1500, 2000)
    groups = {
        radius: {"national_km2": group_exits(x, y, xy, count / 100, radius)}
        for radius in distances
    }
    measures = groups[700]
    for case, run in flows.items():
        measures[case + "_m3"] = group_exits(x, y, xy, run.flat[ids], 700)
    report["routing"] = {}
    ref = read(work / "ground.tif")
    for layer in ("sfd", "mfd", "mfd_conditioned", "flow_conditioned"):
        a, t, wkt = aligned(read(work / (layer + ".tif")), ref)
        d = aligned(read(work / (layer + "_dir.tif")), ref)[0]
        valid = ref[0] != ND
        a, exit_mask = ocean_cells(ref[0], a, d)
        rr, cc = np.where(exit_mask)
        x, y = t[0] + (cc + 0.5) * t[1], t[3] + (rr + 0.5) * t[5]
        for_runoff = layer.startswith("flow")
        key = layer + ("_m3" if for_runoff else "_km2")
        value = a if for_runoff else a / 100
        outflow = float(value[exit_mask].sum(dtype=float))
        total = (
            float(read(work / "excess.tif")[0][valid].sum(dtype=float))
            if for_runoff
            else valid.sum() / 100
        )
        if not np.isclose(outflow, total, rtol=1e-8, atol=1e-6):
            raise ValueError(f"Unbalanced {layer} at the shore: {outflow} of {total}")
        report["routing"][layer] = dict(
            active=int(valid.sum()),
            outlets=int(exit_mask.sum()),
            total=round(float(total), 2),
            exits=round(outflow, 2),
            residual_pct=round(float(100 * (outflow - total) / total), 4),
        )
        for radius, group in groups.items():
            group[key] = group_exits(x, y, xy, value[exit_mask], radius)
        save(out / (key + ".tif"), np.where(valid, value, ND), t, wkt)
    records(
        out / "estuaries.csv",
        [
            dict(
                river_id=a,
                name=b,
                lon=round(x, 6),
                lat=round(y, 6),
                **{name: round(float(v[i]), 2) for name, v in measures.items()},
            )
            for i, (a, b, x, y) in enumerate(source)
        ],
    )
    columns = [
        "national_km2",
        "sfd_km2",
        "mfd_km2",
        "mfd_conditioned_km2",
        "flow_conditioned_m3",
    ]
    records(
        out / "mouth_sensitivity.csv",
        [
            dict(
                river_id=a,
                name=b,
                radius_m=radius,
                **{name: round(float(group[name][i]), 2) for name in columns},
            )
            for radius, group in groups.items()
            for i, (a, b, _, _) in enumerate(source)
        ],
    )
    return report["routing"]


def compare_surface(x, y):
    valid = x != ND
    if not np.any(valid) or not np.array_equal(valid, y != ND):
        raise ValueError("Mismatched surface-flow grids")
    x, y = x[valid], y[valid]
    if not np.all(np.isfinite([x, y])) or min(x.min(), y.min()) < 0:
        raise ValueError("Invalid surface depth")
    return dict(
        cells=x.size,
        severe_m3=round(float(x.sum(dtype=float)) * 625, 2),
        refined_m3=round(float(y.sum(dtype=float)) * 625, 2),
        severe_p99_m=round(float(np.quantile(x, 0.99)), 4),
        severe_ge_10cm=int((x >= 0.1).sum()),
        both_ge_10cm=int(((x >= 0.1) & (y >= 0.1)).sum()),
        either_ge_10cm=int(((x >= 0.1) | (y >= 0.1)).sum()),
    )


def percentile(a):
    from scipy.stats import rankdata

    valid = a != ND
    data = a[valid]
    if not data.size or not np.isfinite(data).all() or np.any(data < 0):
        raise ValueError("Invalid response for spatial ranking")
    result = np.full_like(a, ND, dtype="f4")
    result[valid] = rankdata(data, method="average") * 100 / data.size
    return result


def top_overlap(a, b):
    if not np.array_equal(a != ND, b != ND):
        raise ValueError("Mismatched concentration masks")
    x, y = a > 99, b > 99
    return round(float((x & y).sum() / max(1, (x | y).sum())), 5)


def pulse(work, out, site):
    """Report SIMWE spatial ranks separately from conservative pulse storage."""
    from surface_balance import simulate

    ref = read(work / (site + "_dem.tif"))
    dem, t, wkt = ref
    if abs(t[1] - 25) > 0.001 or abs(t[5] + 25) > 0.001:
        raise ValueError("Wrong surface spacing")
    valid = dem != ND

    def load(name):
        a = aligned(read(work / f"{site}_{name}.tif"), ref)[0]
        if not np.array_equal(valid, a != ND):
            raise ValueError(f"{site}: pulse mask changed")
        return a

    rough = load("rough")
    ranks, depths, ratios, balances = {}, {}, {}, {}
    for case in ("light", "severe", "replicate"):
        raw = load(case + "_depth")
        rates = load("light" if case == "light" else "severe")
        volume = float(rates[valid].sum(dtype=float)) * 625 / 2000
        # SIMWE solves for a transformed flow response. Treating its output
        # as water in storage would violate the pulse budget on these tiles.
        ratios[case] = round(float(raw[valid].sum(dtype=float)) * 625 / volume, 5)
        ranks[case] = percentile(raw)
        save(out / f"{site}_{case}_simwe_pct.tif", ranks[case], t, wkt)

        key = "refined" if case == "replicate" else case
        depth, budget = simulate(dem, rough, rates, dt=0.5 if key == "refined" else 1.0)
        if (
            abs(budget["input_m3"] - volume) > 0.05
            or abs(budget["residual_m3"]) > 0.05
            or budget["stored_m3"] > volume + 0.05
        ):
            raise ValueError(f"{site}: invalid {key} storage balance")
        if not np.array_equal(valid, depth != ND):
            raise ValueError("Local solver changed the land mask")
        depths[key] = depth.astype("f4")
        balances[key] = budget
        save(out / f"{site}_{key}_depth.tif", depths[key], t, wkt)

    stats = compare_surface(depths["severe"], depths["refined"])
    baseline = compare_surface(depths["light"], depths["severe"])
    stats.update(
        light_m3=baseline["severe_m3"],
        light_ge_10cm=baseline["severe_ge_10cm"],
        severe_input_m3=balances["severe"]["input_m3"],
        light_input_m3=balances["light"]["input_m3"],
        balance=balances,
        simwe_apparent_to_input=ratios,
        walker_top_jaccard=top_overlap(ranks["severe"], ranks["replicate"]),
        timestep_top_jaccard=top_overlap(
            percentile(depths["severe"]), percentile(depths["refined"])
        ),
        method_top_jaccard=top_overlap(ranks["severe"], percentile(depths["severe"])),
    )
    return stats


def build(dest, program="grass", work_root=None):
    if dest.exists():
        raise FileExistsError(dest)
    sites = ("marindi", "orvan")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with (
        tempfile.TemporaryDirectory(dir=work_root) as tmp,
        tempfile.TemporaryDirectory(dir=dest.parent) as stage_dir,
    ):
        work, out = Path(tmp), Path(stage_dir)
        from national_catalog import sha

        report, flows = hydrology(BASE, out)
        report["inputs"] = {
            name: sha(BASE / name)
            for name in (
                "national.gpkg",
                "marindi_25m.tif",
                "orvan_25m.tif",
                "elevation_100m.tif",
                "flow_direction_100m.tif",
                "outlet_100m.tif",
                "water_100m.tif",
                "contributing_area_100m.tif",
                "landcover.tif",
                "visibility.tif",
            )
        }
        report["country_inputs"] = {
            name: sha(BASE.parent / "country" / name)
            for name in ("farmland.geojson", "built-up.geojson")
        }
        report["crossings"] = sections(BASE, out, flows)
        with (out / "crossings.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        for r in rows:
            for column in ("bank_m", "bed_m", "slope", "manning", "runoff_m3"):
                r[column] = float(r[column])
        report["sensitivity"] = sensitivity(rows)
        prepare(BASE, out, work, sites)
        report["grass_version"] = grass(work, program, ["national", *sites])
        compare(BASE, work, out, report, flows)
        report["pulse"] = {s: pulse(work, out, s) for s in sites}
        report["pulse_settings"] = json.loads(
            (work / "pulse_settings.json").read_text()
        )
        (out / "audit.json").write_text(
            json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
        )
        out.rename(dest)
        print(dest, report["grass_version"], report["crossings"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path, help="A new output directory")
    cli.add_argument(
        "--grass",
        default="grass",
        help="GRASS executable, docker:image, or container:name with --work-root mounted at /analysis",
    )
    cli.add_argument("--work-root", type=Path)
    opt = cli.parse_args()
    build(opt.destination, opt.grass, opt.work_root)
