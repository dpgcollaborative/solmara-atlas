"""An offline, matched-model climate companion to the national atlas."""

import argparse
import calendar
import csv
import gzip
import io
import json
from pathlib import Path
import tempfile
import shutil

import numpy as np
from scipy import ndimage as nd
from osgeo import ogr
from osgeo_utils.samples import validate_gpkg

import climate_event
import climate_coast
import national_catalog as nc
import place_setting
import storm_runoff as storm
import study_catalog

ROOT = nc.ROOT
SOURCES = ROOT / "data/climate_inputs"
DB = ROOT / "data/current/solmara.gpkg"
PERIODS = ("2040-2059", "2080-2099")
PATHWAYS = ("ssp126", "ssp245", "ssp370", "ssp585")
MONTHS = range(1, 13)
YEARS = range(1981, 2025)
DRY = np.array([5 <= i <= 10 for i in MONTHS])
DAYS = np.array([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
PERCENTILES = (0.1, 0.5, 0.9)
MEASURES = ("temp_c", "rain_mm", "dry_mm", "wet_mm")
EDITION = "climate-1"
LAPSE = 0.0065


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, obj):
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def transfer(past, future):
    """Delta method. Temperature in degrees and precipitation as a ratio."""
    for x in (past, future):
        if (
            not np.isfinite(x).all()
            or (x[..., 1] <= 0).any()
            or (np.abs(x[..., 0]) > 60).any()
        ):
            raise ValueError("Invalid reference or projection month")
    return np.stack(
        (future[..., 0] - past[..., 0], future[..., 1] / past[..., 1]), axis=-1
    )


def metrics(monthly):
    t, p = monthly[..., 0], monthly[..., 1]
    return np.stack(
        (
            np.average(t, axis=-1, weights=DAYS),
            p.sum(axis=-1),
            p[..., DRY].sum(axis=-1),
            p[..., ~DRY].sum(axis=-1),
        ),
        axis=-1,
    )


def power_series(key):
    power = read_json(SOURCES / (key + ".json"))
    if (
        power["messages"]
        or power["parameters"]["PRECTOTCORR"]["units"] != "mm/day"
        or power["parameters"]["T2M"]["units"] != "C"
    ):
        raise ValueError("Unexpected POWER variables")
    record = power["properties"]["parameter"]
    raw = np.array(
        [
            [
                [
                    record["T2M"][f"{y}{i:02}"],
                    record["PRECTOTCORR"][f"{y}{i:02}"] * calendar.monthrange(y, i)[1],
                ]
                for i in MONTHS
            ]
            for y in YEARS
        ]
    )
    if not np.isfinite(raw).all() or (raw < 0).any() or (raw[:, :, 0] > 50).any():
        raise ValueError("Missing or invalid tropical weather data")
    return raw


def inputs():
    source = read_json(SOURCES / "sources.json")
    nc.validate_sources(SOURCES, {k: v["sha256"] for k, v in source["sources"].items()})
    raw = power_series("power")
    # Transfer monthly variations only. The national normal and the POWER
    # cell differ strongly, especially in the dry season.
    target = np.array([source["normals"][v] for v in MEASURES[:2]]).T
    adj = transfer(raw[:30].mean(axis=0), target)
    weather = raw.copy()
    weather[:, :, 0] += adj[:, 0]
    weather[:, :, 1] *= adj[:, 1]
    hist = read_json(SOURCES / "past.json")["data"]
    fut = read_json(SOURCES / "future.json")["data"]
    keys = ("tas", "pr")
    models = sorted(
        set.intersection(
            *(set(hist[v]) for v in keys),
            *(set(fut[v][p][s]) for v in keys for p in PERIODS for s in PATHWAYS),
        )
    )
    if len(models) != 16:
        raise ValueError("Inconsistent common model set")

    def extract(data, start):
        return np.array(
            [
                [[data[v][m]["COM"][f"{start}-{i:02}"] for v in keys] for i in MONTHS]
                for m in models
            ]
        )

    ref = extract(hist, "1995")
    changes = {}
    for s in PATHWAYS:
        for period in PERIODS:
            end = extract({v: fut[v][period][s] for v in keys}, period[:4])
            changes[s + "_" + period[:4]] = transfer(ref, end)
    meta = dict(
        models=models,
        member="r1i1p1f1",
        discarded=sorted(set(hist["pr"]) - set(models)),
        reference="1995-2014",
        history="1981-2024",
        normal="1991-2020",
        calibration="1981-2010",
        periods=PERIODS,
        pathways=PATHWAYS,
        raw_power_1981_2010_mm=round(float(raw[:30, :, 1].sum(axis=1).mean()), 3),
    )
    return weather, changes, meta


def write_rows(path, rows):
    it = iter(rows)
    first = next(it)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=first.keys())
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(it)


