"""Bake optional climate layers for Maps from the restored G2 research package.

Run with GDAL on PATH, as for maps/explore/atlas.mjs. Use --check to compare
the delivered layers with their source values, independent of gzip version.
"""

import argparse
from base64 import b64decode, b64encode
import csv
import gzip
import json
from pathlib import Path
import subprocess

import reference_release as release

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data/reference"
CLIMATE = REFERENCE / "climate"
OUTPUT = ROOT / "maps/climate"
EDITION = "2026.8-C3"
STRESS = [0, 7, 14, 28]
POLICIES = ("combined", "expanded")


def verify_inputs():
    manifest = REFERENCE / "SHA256SUMS"
    release.check_pointer(
        release.read(ROOT / "data/atlas.json"), release.digest(manifest)
    )
    checks = {
        name: sha
        for sha, name in (
            line.split("  ") for line in manifest.read_text().splitlines()
        )
    }
    sources = """
        catalog.json history.csv.gz national_history.csv normals.csv annual.csv national.csv
        coast/places.csv coast/summary.json coast/threshold_100m.tif
        storms/hospital.csv storms/places.csv storms/crossings.csv storms/summary.json
    """.split()
    for name in ["basemaps/cyclone_excess_mm.tif", *("climate/" + n for n in sources)]:
        if release.digest(REFERENCE / name) != checks.get(name):
            raise ValueError(f"G2 climate source changed: {name}")
    release.match(
        release.read(CLIMATE / "catalog.json"),
        dict(
            edition=EDITION,
            parent="2026.8-G2",
            occupancy="2026.8-A4",
            historical_replay="1981-2024",
            normal="1991-2020",
            projection_reference="1995-2014",
            projections=["2040-2059", "2080-2099"],
        ),
    )


