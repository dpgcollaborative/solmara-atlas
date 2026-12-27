"""Screen register symbols against the illustrated story map. Never reposition sites."""

from collections import Counter, defaultdict
import json
from pathlib import Path

from shapely import Point, STRtree

from population_households import read_csv, write_csv, write_json
from reconcile_civil import index
from reconcile_placements import geom, project

# Match the clearances used to draw the 19 revised health symbols.
LIMITS = {
    "park": 0,
    "garden": 0,
    "lake": 12,
    "river": 16,
    "road": 6,
    "street": 5,
    "nearby-point": 41,
}


def point(row, x="longitude", y="latitude"):
    return Point(*project(float(row[x]), float(row[y])))


def check_sites(data, sites):
    sources = data / "source/services"
    moves = index(read_csv(sources / "placements.csv"), "id")
    health = index(read_csv(sources / "facilities.csv"), "id")
    offices = index(
        (
            r
            for name in ("services", "registration-offices")
            for r in read_csv(data / f"country/{name}.csv")
            if r["kind"] in {"civil-registration-office", "cr-office"}
        ),
        "id",
    )
    if (len(health), len(offices), len(moves)) != (
        261,
        22,
        19,
    ) or not moves.keys() <= health.keys():
        raise ValueError("Unexpected register or adjustment count")
    if sites.keys() != (health.keys() | offices.keys()):
        raise ValueError("Missing or additional permanent points")
    for key, source in (health | offices).items():
        r = sites[key]
        p = point(r)
        if r["place_id"] != source["settlementId"] or p != point(
            moves.get(key, source)
        ):
            raise ValueError(f"Stale register location at {key}")
        if key in moves:
            change = moves[key]
            if (
                change["settlementId"] != r["place_id"]
                or point(change, "original_longitude", "original_latitude")
                != point(source)
                or round(p.distance(point(source)), 3) != float(change["offset_m"])
            ):
                raise ValueError(f"Stale adjustment at {key}")
        entrance = bool(r["door_id"])
        if (
            r["stop_id"] != (key if entrance else r["place_id"])
            or r["position"] != ("entrance" if entrance else "centre")
            or round(p.distance(point(r, "stop_lon", "stop_lat")), 3)
            != float(r["offset_m"])
            or bool(r["door_offset_m"]) != entrance
            or (
                entrance
                and round(p.distance(point(r, "door_lon", "door_lat")), 3)
                != float(r["door_offset_m"])
            )
        ):
            raise ValueError(f"Stale route offset at {key}")
    return moves


def artwork(data):
    script = (data.parent / "assets/atlas-data.js").read_text()
    atlas = json.loads(script.split("=", 1)[1].strip().removesuffix(";"))["atlas"]

    def local(name):
        return json.loads((data / f"country/{name}.geojson").read_text())["features"]

    built = defaultdict(list)
    for f in local("built-up"):
        built[f["properties"]["settlementId"]].append(geom(f))
    layers = defaultdict(list)
    for f in local("blocks"):
        kind = f["properties"]["kind"]
        if kind in ("park", "garden"):
            layers[kind].append(geom(f))
    for key in ("lake", "river", "road"):
        layers[key] = [geom(f) for f in atlas[key + "s"]["features"]]
    layers["street"] = [geom(f) for f in local("streets")]
    return built, {key: STRtree(items) for key, items in sorted(layers.items())}


def build(data: Path, folder: Path):
    directory = folder / "directory"
    csv = directory / "point_quality.csv"
    summary = directory / "point_quality.json"
    if csv.exists() or summary.exists():
        raise FileExistsError("Point audit already exists")
    sites = index(read_csv(directory / "sites.csv"), "site_id")
    moves = check_sites(data, sites)
    built, layers = artwork(data)
    # Screen the 70 original service symbols and nine household symbols too.
    # Keep each shared ID once, even when two layers show the same symbol.
    symbols = index(read_csv(data / "country/locations.csv"), "id") | sites
    keys = list(symbols)
    points = STRtree([point(r) for r in symbols.values()])
    rows = []
    counts = Counter()
    for key, site in sorted(sites.items()):
        p = point(site)
        issues = []
        if not any(g.covers(p) for g in built[site["place_id"]]):
            issues.append("outside-built-up")
        for name, tree in layers.items():
            if tree.query(p, predicate="dwithin", distance=LIMITS[name]).size:
                issues.append(name)
        close = points.query(p, predicate="dwithin", distance=LIMITS["nearby-point"])
        nearby = sorted(keys[i] for i in close if keys[i] != key)
        if nearby:
            issues.append("nearby-point")
        if issues and key in moves:
            raise ValueError(f"Adjusted point {key} overlaps {issues}")
        counts.update(issues)
        rows.append(
            dict(
                site_id=key,
                place_id=site["place_id"],
                service=site["service"],
                longitude=site["longitude"],
                latitude=site["latitude"],
                adjusted=int(key in moves),
                shift_m=moves[key]["offset_m"] if key in moves else 0,
                stop_id=site["stop_id"],
                position=site["position"],
                offset_m=site["offset_m"],
                door_offset_m=site["door_offset_m"],
                status="review" if issues else "clear",
                issues="|".join(issues),
                nearby_ids="|".join(nearby),
            )
        )
    result = dict(
        sites=len(rows),
        adjusted=len(moves),
        review=sum(r["status"] == "review" for r in rows),
        issues=dict(counts),
        thresholds_m=LIMITS,
        scope="Illustrative story map in UTM 44S. Flags concern symbol placement only. G2 route offsets are separate straight-line measurements.",
    )
    write_csv(csv, rows)
    write_json(summary, result)
    return result