def csv_rows(path):
    with path.open(encoding="utf-8", newline="") as fp:
        return list(csv.DictReader(fp))


def field(z, water, transform):
    """SE trades deposit rain as they ascend. Test upwind shelter at two scales."""
    surface = np.maximum(z, 0).astype(float)
    smooth = nd.gaussian_filter(surface, 20)
    gy, gx = np.gradient(smooth, 100)
    uplift = np.tanh(-(gy + gx) / (0.035 * np.sqrt(2)))
    ridge = np.maximum(
        *[nd.shift(smooth, (-k, -k), order=1, mode="constant") for k in (36, 80)]
    )
    lee = np.tanh(np.maximum(ridge - smooth, 0) / 700)
    # Broad middle-elevation cloud belt with a falloff near the summits.
    belt = (1 - np.exp(-smooth / 620)) * np.exp(-np.maximum(0, smooth - 1700) / 1800)
    # A weaker rain shadow in the monsoonal half of the year.
    wet = np.clip(0.99 + 1.48 * belt + 0.38 * uplift - 0.31 * lee, 0.47, 3)
    dry = np.clip(0.92 + 1.72 * belt + 0.62 * uplift - 0.48 * lee, 0.29, 3.4)
    land = (z > 0) & (water != 2)
    if not np.any(land):
        raise ValueError("No land")
    weights = storm.row_areas(transform, z.shape[0])
    # Scale each pattern to unit land mean, then calibrate the combined record.
    for arr in wet, dry:
        arr *= (weights * land).sum() / (arr * weights * land).sum()
    return wet, dry, land, weights


def records():
    with ogr.Open(str(DB)) as db:
        return sorted(
            [
                dict(
                    place_id=f["place_id"],
                    name=f["name"],
                    residents=f["residents"],
                    households=f["households"],
                    district_code=f["district_code"],
                    district=f["district_name"],
                    livelihood_zone=f["zone"],
                    commune_code=f["commune_code"],
                    province_code=f["province_code"],
                    longitude=f.geometry().GetX(),
                    latitude=f.geometry().GetY(),
                    elevation_m=f["elevation_m"],
                )
                for f in db.GetLayerByName("places")
            ],
            key=lambda r: r["place_id"],
        )


def component_tables(out, db):
    # Use the same portable keys in the CSV and GeoPackage views. A unique
    # index prevents duplicate place, model or month joins inside each case.
    for name, key in [
        ("annual", "place_id case"),
        ("residential", "area_id case"),
        ("monthly", "place_id case month"),
        ("national", "case"),
        ("districts", "district_code case"),
        ("model_changes", "case model month"),
    ]:
        table = db.CreateLayer(name, geom_type=ogr.wkbNone)
        data = csv_rows(out / (name + ".csv"))
        columns = list(data[0])
        types = []
        for field in columns:
            convert, kind = (
                (str, ogr.OFTString)
                if field
                in {"case", "area_id", "place_id", "model", "district", "district_code"}
                else (int, ogr.OFTInteger)
                if field in {"month", "residents"} or field.endswith("_higher")
                else (float, ogr.OFTReal)
            )
            types.append(convert)
            col = ogr.FieldDefn(field, kind)
            col.SetNullable(False)
            table.CreateField(col)
        table.StartTransaction()
        definition = table.GetLayerDefn()
        for row in data:
            f = ogr.Feature(definition)
            for i, (column, convert) in enumerate(zip(columns, types)):
                f.SetField(i, convert(row[column]))
            table.CreateFeature(f)
        table.CommitTransaction()
        fields = ",".join('"' + v + '"' for v in key.split())
        db.ExecuteSQL(f'CREATE UNIQUE INDEX "{name}_key" ON "{name}" ({fields})')


