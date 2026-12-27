"""Build the offline country overview from a staged copy of the field atlas."""

from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3

import shapely as sh

from hillside import VERSION
from map_districts import shapes
import national_catalog as nc
from place_setting import UTM


def by_place(path):
    rows = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["place_id"]
            if key in rows:
                raise ValueError(f"{path.name} duplicate place {key}")
            rows[key] = row
    return rows


def project(rows):
    # The national layers are longitude/latitude. Draw north up in UTM 44S,
    # 200 metres per SVG unit, using the same frame as the scale and labels.
    geo = shapes(row["geom"] for row in rows)
    return sh.transform(geo, UTM, interleaved=False)


def xy(point):
    x, y = point
    return round((x - 272000) / 200, 2), round((8917000 - y) / 200, 2)


def path(geometry):
    if geometry.geom_type == "Polygon":
        return "".join(path(ring) for ring in sh.get_rings(geometry))
    if hasattr(geometry, "geoms"):
        return "".join(path(part) for part in geometry.geoms)
    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in map(xy, geometry.coords))
    return "M" + points + ("Z" if geometry.is_closed else "")


def chart(db):
    def layer(table, condition=""):
        rows = db.execute(f"SELECT geom FROM {table} {condition} ORDER BY ogc_fid")
        return "".join(path(g) for g in project(rows))

    return {
        "coast": layer("islands"),
        "provinces": layer("adm1"),
        "districts": layer("adm2"),
        "water": layer("lakes"),
        "rivers": layer("rivers"),
        # Even-odd fill retains depressions within the closed contours.
        "bands": [
            layer("contours", f"WHERE height_m={z}") for z in range(400, 3000, 600)
        ],
    }


def settlements(db, folder):
    places = db.execute("SELECT * FROM places ORDER BY name, place_id").fetchall()
    ids = {row["place_id"] for row in places}
    walks, climate, addresses = (
        by_place(folder / file)
        for file in (
            "walks/places.csv",
            "climate/places.csv",
            "addresses/settlements.csv",
        )
    )
    for source in (walks, climate, addresses):
        if ids != source.keys():
            raise ValueError(f"Unmatched places {sorted(ids ^ source.keys())}")
    result = []
    for row, point in zip(places, project(places), strict=True):
        key = row["place_id"]
        residents = row["residents"]
        for source in (walks, climate, addresses):
            item = source[key]
            if (int(item["residents"]), int(item["households"])) != (
                residents,
                row["households"],
            ):
                raise ValueError(f"Population mismatch for {key}")
        dry, rainy = (int(walks[key][s + "_within_hour"]) for s in ("dry", "rainy"))
        if not (0 <= dry <= residents and 0 <= rainy <= residents):
            raise ValueError(f"Invalid hospital counts for {key}")
        x, y = xy(point.coords[0])
        result.append(
            dict(
                id=key,
                name=row["name"],
                x=x,
                y=y,
                province=row["province_name"],
                district=row["district_name"],
                commune=row["commune_name"],
                residents=residents,
                households=row["households"],
                dry=dry,
                rainy=rainy,
                elevation=row["elevation_m"],
                rain=round(float(climate[key]["rain_mm"])),
                doors=int(addresses[key]["doors"]),
            )
        )
    return result


def build(folder: Path):
    output = folder / "Country.html"
    if output.exists():
        raise FileExistsError(output)
    with closing(nc.read(folder / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        data = {"places": settlements(db, folder), "chart": chart(db)}
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    page = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    with output.open("x", encoding="utf-8") as stream:
        stream.write(page.replace("@VERSION@", VERSION).replace("@DATA@", payload))
