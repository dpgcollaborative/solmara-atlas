"""Generate a self-contained, offline exploration of the P1 planning scenario."""

import argparse
import base64
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import numpy as np
from osgeo import gdal

from hillside_overview import project, chart, xy
from population_households import VERSION, DATE, G2, open_db, read_csv

CELL = ["residents", "number_unknown", "unknown_grade", "known_steps"]
for season in ("dry", "rainy"):
    for mode in ("", "_foot", "_pyr"):
        CELL.extend(season + mode + s for s in ("60", "120", "_cut"))


def hillshade(reference):
    """Render the official 100 m model in the metric frame used by the SVG."""
    gdal.UseExceptions()
    grid = gdal.Warp(
        "",
        str(reference / "basemaps/elevation_100m.tif"),
        format="MEM",
        dstSRS="EPSG:32744",
        outputBounds=(272000, 8783400, 421600, 8917000),
        xRes=100,
        yRes=100,
        dstNodata=0,
        resampleAlg="bilinear",
        outputType=gdal.GDT_Float32,
    )
    z = np.clip(grid.ReadAsArray(), 0, 3500)
    if z.shape != (1336, 1496) or z.max() < 2500:
        raise ValueError("Check terrain frame")
    dy, dx = np.gradient(z, 100)
    shade = (0.8 + 0.58 * (dx + dy)) / np.sqrt(1 + dx * dx + dy * dy)
    light = np.clip(1 + (shade - 0.8) * 0.82, 0.5, 1.15)
    target = gdal.GetDriverByName("MEM").Create("", 1496, 1336, 3, gdal.GDT_Byte)
    ramp = np.array(
        [
            [244, 236, 206],
            [207, 219, 179],
            [155, 188, 153],
            [110, 156, 132],
            [180, 165, 122],
            [216, 186, 141],
            [246, 236, 222],
        ]
    )
    for i, channel in enumerate(ramp.T):
        tint = np.interp(z, [0, 100, 300, 800, 1500, 2200, 3000], channel)
        target.GetRasterBand(i + 1).WriteArray(
            np.clip(tint * light, 0, 255).astype("uint8")
        )
    path = "/vsimem/population_relief.png"
    try:
        gdal.GetDriverByName("PNG").CreateCopy(path, target).FlushCache()
        return base64.b64encode(gdal.VSIGetMemFileBuffer_unsafe(path)).decode("ascii")
    finally:
        gdal.Unlink(path)


def numbers(record, skip=()):
    return {k: int(v) if v.isdigit() else v for k, v in record.items() if k not in skip}


def unique(rows, key):
    result = {}
    for r in rows:
        k = r[key]
        if k in result:
            raise ValueError(f"Duplicate {key} {k}")
        result[k] = r
    return result


def spatial(reference, out):
    base = unique(read_csv(out / "places.csv"), "place_id")
    with closing(open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "select place_id,geom,elevation_m from places order by place_id"
        ).fetchall()
        layer = chart(db)
        del layer["bands"]
        layer["relief"] = hillshade(reference)
        places = {}
        for row, point in zip(rows, project(rows), strict=True):
            pid = row["place_id"]
            x, y = xy(point.coords[0])
            places[pid] = dict(
                **numbers(base[pid]),
                x=x,
                y=y,
                elevation=row["elevation_m"],
                ages=[],
                cells=[],
            )
    if base.keys() != places.keys():
        raise ValueError("Map and population disagree")
    for r in read_csv(out / "ages.csv"):
        ages = places[r["place_id"]]["ages"]
        if len(ages) != int(r["age_years"]):
            raise ValueError("Out-of-order age counts")
        ages.append(int(r["residents"]))
    for r in read_csv(out / "access/cells.csv"):
        places[r["place_id"]]["cells"].append(
            [int(r["coast_code"]), r["age_band"], *(int(r[k]) for k in CELL)]
        )
    for key, filename in (
        ("reg", "registration/places.csv"),
        ("numbers", "events/numbering.csv"),
        ("school", "schools/places.csv"),
    ):
        joined = unique(read_csv(out / filename), "place_id")
        if joined.keys() != places.keys():
            raise ValueError("Incomplete joining table " + filename)
        for k, r in joined.items():
            places[k][key] = numbers(
                r, ("place_id", "name", "district_code", "zone", "residents")
            )
    return places, layer


def payload(reference, out):
    places, layer = spatial(reference, out)
    districts = {p["district_code"]: p["district_name"] for p in places.values()}
    profiles = {}
    for scope, key in (
        ("places", "place_id"),
        ("districts", "district_code"),
        ("national", "name"),
    ):
        for code, r in unique(read_csv(out / f"sensitivity/{scope}.csv"), key).items():
            profiles[code if scope != "national" else "XS"] = numbers(r)
    if profiles.keys() != places.keys() | districts.keys() | {"XS"}:
        raise ValueError("Missing or stale sensitivity keys")
    notes = {r["event_id"]: r["note"] for r in read_csv(out / "events/conflicts.csv")}
    events = [
        {
            k: r[k]
            for k in (
                "event_id",
                "date",
                "story",
                "phase",
                "person",
                "site_id",
                "site_name",
                "site_place_id",
                "place_id",
                "event",
                "kind",
            )
        }
        | dict(note=notes.get(r["event_id"], ""))
        for r in read_csv(out / "events/timeline.csv")
    ]
    schedules = [numbers(r) for r in read_csv(out / "operations/totals.csv")]
    inventory = [
        numbers(r, ("site_ids",))
        for r in read_csv(out / "inventory/district_supply.csv")
    ]
    if len(events) != 48 or len(inventory) != 132 or len(schedules) != 128:
        raise ValueError("Expected 48 events, 132 service rows and 128 calendar tests")
    return dict(
        edition=VERSION,
        as_of=DATE.isoformat(),
        parent_sha256=G2,
        places=places,
        map=layer,
        districts=districts,
        people=profiles,
        cell_fields=CELL,
        schools=json.loads((out / "schools/summary.json").read_text()),
        inventory=inventory,
        inventory_summary=json.loads((out / "inventory/summary.json").read_text()),
        schedules=schedules,
        events=events,
        payments=list(map(numbers, read_csv(out / "operations/payments.csv"))),
    )


def build(reference, out):
    data = payload(reference, out)
    page = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    bundle = json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    with (out / "Population.html").open("x", encoding="utf-8") as stream:
        script = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
        stream.write(page.replace("@SCRIPT@", script).replace("@DATA@", bundle))
    return dict(places=len(data["places"]), events=len(data["events"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reference", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    print(build(args.reference, args.out))