def rows(name):
    opener = gzip.open if name.endswith(".gz") else open
    with opener(CLIMATE / name, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def history():
    places, national = {}, {}
    for filename in ("history.csv.gz", "national_history.csv", "normals.csv"):
        normal = filename == "normals.csv"
        for row in rows(filename):
            record = (
                places.setdefault(row["place_id"], {})
                if "place_id" in row
                else national
            )
            index = 12 * (int(row.get("year", 1981)) - 1981) + int(row["month"]) - 1
            for key, field in (("temp", "temp_c"), ("rain", "rain_mm")):
                series = record.setdefault(
                    "normal" + key.title() if normal else key, []
                )
                if index != len(series):
                    raise ValueError(f"Unexpected month in {filename}: {index}")
                series.append(float(row[field]))
    # National weather is area-weighted. Use the same calendar as the place normals.
    for key in ("temp", "rain"):
        national["normal" + key.title()] = [
            round(sum(national[key][120 + month : 480 : 12]) / 30, 4)
            for month in range(12)
        ]
    return dict(places=places, national=national)


def projection():
    # Keep model percentiles by measure. Adding seasonal medians would change the annual median.
    def values(row):
        return {
            field.split("_")[0] + suffix: float(row[field + suffix])
            for field in ("temp_c", "rain_mm", "dry_mm", "wet_mm")
            for suffix in ("", "_p10", "_p90")
        }

    places = {}
    for row in rows("annual.csv"):
        places.setdefault(row["place_id"], {})[row["case"]] = values(row)
    national = {r["case"]: values(r) for r in rows("national.csv")}
    return dict(places=places, national=national)


def gdal(*args, source=None):
    return subprocess.run(args, input=source, stdout=subprocess.PIPE, check=True).stdout


def raster(path, *, coastal=False):
    """Match the 100 m Maps terrain. Reproject for display only, never for totals."""
    x, y, width, height, step = 280000, 8910000, 1320, 1200, 100
    vrt = gdal(
        "gdalwarp",
        "-q",
        "-of",
        "VRT",
        "-t_srs",
        "EPSG:32744",
        "-r",
        "near",
        "-te",
        str(x),
        str(y - height * step),
        str(x + width * step),
        str(y),
        "-tr",
        str(step),
        str(step),
        str(path),
        "/vsistdout/",
    )
    xyz = gdal(
        "gdal_translate",
        "-q",
        "-of",
        "XYZ",
        "-ot",
        "Int16",
        "/vsistdin/",
        "/vsistdout/",
        source=vrt,
    )
    cells = [int(line.rsplit(b" ", 1)[1]) for line in xyz.splitlines()]
    if len(cells) != width * height:
        raise ValueError(f"Incomplete grid: {path.name}")
    if coastal:
        # Only previously dry cells reached by one of the five levels.
        data = [v if 1 <= v <= 5 else 0 for v in cells]
    else:
        data = [max(-1, v) for v in cells]
    return dict(x=x, y=y, width=width, height=height, step=step, data=data)


def coast():
    levels = [25, 50, 100, 200, 300]
    places, national = {}, {}

    def add(record, row):
        for key, column in (
            ("residents", "home_residents"),
            ("households", "home_households"),
            ("services", "screened_services"),
        ):
            values = record.setdefault(key, [])
            if int(row["level_cm"]) != levels[len(values)]:
                raise ValueError("Unexpected coastal level")
            values.append(int(row[column]))

    for row in rows("coast/places.csv"):
        add(places.setdefault(row["place_id"], {}), row)
    for row in release.read(CLIMATE / "coast/summary.json")["levels"]:
        add(national, row)
    return dict(
        places=places,
        national=national,
        levels=levels,
        grid=raster(CLIMATE / "coast/threshold_100m.tif", coastal=True),
    )


def crossings():
    # Positions are invariant across scenarios. Policy-specific pauses live in national.
    sites = [r for r in rows("storms/crossings.csv") if r["scenario"] == "cyclone"]
    points = "".join(f"{r['lon']} {r['lat']}\n" for r in sites)
    projected = gdal(
        "gdaltransform",
        "-s_srs",
        "EPSG:4326",
        "-t_srs",
        "EPSG:32744",
        source=points.encode(),
    )
    result = []
    for row, point in zip(sites, projected.splitlines(), strict=True):
        x, y, _ = map(float, point.split())
        result.append(
            dict(id=row["crossing_id"], kind=row["kind"], x=round(x, 2), y=round(y, 2))
        )
    return result


def storm():
    report = release.read(CLIMATE / "storms/summary.json")
    places, national = {}, dict(rain=[], runoff=[])
    for pct in STRESS:
        suffix = f"_p{pct:02}" if pct else ""
        event = report["events"]["cyclone" + suffix]
        national["rain"].append(event["mean_rain_mm"])
        area = report["active_cells"] * report["nominal_cell_m2"]
        national["runoff"].append(round(event["excess_m3"] * 1000 / area, 3))
        for policy in POLICIES:
            summary = report["hospital"][policy + suffix]
            national.setdefault(policy, []).append(
                dict(
                    crossings=summary["crossings"],
                    paused=summary["paused"],
                    unreachable=summary["unreachable"],
                    within60=summary["within60"],
                    newly=summary["newly_unreachable"],
                )
            )
    for row in rows("storms/places.csv"):
        if row["soil"] != "C":
            continue
        place = places.setdefault(row["place_id"], dict(rain=[], runoff=[]))
        if STRESS[len(place["rain"])] != int(row["increase_pct"]):
            raise ValueError("Unexpected storm pressure")
        place["rain"].append(float(row["rain_mm"]))
        place["runoff"].append(float(row["excess_mm"]))
    for row in rows("storms/hospital.csv"):
        trips = places[row["place_id"]].setdefault(row["policy"], [])
        if STRESS[len(trips)] != int(row["increase_pct"]):
            raise ValueError("Unexpected storm route scenario")
        trips.append(
            dict(
                id=row["service_id"] or None,
                minutes=float(row["minutes"]) if row["minutes"] else None,
                newly=bool(int(row["newly_unreachable"])),
            )
        )
    return dict(
        places=places,
        national=national,
        levels=STRESS,
        crossings=crossings(),
        grid=raster(REFERENCE / "basemaps/cyclone_excess_mm.tif"),
    )


def bake(check=False):
    verify_inputs()
    if not check:
        OUTPUT.mkdir(exist_ok=True)
    for build in (history, projection, coast, storm):
        topic = build.__name__
        path = OUTPUT / f"{topic}.js"
        data = dict(edition=EDITION, **build())
        raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
        prefix, suffix = f'solmaraTile("climate-{topic}","', '","climate-v1");\n'
        if check:
            wrapper = path.read_text()
            encoded = wrapper.removeprefix(prefix).removesuffix(suffix)
            if gzip.decompress(b64decode(encoded, validate=True)) != raw:
                raise ValueError(f"Climate tile out of date: {path.name}")
        else:
            encoded = b64encode(gzip.compress(raw, compresslevel=9, mtime=0)).decode()
            path.write_text(prefix + encoded + suffix)
        print(
            f"{path.name}: {len(data['places'])} places, {path.stat().st_size:,} bytes",
            flush=True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--check",
        action="store_true",
        help="Compare existing payloads with the research data",
    )
    bake(cli.parse_args().check)
