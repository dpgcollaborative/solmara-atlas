"""Place symbols outside a revised settlement back within it, in UTM 44S."""

import argparse
from pathlib import Path
from collections import defaultdict
import json
from shapely import make_valid, union_all, STRtree, transform
from shapely.geometry import shape, Point
from shapely.ops import nearest_points
from pyproj import Transformer
from build_health_facilities import DATA, point, read, write

project = Transformer.from_crs(4326, 32744, always_xy=True).transform
degrees = Transformer.from_crs(32744, 4326, always_xy=True).transform


def geom(f):
    return make_valid(transform(shape(f["geometry"]), project, interleaved=False))


def placements():
    public = read("source/services/facilities.csv")
    positions = {r["id"]: Point(*project(*point(r))) for r in public}
    known = {r["id"]: Point(*project(*point(r))) for r in read("country/locations.csv")}
    atlas = json.loads(
        (DATA.parent / "assets/atlas-data.js")
        .read_text()
        .split("=", 1)[1]
        .strip()
        .removesuffix(";")
    )["atlas"]
    communes = {f["properties"]["code"]: geom(f) for f in atlas["communes"]["features"]}
    homes = defaultdict(list)
    reserve = []
    for f in json.loads((DATA / "country/built-up.geojson").read_text())["features"]:
        homes[f["properties"]["settlementId"]].append(geom(f))
    for f in json.loads((DATA / "country/blocks.geojson").read_text())["features"]:
        if f["properties"]["kind"] in {"park", "garden"}:
            reserve.append(geom(f))
    for key, margin in [("lakes", 12), ("rivers", 16), ("roads", 6)]:
        for f in atlas[key]["features"]:
            reserve.append(geom(f).buffer(margin))
    for f in json.loads((DATA / "country/streets.geojson").read_text())["features"]:
        reserve.append(geom(f).buffer(5))
    tree = STRtree(reserve)
    land = union_all([geom(f) for f in atlas["land"]["features"]])
    changes = []
    for r in public:
        key = r["id"]
        here = positions[key]
        built = union_all(homes[r["settlementId"]])
        if key in known or built.covers(here):
            continue
        candidate = (
            built.intersection(communes[r["communeCode"]]).intersection(land).buffer(-8)
        )
        obstacles = [reserve[i] for i in tree.query(candidate)]
        obstacles.extend(
            p.buffer(41)
            for name, p in (positions | known).items()
            if name != key and candidate.distance(p) < 45
        )
        candidate = candidate.difference(union_all(obstacles)).buffer(-1)
        if candidate.is_empty:
            raise ValueError("No placement in " + key)
        _, target = nearest_points(here, candidate)
        lon, lat = (f"{v:.6f}" for v in degrees(target.x, target.y))
        moved = Point(*project(float(lon), float(lat)))
        if (
            not built.contains(moved)
            or not communes[r["communeCode"]].contains(moved)
            or any(g.covers(moved) for g in obstacles)
        ):
            raise ValueError("Placement validation failed for " + key)
        positions[key] = moved
        changes.append(
            dict(
                id=key,
                settlementId=r["settlementId"],
                original_longitude=r["longitude"],
                original_latitude=r["latitude"],
                longitude=lon,
                latitude=lat,
                offset_m=round(here.distance(moved), 3),
                reason="outside revised built-up outline",
            )
        )
    return changes


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    out = cli.parse_args().output
    result = placements()
    write(out, result)
    print(
        len(result),
        "illustrative health points aligned, max shift",
        max(row["offset_m"] for row in result),
        "m",
    )