def residence(out, places, ref, z, wet, dry):
    """Combine the two season factors and altitude at occupied cells, per place."""
    ids = {p["place_id"]: i for i, p in enumerate(places)}
    totals = np.zeros((len(ids), 4))
    cells = {}
    for link in csv_rows(out / "coast/home_cells.csv"):
        key, i, j = link["place_id"], int(link["row"]), int(link["col"])
        n = int(link["residents"])
        totals[ids[key]] += n * np.array([1, z[i, j] * LAPSE, wet[i, j], dry[i, j]])
        record = cells.setdefault(
            (i, j),
            dict(
                row=i,
                col=j,
                threshold_code=int(link["threshold_code"]),
                occupied_doors=0,
                households=0,
                residents=0,
            ),
        )
        for field in ("residents", "households", "occupied_doors"):
            record[field] += int(link[field])
    counts = totals[:, 0]
    if not np.array_equal(counts, [p["residents"] for p in places]):
        raise ValueError("Missing or repeated residents in the population grid")
    cooling, wet_factor, dry_factor = (totals[:, 1:] / counts[:, None]).T
    # In 1995–2014 the four weather signals share the same monthly normals.
    # Temperature is additive and rainfall is linear in each seasonal factor.
    # Averaging the three inputs is therefore exact before taking quantiles.
    return scaled(ref, cooling, wet_factor, dry_factor), cells


def service_sites(out, src):
    """Keep authored meeting points. Describe the actual incident travel edges."""
    nodes = {r["id"]: r["node_id"] for r in src.GetLayerByName("net_stops")}
    by_node = {}
    for e in src.GetLayerByName("net_edges"):
        for key in ("from_node", "to_node"):
            by_node.setdefault(e[key], []).append(e.items())
    screen = {
        r["service_id"]: int(r["screened"])
        for r in csv_rows(out / "coast/services.csv")
        if r["level_cm"] == "100"
    }
    rows = []
    for f in src.GetLayerByName("services"):
        k = f["id"]
        edges = by_node[nodes[k]]
        classes = sorted({e["class"] for e in edges})
        placement = f["placement"]
        if placement == "near the landing road" and classes == ["trail"]:
            placement = "near the landing trail"
        rows.append(
            dict(
                service_id=k,
                name=f["name"],
                category=f["category"],
                place_id=f["settlementId"],
                longitude=f.geometry().GetX(),
                latitude=f.geometry().GetY(),
                placement=placement,
                edge_classes=" | ".join(classes),
                dry_vehicle=int(any(e["dry_vehicle"] for e in edges)),
                rainy_vehicle=int(any(e["rainy_vehicle"] for e in edges)),
                screened_1m=screen[k],
            )
        )
    write_rows(out / "service_sites.csv", rows)
    return rows


def spatial_table(dst, crs, name, rows, key, gt=None):
    """Use one geometry per site or occupied cell, including multi-place cells."""
    layer = dst.CreateLayer(name, crs, ogr.wkbPoint if gt is None else ogr.wkbPolygon)
    for field, value in rows[0].items():
        col = ogr.FieldDefn(
            field,
            {str: ogr.OFTString, float: ogr.OFTReal, int: ogr.OFTInteger}[type(value)],
        )
        if field == key:
            col.SetUnique(True)
        col.SetNullable(False)
        layer.CreateField(col)
    layer.StartTransaction()
    definition = layer.GetLayerDefn()
    for row in rows:
        f = ogr.Feature(definition)
        for column, v in row.items():
            f.SetField(column, v)
        if gt is None:
            geom = ogr.Geometry(ogr.wkbPoint)
            geom.AddPoint_2D(row["longitude"], row["latitude"])
        else:
            i, j = row["row"], row["col"]
            ring = ogr.Geometry(ogr.wkbLinearRing)
            for x, y in ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i), (j, i)):
                ring.AddPoint_2D(gt[0] + x * gt[1], gt[3] + y * gt[5])
            geom = ogr.Geometry(ogr.wkbPolygon)
            geom.AddGeometry(ring)
        f.SetGeometry(geom)
        layer.CreateFeature(f)
    layer.CommitTransaction()
    if gt is not None:
        dst.ExecuteSQL('CREATE UNIQUE INDEX cell_key ON home_grid ("row","col")')


