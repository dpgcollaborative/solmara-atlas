"""Export a future Solmara climatology from an offline climate folder.

Example: python climate_grid.py . ssp245_2040 rain_mm projection.tif --stat p90
Requires NumPy and GDAL Python bindings. Each cell represents a synthetic
period average. Dry means May to October and wet means November to April.
Use the same --model across variables for joint simulations. Percentile
maps summarize model spread and need not represent a single plausible year.
"""

import argparse
import csv
import json
from pathlib import Path
import shutil
import tempfile

import numpy as np
from osgeo import gdal

UNITS = {"rain_mm": "mm", "dry_mm": "mm", "wet_mm": "mm", "temp_c": "degC"}
STATS = {"p10": 0.1, "median": 0.5, "p90": 0.9}
DAYS = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
DRY = np.array([5 <= month <= 10 for month in range(1, 13)])
NODATA = -9999


def rows(path, fields):
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != fields.split():
            raise ValueError(f"{path.name} requires columns {fields}")
        for row in reader:
            if None in row or not all(row.values()) or not 1 <= int(row["month"]) <= 12:
                raise ValueError(
                    f"Invalid record in {path.name} line {reader.line_num}"
                )
            yield row


def coefficients(folder, case, models):
    """Compute one annual temperature change and two rain ratios per model."""
    rain = np.full((20, 12), np.nan)
    for row in rows(folder / "national_history.csv", "year month temp_c rain_mm"):
        year, month = int(row["year"]) - 1995, int(row["month"]) - 1
        if 0 <= year < 20:
            value = float(row["rain_mm"])
            if not np.isnan(rain[year, month]) or not np.isfinite(value) or value < 0:
                raise ValueError("Invalid or duplicate national_history.csv rainfall")
            rain[year, month] = value
    reference = rain.mean(axis=0)
    if not np.isfinite(reference).all() or (reference <= 0).any():
        raise ValueError("Need complete 1995-2014 history with positive monthly means")

    delta = np.full((len(models), 12, 2), np.nan)
    fields = "case model month temp_delta_c rain_factor"
    for row in rows(folder / "model_changes.csv", fields):
        if row["case"] != case:
            continue
        model, month = models.index(row["model"]), int(row["month"]) - 1
        t, factor = float(row["temp_delta_c"]), float(row["rain_factor"])
        if (
            not np.isnan(delta[model, month, 0])
            or not np.isfinite([t, factor]).all()
            or abs(t) > 60
            or factor <= 0
        ):
            raise ValueError(
                f"Invalid or duplicate change for {case} {row['model']} month {month + 1}"
            )
        delta[model, month] = t, factor
    if np.isnan(delta).any():
        raise ValueError(
            f"Need all 12 months of model_changes.csv for every model in {case}"
        )

    # The same monthly rainfall fractions apply everywhere within a season.
    def ratio(season):
        return np.average(delta[:, season, 1], axis=1, weights=reference[season])

    return np.average(delta[:, :, 0], axis=1, weights=DAYS), ratio(DRY), ratio(~DRY)


def baseline(folder, name):
    path = folder / f"baseline_{name}.tif"
    with gdal.OpenEx(str(path), gdal.OF_RASTER, allowed_drivers=["GTiff"]) as ds:
        ref, transform = ds.GetSpatialRef(), ds.GetGeoTransform(can_return_null=True)
        if (
            ds.RasterCount != 1
            or ref is None
            or ref.GetAuthorityCode(None) != "4326"
            or transform is None
            or not np.isfinite(transform).all()
            or transform[1] <= 0
            or transform[5] >= 0
            or transform[2]
            or transform[4]
        ):
            raise ValueError(
                f"Expected a single north-up EPSG:4326 band in {path.name}"
            )
        band = ds.GetRasterBand(1)
        # Original baseline GeoTIFFs record their units in the filenames only.
        if (
            band.GetUnitType() not in ("", UNITS[name])
            or band.GetNoDataValue() != NODATA
            or band.GetScale() not in (None, 1)
            or band.GetOffset() not in (None, 0)
        ):
            raise ValueError(
                f"Expected {UNITS[name]} with nodata {NODATA} in {path.name}"
            )
        field = band.ReadAsArray(buf_type=gdal.GDT_Float32)
        if not np.isfinite(field).all() or not (field != NODATA).any():
            raise ValueError(f"Invalid or missing values in {path.name}")
        return field, transform, ds.GetProjection()


