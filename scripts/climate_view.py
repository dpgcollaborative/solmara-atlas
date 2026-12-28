"""One-file offline explorer for the Solmara climate companion."""

import argparse
import base64
import csv
import gzip
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from osgeo import ogr
from PIL import Image
from scipy import ndimage as nd

from climate_model import DB, MEASURES, ROOT, csv_rows, metrics, read_json
import storm_runoff as storm


def png(a):
    data = BytesIO()
    Image.fromarray(a).save(data, format="PNG")
    return "data:image/png;base64," + base64.b64encode(data.getvalue()).decode()


def surface(folder):
    """Compact drawing values only. All displayed numbers use the tables."""
    z, gt, wkt = storm.read(ROOT / "data/national/elevation_100m.tif")

    def field(name):
        return storm.aligned(storm.read(folder / (name + ".tif")), (z, gt, wkt))[0]

    temp = field("baseline_temp_c")
    dry = field("baseline_dry_mm")
    wet = field("baseline_rain_mm") - dry
    coast = field("coast/threshold_100m")
    packed = np.stack([wet / 24, dry / 6, (temp - 5) * 10], axis=-1)
    if packed[z > 0].max() > 255 or packed[z > 0].min() < 0:
        raise ValueError("Climate range cannot be represented by the map")
    image = png(np.clip(np.round(packed), 0, 255).astype("u1"))
    h = np.maximum(z, 0)
    y, x = np.gradient(nd.gaussian_filter(h, 0.95), 100)
    shade = (1 + 1.6 * (x + y)) / np.sqrt(1 + 8 * (x * x + y * y))
    shade = np.clip(
        128 + (shade - 1) * 71 + np.clip((h - nd.gaussian_filter(h, 6)) * 0.3, -20, 20),
        26,
        218,
    )
    relief = png(np.stack([shade, coast, 0 * coast], axis=-1).astype("u1"))
    return image, relief, gt


def group(lines):
    return "".join("M" + " ".join(f"{x:.2f},{y:.2f}" for x, y in a) for a in lines)


def data(folder):
    weather, shade, gt = surface(folder)
    info = read_json(folder / "summary.json")
    keys = list(info["cases"])

    def point(x, y):
        return [
            round((float(x) - gt[0]) / gt[1], 3),
            round((float(y) - gt[3]) / gt[5], 3),
        ]

    def line(f):
        return [point(*xy[:2]) for xy in f.geometry().GetPoints()]

    with ogr.Open(str(DB)) as db:
        roads = group(
            line(f)
            for f in db.GetLayerByName("net_edges")
            if f["class"] in ("main road", "causeway")
        )
        ferry = group(
            line(f) for f in db.GetLayerByName("net_edges") if f["class"] == "ferry"
        )
        streams = group(
            line(f)
            for f in db.GetLayerByName("water_reaches")
            if f["kind"] == "river" and f["area_km2"] >= 25
        )
    sites = csv_rows(folder / "places.csv")

    def values(row):
        return [[float(row[q + s]) for s in ("_p10", "", "_p90")] for q in MEASURES]

    places = {
        p["place_id"]: dict(
            id=p["place_id"],
            name=p["name"],
            xy=point(p["longitude"], p["latitude"]),
            district=p["district"],
            population=int(p["residents"]),
            height=float(p["sampled_m"]),
            sea=float(p["sea_m"]),
            river=float(p["river_m"]),
            homes=[float(p[k]) for k in ("home_p10_m", "home_p50_m", "home_p90_m")],
            cases={},
            coast={},
            trips={},
        )
        for p in sites
    }
    for r in csv_rows(folder / "annual.csv"):
        places[r["place_id"]]["cases"][r["case"]] = values(r)
    for r in csv_rows(folder / "coast/places.csv"):
        places[r["place_id"]]["coast"][r["level_cm"]] = [
            int(r[k])
            for k in (
                "home_residents",
                "home_households",
                "screened_services",
                "home_all_dry",
                "home_any_dry",
                "screened_residents",
                "screened_centre",
            )
        ]
    for r in csv_rows(folder / "storms/hospital.csv"):
        places[r["place_id"]]["trips"][r["scenario"]] = (
            None if not r["minutes"] else round(float(r["minutes"]), 2)
        )
    hazards = read_json(folder / "storms/summary.json")
    cross = {
        r["crossing_id"]: point(r["lon"], r["lat"])
        for r in csv_rows(folder / "storms/crossings.csv")
        if r["scenario"] == "cyclone"
    }
    levels = {
        r["level_cm"]: r for r in read_json(folder / "coast/summary.json")["levels"]
    }

    def history(rows):
        data = np.asarray(
            [[float(r["temp_c"]), float(r["rain_mm"])] for r in rows]
        ).reshape(-1, 44, 12, 2)
        return metrics(data).round(2).tolist()

    with gzip.open(folder / "history.csv.gz", "rt") as fp:
        record = history(csv.DictReader(fp))
    for p, h in zip(places.values(), record, strict=True):
        p["history"] = h
    cases = {key: values(info["cases"][key]) for key in keys}
    overview = dict(
        id="all",
        name="Solmara",
        population=info["residents"],
        cases=cases,
        history=history(csv_rows(folder / "national_history.csv"))[0],
    )
    for target in [overview, *places.values()]:
        target["residential"] = {}
    for r in csv_rows(folder / "residential.csv"):
        site = overview if r["area_id"] == "XS" else places[r["area_id"]]
        site["residential"][r["case"]] = [float(r[v]) for v in MEASURES]
    # The joint annual median of precipitation needs both seasonal multipliers
    # per model. The wet and dry season medians alone do not add to it.
    base = np.array(info["cases"]["baseline"]["members"][0])
    coefficients = {}
    for key in keys:
        samples = np.array(info["cases"][key]["members"])
        coefficients[key] = (
            np.column_stack(
                [
                    samples[:, 0] - base[0],
                    samples[:, 2] / base[2],
                    samples[:, 3] / base[3],
                ]
            )
            .round(7)
            .tolist()
        )
    return dict(
        places=places,
        all=overview,
        summary=info["cases"],
        coeff=coefficients,
        roads=roads,
        ferry=ferry,
        streams=streams,
        crossings=cross,
        coast=levels,
        home_cells=sorted(
            {
                tuple(int(r[k]) for k in ("col", "row", "threshold_code"))
                for r in csv_rows(folder / "coast/home_cells.csv")
            }
        ),
        storms=hazards,
        weather=weather,
        shade=shade,
    )


def build(folder):
    encoded = json.dumps(
        data(folder), separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).replace("<", "\\u003c")
    html = Path(__file__).with_suffix(".html").read_text()
    (folder / "Climate.html").write_text(html.replace("__DATA__", encoded))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    build(cli.parse_args().folder)