def geodata(out, rows, cells, gt):
    file = out / "climate.gpkg"
    with (
        ogr.Open(str(DB)) as parent,
        ogr.GetDriverByName("GPKG").CreateDataSource(str(file)) as dst,
    ):
        dst.CopyLayer(parent.GetLayerByName("islands"), "islands")
        crs = parent.GetLayerByName("places").GetSpatialRef()
        spatial_table(dst, crs, "places", rows, "place_id")
        spatial_table(
            dst, crs, "service_sites", service_sites(out, parent), "service_id"
        )
        spatial_table(dst, crs, "home_grid", list(cells.values()), None, gt)
        component_tables(out, dst)
    errors = validate_gpkg.check(
        str(file), abort_at_first_error=False, extra_checks=True, warning_as_error=True
    )
    if errors:
        raise ValueError(str(errors[:3]))


def scaled(weather, cooling, wet, dry):
    """Apply one common calendar to sites, cells or area-weighted means."""
    coeff = np.where(DRY, np.asarray(dry)[..., None], np.asarray(wet)[..., None])
    return np.stack(
        (weather[..., 0] - np.asarray(cooling)[..., None], weather[..., 1] * coeff),
        axis=-1,
    )


def apply(reference, deltas):
    return np.stack(
        (reference[..., 0] + deltas[..., 0], reference[..., 1] * deltas[..., 1]),
        axis=-1,
    )


def spread(summary, names=MEASURES):
    return {
        name + suffix: round(float(v), 3)
        for suffix, vs in zip(("_p10", "", "_p90"), summary)
        for name, v in zip(names, vs)
    }


def tables(out, places, history, changes, national, homes):
    base = history[:, 14:34].mean(axis=1)
    # The model axis always stays intact until after the requested aggregation.
    ids = [p["place_id"] for p in places]
    districts = {p["district_code"]: p["district"] for p in places}
    weights = np.array([p["residents"] for p in places])
    masks = {
        key: np.array([p["district_code"] == key for p in places]) for key in districts
    }
    national_cases = {}
    reference = national[14:34].mean(axis=0)
    annual, monthly, areas, residential = [], [], [], []
    for key in ["baseline", *changes]:
        if key == "baseline":
            panels = base[None, ...]
            occupied = homes[None, ...]
            mean = reference[None, ...]
        else:
            panels = apply(base[None, ...], changes[key][:, None, :, :])
            occupied = apply(homes[None, ...], changes[key][:, None, :, :])
            mean = apply(reference[None, ...], changes[key])
        dist = metrics(mean)
        national_cases[key] = dict(
            **spread(np.quantile(dist, PERCENTILES, axis=0)),
            **{
                name + "_higher": int(
                    np.count_nonzero(dist[:, i] > metrics(reference)[i])
                )
                for i, name in enumerate(MEASURES)
            },
            monthly=np.quantile(mean, PERCENTILES, axis=0).round(4).tolist(),
            members=dist.round(4).tolist(),
        )
        q = np.quantile(metrics(panels), PERCENTILES, axis=0)
        qm = np.quantile(panels, PERCENTILES, axis=0)
        for i, k in enumerate(ids):
            annual.append(dict(place_id=k, case=key, **spread(q[:, i])))
            for month in MONTHS:
                monthly.append(
                    dict(
                        place_id=k,
                        case=key,
                        month=month,
                        **spread(qm[:, i, month - 1], MEASURES[:2]),
                    )
                )
        estimates = np.quantile(metrics(occupied), PERCENTILES, axis=0)
        for i, k in enumerate(ids):
            residential.append(
                dict(
                    area_id=k,
                    case=key,
                    residents=int(weights[i]),
                    **spread(estimates[:, i]),
                )
            )
        at_home = metrics(np.average(occupied, axis=1, weights=weights))
        residential.append(
            dict(
                area_id="XS",
                case=key,
                residents=int(weights.sum()),
                **spread(np.quantile(at_home, PERCENTILES, axis=0)),
            )
        )
        for d, mask in sorted(masks.items()):
            a = metrics(np.average(occupied[:, mask], axis=1, weights=weights[mask]))
            areas.append(
                dict(
                    district_code=d,
                    district=districts[d],
                    case=key,
                    residents=int(weights[mask].sum()),
                    **spread(np.quantile(a, PERCENTILES, axis=0)),
                )
            )
    write_rows(out / "annual.csv", annual)
    write_rows(out / "monthly.csv", monthly)
    write_rows(out / "districts.csv", areas)
    write_rows(out / "residential.csv", residential)
    write_rows(
        out / "normals.csv",
        (
            dict(place_id=k, month=month, temp_c=round(t, 3), rain_mm=round(p, 3))
            for k, station in zip(ids, history[:, 10:40].mean(axis=1))
            for month, (t, p) in enumerate(station, 1)
        ),
    )
    with (
        gzip.GzipFile(out / "history.csv.gz", "wb", mtime=0) as compressed,
        io.TextIOWrapper(compressed, encoding="utf-8", newline="") as fp,
    ):
        table = csv.writer(fp, lineterminator="\n")
        table.writerow(["place_id", "year", "month", "temp_c", "rain_mm"])
        for k, station in zip(ids, history):
            table.writerows(
                (k, y, i, f"{t:.3f}", f"{p:.3f}")
                for y, year in zip(YEARS, station)
                for i, (t, p) in enumerate(year, 1)
            )
    return national_cases