def project(folder, measure, changes, index, stat):
    def select(values):
        return (
            values[index]
            if index is not None
            else np.quantile(values, STATS[stat], axis=0)
        )

    t, dry_factor, wet_factor = changes
    if measure == "temp_c":
        field, transform, wkt = baseline(folder, "temp_c")
        mask = field != NODATA
        if (np.abs(field[mask]) > 60).any():
            raise ValueError("Invalid baseline temperature in degrees Celsius")
        field[mask] = field[mask] + select(t)
    else:
        field, transform, wkt = baseline(folder, "rain_mm")
        season, gt, projection = baseline(folder, "dry_mm")
        mask = field != NODATA
        if (
            gt != transform
            or projection != wkt
            or not np.array_equal(mask, season != NODATA)
        ):
            raise ValueError("Mismatched rainfall grids or nodata masks")
        dry = season[mask].astype(float)
        wet = field[mask].astype(float) - dry
        if (dry <= 0).any() or (wet <= 0).any():
            raise ValueError("Expected positive dry and wet season rainfall in mm")
        if measure == "dry_mm":
            field[mask] = dry * select(dry_factor)
        elif measure == "wet_mm":
            field[mask] = wet * select(wet_factor)
        else:
            # Cell rankings can differ. Combine seasons for each member first.
            # Limit temporary model arrays to a block of valid cells.
            totals = np.empty_like(dry)
            for start in range(0, dry.size, 65536):
                block = slice(start, start + 65536)
                totals[block] = select(
                    dry[block] * dry_factor[:, None] + wet[block] * wet_factor[:, None]
                )
            field[mask] = totals
    return field, transform, wkt


def build(folder, case, measure, output, *, stat=None, model=None):
    """Write one new GeoTIFF. Defaults to the ensemble median."""
    gdal.UseExceptions()
    folder, output = Path(folder).resolve(), Path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Output already exists: {output}")
    if measure not in UNITS or (stat is not None and stat not in STATS):
        raise ValueError("Unknown measure or statistic")
    if stat is not None and model is not None:
        raise ValueError("Choose either a statistic or a model")
    info = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    models = info["models"]
    if info["reference"] != "1995-2014" or info["edition"] != "climate-1":
        raise ValueError("Expected climate-1 with a 1995-2014 reference")
    if (
        not isinstance(models, list)
        or not models
        or not all(isinstance(name, str) and name for name in models)
        or len(set(models)) != len(models)
    ):
        raise ValueError("Missing or repeated models in summary.json")
    if case == "baseline" or case not in info["cases"]:
        raise ValueError(f"Select a future case from summary.json instead of {case}")
    if model is not None and model not in models:
        raise ValueError(f"Unknown model {model}, see summary.json")
    index = models.index(model) if model is not None else None
    try:
        with np.errstate(over="raise", invalid="raise"):
            changes = coefficients(folder, case, models)
            field, transform, wkt = project(
                folder, measure, changes, index, stat or "median"
            )
    except FloatingPointError as error:
        raise ValueError(f"{measure} outside the supported numeric range") from error
    label = model or stat or "median"
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "projection.tif"
        with gdal.GetDriverByName("GTiff").Create(
            str(path),
            field.shape[1],
            field.shape[0],
            1,
            gdal.GDT_Float32,
            options=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3"],
        ) as ds:
            ds.SetGeoTransform(transform)
            ds.SetProjection(wkt)
            ds.SetMetadata(
                dict(
                    edition=info["edition"],
                    reference=info["reference"],
                    member=info["member"],
                    case=case,
                    measure=measure,
                    selection=label,
                )
            )
            band = ds.GetRasterBand(1)
            band.SetDescription(f"Solmara {case} {measure} {label}")
            band.SetUnitType(UNITS[measure])
            band.SetNoDataValue(NODATA)
            band.WriteArray(field)
        with path.open("rb") as src, output.open("xb") as dst:
            shutil.copyfileobj(src, dst)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    cli.add_argument("folder", type=Path, help="directory containing summary.json")
    cli.add_argument("case", help="future case in summary.json, e.g. ssp585_2080")
    cli.add_argument("measure", choices=UNITS)
    cli.add_argument("output", type=Path, help="new GeoTIFF path")
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument(
        "--stat", choices=STATS, help="ensemble statistic (default median)"
    )
    choice.add_argument("--model", help="one model name from summary.json")
    try:
        build(**vars(cli.parse_args()))
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        cli.error(str(error))