# Four broad zones for the temporal weather pattern. The coordinates refer
# to fictional centres, not the original MERRA-2 cells in the input URLs.
ZONES = {
    "power": (79.22, -10.15),
    "fomboni": (79.48, -10.55),
    "ouani": (79.97, -10.07),
    "dzaoudzi": (80.07, -10.78),
}


def regional(weather, z, gt, wet, dry, mean, cooling, at):
    """Blend actual monthly variability while keeping a shared reference cycle."""
    ref = weather[14:34].mean(axis=0)
    y, x = np.ogrid[: z.shape[0], : z.shape[1]]
    lon, lat = gt[0] + (x + 0.5) * gt[1], gt[3] + (y + 0.5) * gt[5]

    def weight(e, n):
        return np.exp(
            -(((lon - e) * 109.45) ** 2 + ((lat - n) * 110.61) ** 2) / (2 * 35**2)
        )

    total = sum(weight(*p) for p in ZONES.values())
    sites = np.zeros((len(at(z)), *weather.shape))
    country = np.zeros_like(weather)
    for name, p in ZONES.items():
        w = weight(*p) / total
        raw = power_series(name)
        cycle = raw[14:34].mean(axis=0)
        donor = np.stack(
            (
                raw[..., 0] - cycle[:, 0] + ref[:, 0],
                raw[..., 1] * ref[:, 1] / cycle[:, 1],
            ),
            axis=-1,
        )
        sites += at(w)[:, None, None, None] * donor
        country[..., 0] += mean(w) * donor[..., 0]
        country[..., 1] += np.where(DRY, mean(w * dry), mean(w * wet)) * donor[..., 1]
    country[..., 0] -= mean(cooling)
    scale = 2100 / np.mean(country[:30, :, 1].sum(axis=1))
    country[..., 1] *= scale
    wet *= scale
    dry *= scale
    return country, scaled(
        sites, at(cooling)[:, None], at(wet)[:, None], at(dry)[:, None]
    )


def analogue():
    """CCKP annual ensemble_all diagnostics. Never use as local estimates."""
    series = read_json(SOURCES / "annual.json")["data"]
    normal = read_json(SOURCES / "yearbase.json")["data"]
    for s in PATHWAYS:
        for period in PERIODS:
            for indicator in sorted(series):
                change = series[indicator][period]
                if indicator in ("tas", "tasmax", "tasmin", "txx"):
                    unit = "degC"
                elif indicator == "prpercnt":
                    unit = "percent"
                elif indicator in ("pr", "rx1day", "rx5day"):
                    unit = "mm"
                else:
                    unit = "days"
                # CCKP labels annual climatologies in July of their first year.
                yield dict(
                    country="COM",
                    case=s + "_" + period[:4],
                    period=period,
                    indicator=indicator,
                    unit=unit,
                    reference_median=normal[indicator]["COM"]["1995-07"]
                    if indicator in normal
                    else "",
                    **{
                        "delta_" + q: round(change[q][s]["COM"][period[:4] + "-07"], 3)
                        for q in ("p10", "median", "p90")
                    },
                )


def generate(out):
    weather, changes, info = inputs()
    places = records()
    z, gt, wkt = storm.read(storm.BASE / "elevation_100m.tif")
    water = storm.aligned(storm.read(storm.BASE / "water_100m.tif"), (z, gt, wkt))[0]
    wet, dry, land, weights = field(z, water, gt)
    area = weights * land

    def mean(a):
        return float((a * area).sum() / area.sum())

    cooling = LAPSE * z.astype(float)
    coords = [(p["longitude"], p["latitude"]) for p in places]

    def at(grid):
        return storm.sample(grid, gt, coords)

    if not at(land).all():
        raise ValueError("Invalid place on climate surface")
    national, time = regional(weather, z, gt, wet, dry, mean, cooling, at)
    ref = weather[14:34].mean(axis=0)
    # Together these fields support projections at the original grid cells.
    # Include the lakes for runoff, but keep the reported mean over land.
    temperature = metrics(ref)[0] - cooling
    dry_rain = metrics(ref)[2] * dry
    rain = dry_rain + metrics(ref)[3] * wet
    for name, value in (
        ("temp_c", temperature),
        ("rain_mm", rain),
        ("dry_mm", dry_rain),
    ):
        storm.save(
            out / ("baseline_" + name + ".tif"), np.where(z > 0, value, -9999), gt, wkt
        )
    values = metrics(time[:, 14:34].mean(axis=1))
    climate_coast.build(out)
    climate_event.build(out)
    homes, cells = residence(out, places, ref, z, wet, dry)
    coast = {
        r["place_id"]: (int(r["home_residents"]), int(r["screened_residents"]))
        for r in csv_rows(out / "coast/places.csv")
        if r["level_cm"] == "100"
    }
    access = {
        r["place_id"]: int(r["newly_unreachable"]) * int(r["residents"])
        for r in csv_rows(out / "storms/hospital.csv")
        if r["scenario"] == "combined_p14"
    }
    if set(coast) != set(access) or len(coast) != 415:
        raise ValueError("Inconsistent geography keys")
    setting = place_setting.settings(review_path=out / "terrain_review.csv")
    if set(setting) != set(coast):
        raise ValueError("Missing address settlement")
    for p, row, e, w, d in zip(places, values, at(z), at(wet), at(dry)):
        key = p["place_id"]
        p.update(
            **{n: round(float(v), 3) for n, v in zip(MEASURES, row)},
            sampled_m=round(float(e), 4),
            wet_factor=round(float(w), 8),
            dry_factor=round(float(d), 8),
            **setting[key],
            coast_1m=coast[key][0],
            coast_samples_1m=coast[key][1],
            stranded_14=access[key],
        )
    write_rows(out / "places.csv", places)
    info.update(
        edition=EDITION,
        parent=study_catalog.RELEASE,
        places=len(places),
        households=sum(p["households"] for p in places),
        residents=sum(p["residents"] for p in places),
        area_km2=round(float(area.sum() / 1e6), 3),
        lapse_c_km=1000 * LAPSE,
        weather_centres=ZONES,
        weather_scale_km=35,
        normal_rain_mm=round(float(metrics(national[10:40].mean(axis=0))[1]), 3),
        cases=tables(out, places, time, changes, national, homes),
    )
    write_rows(
        out / "model_changes.csv",
        (
            dict(
                case=key,
                model=model,
                month=month,
                temp_delta_c=round(float(t), 5),
                rain_factor=round(float(r), 9),
            )
            for key, data in changes.items()
            for model, series in zip(info["models"], data)
            for month, (t, r) in enumerate(series, 1)
        ),
    )
    write_rows(
        out / "national_history.csv",
        (
            dict(year=y, month=i, temp_c=round(t, 4), rain_mm=round(p, 4))
            for y, values in zip(YEARS, national)
            for i, (t, p) in enumerate(values, 1)
        ),
    )
    write_rows(
        out / "national.csv",
        (
            dict(
                case=key,
                **{k: v for k, v in values.items() if k not in ("members", "monthly")},
            )
            for key, values in info["cases"].items()
        ),
    )
    write_rows(out / "comoros.csv", analogue())
    geodata(out, places, cells, gt)
    write_json(out / "summary.json", info)
    shutil.copytree(SOURCES, out / "sources")


def build(folder):
    if folder.exists():
        raise FileExistsError(folder)
    study_catalog.verify(DB.parent)
    with tempfile.TemporaryDirectory() as work:
        generate(Path(work))
        shutil.copytree(work, folder)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    build(cli.parse_args().folder)
