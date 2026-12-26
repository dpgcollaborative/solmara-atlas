"""With the national Atlas Python environment, run
python -B explorer/bake.py > explorer/district.js
python -B explorer/bake.py --addresses PATH/addresses.gpkg > explorer/district.js
"""

import argparse
from collections import defaultdict
from functools import partial
import hashlib
import json
import math
from pathlib import Path
import sys

from osgeo import gdal, ogr
from pyproj import Transformer
import shapely as geo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "data/current/solmara.gpkg"
sys.path.insert(0, str(ROOT / "scripts"))
from national_transport import Router, SCALE  # noqa: E402

gdal.UseExceptions()
LIMIT = 600
WINDOW = geo.box(-LIMIT, -LIMIT, LIMIT, LIMIT)
HOME = "HH-0000001"
MARKET = "MK-001"
# Drawn widths in metres. The Atlas supplies classes and centrelines only.
WIDTHS = {"main road": 9, "local road": 6, "trail": 2.4}


def local(center, lon, lat):
    """Same axes and scale as marindi/valley.js, rounded to centimetres."""
    return [
        round((lon - center[0]) * SCALE[0], 2),
        round((center[1] - lat) * SCALE[1], 2),
    ]


def crop(center, filename, limit, stride=1):
    """Keep the original cell centres, including one sample beyond each edge."""
    ds = gdal.Open(str(ROOT / "data/national" / filename))
    lon, dx, _, lat, _, dy = ds.GetGeoTransform()
    dx *= stride
    dy *= stride
    step = round(dx * SCALE[0])
    if not (math.isclose(dx * SCALE[0], step) and math.isclose(-dy * SCALE[1], step)):
        raise ValueError(f"Unexpected grid spacing in {filename}")
    x = (center[0] - lon) / dx - 0.5 / stride
    z = (center[1] - lat) / dy - 0.5 / stride
    radius = limit / step
    left, top = math.floor(x - radius), math.floor(z - radius)
    cols, rows = math.ceil(x + radius) - left + 1, math.ceil(z + radius) - top + 1
    samples = ds.ReadAsArray(
        left * stride, top * stride, (cols - 1) * stride + 1, (rows - 1) * stride + 1
    )
    grid = dict(
        x=round((left - x) * step, 4),
        z=round((top - z) * step, 4),
        step=step,
        cols=cols,
        rows=rows,
    )
    return grid, samples[::stride, ::stride]


def terrain(center):
    """Bilinear height at MK-001 is the shared vertical datum for both grids."""
    grid, samples = crop(center, "marindi_25m.tif", LIMIT)
    samples = samples.astype(float)
    u, v = -grid["x"] / grid["step"], -grid["z"] / grid["step"]
    i, j = int(u), int(v)
    a, b = u - i, v - j
    north, south = samples[j : j + 2, i : i + 2]
    base = (1 - b) * ((1 - a) * north[0] + a * north[1]) + b * (
        (1 - a) * south[0] + a * south[1]
    )
    return grid | dict(
        base=round(float(base), 4),
        heights=(samples - base).round(3).ravel().tolist(),
    )


def horizon(center, base):
    grid, samples = crop(center, "elevation_100m.tif", 10000, stride=2)
    # The national grid marks ocean with -9999. Render it at sea level.
    samples[samples == -9999] = 0
    return grid | dict(
        base=base,
        heights=(samples.astype(float) - base).round().astype(int).ravel().tolist(),
    )


def mobile(center):
    """Nearest cell of the authored 400 m coverage classes, without interpolation."""
    grid, samples = crop(center, "mobile_atlas.tif", LIMIT)
    return grid | dict(
        levels=samples.ravel().tolist(),
        labels=["Unknown", "No service", "Voice and SMS", "Patchy 4G", "Reliable 4G"],
    )


def utm_point(project):
    utm = Transformer.from_crs(32744, 4326, always_xy=True)

    def point(p):
        return project(*utm.transform(*p[:2]))

    return point


def buildings(layer, project, services):
    point = utm_point(project)
    doors = defaultdict(list)
    for r in layer("addresses"):
        site = r["site_id"]
        doors[r["building_id"]].append(
            dict(
                address=r["address"],
                addressId=r["id"],
                siteId=site,
                name=services[site]["name"] if site else None,
                entrance=point(r.geometry().GetPoint()),
                accessPoint=r["access_point"],
            )
        )
    result = []
    for r in layer("buildings"):
        geom = r.geometry()
        ring = [point(p) for p in geom.GetGeometryRef(0).GetPoints()[:-1]]
        if not WINDOW.intersects(geo.Polygon(ring)):
            continue
        if geom.GetGeometryCount() != 1:
            raise ValueError(f"Unrepresented courtyard at {r['id']}")
        addresses = sorted(
            doors[r["id"]], key=lambda a: (a["accessPoint"] != "main", a["addressId"])
        )
        result.append(
            dict(
                id=r["id"],
                kind=r["kind"],
                ring=ring,
                addresses=addresses,
                **addresses[0],
            )
        )
    return sorted(result, key=lambda b: b["id"])


def check_edition(edition, version):
    if (
        edition["parent"] != version
        or edition["sha256"] != hashlib.sha256(PACKAGE.read_bytes()).hexdigest()
    ):
        raise ValueError(
            f"Address parent must match Atlas {version} and its GeoPackage checksum"
        )


def check_access(door, entrance, source, gate, path):
    if source != entrance or (path and path[:2] != [entrance, gate]):
        raise ValueError(
            f"Door, gate or walk does not match the Atlas entrance for {door}"
        )


def address_lanes(rows, point):
    """Keep local walkable linework separate from the national road graph."""
    lanes = []
    for r in rows:
        line = geo.LineString([point(p) for p in r.geometry().GetPoints()])
        for i, part in enumerate(geo.get_parts(line.intersection(WINDOW))):
            if part.geom_type != "LineString":
                continue
            coords = [[round(x, 2), round(z, 2)] for x, z in part.coords]
            if len(set(map(tuple, coords))) < 2:
                continue
            lanes.append(
                {
                    "id": r["id"] if not i else f"{r['id']}/{i + 1}",
                    "name": r["name"],
                    "kind": r["kind"],
                    "class": "trail",
                    "width": 1.5 if r["kind"] == "link" else 2.4,
                    "points": coords,
                }
            )
    return sorted(lanes, key=lambda r: r["id"])


def enrich(data, package, place):
    """Retain historical addresses and join the separate door register by source ID."""
    db = ogr.Open(str(package), 0)
    (edition,) = db.GetLayerByName("edition")
    check_edition(edition, data["version"])
    data["addressVersion"] = edition["version"]
    point = utm_point(partial(local, data["center"]))

    def rows(name):
        source = db.GetLayerByName(name)
        if source.GetSpatialRef().GetAuthorityCode(None) != "32744":
            raise ValueError(f"Expected EPSG:32744 for {name}")
        source.SetAttributeFilter(f"place_id='{place}'")
        yield from source

    data["lanes"] = address_lanes(rows("lanes"), point)
    atlas = {b["id"]: b for b in data["buildings"]}
    structures = {}
    additional = []
    for r in rows("structures"):
        g = r.geometry()
        ring = [point(p) for p in g.GetGeometryRef(0).GetPoints()[:-1]]
        if r["source_id"]:
            if r["source_id"] not in atlas:
                continue
            b = atlas.pop(r["source_id"])
            if ring != b["ring"]:
                raise ValueError(f"Footprint mismatch for {b['id']}")
        else:
            if not WINDOW.intersects(geo.Polygon(ring)):
                continue
            b = dict(id=r["id"], kind=r["use"], ring=ring, generated=True, addresses=[])
            additional.append(b)
        b.update(floors=r["floors"], roof=r["roof"], year=r["built_year"])
        structures[r["id"]] = b
    if atlas:
        raise ValueError(f"Missing Atlas structure {next(iter(atlas))}")

    source_doors = {
        a["addressId"]: (b, a) for b in data["buildings"] for a in b["addresses"]
    }
    doors = {}
    for r in rows("doors"):
        if r["building_id"] not in structures:
            continue
        b = structures[r["building_id"]]
        door = r["id"]
        entrance = point(r.geometry().GetPoint())
        if r["source_id"]:
            owner, address = source_doors.pop(r["source_id"])
            if (
                owner is not b
                or r["site_id"] != address["siteId"]
                or r["access_point"] != address["accessPoint"]
            ):
                raise ValueError(f"Address join mismatch for {door}")
        else:
            if not b.get("generated"):
                raise ValueError(f"Unexpected new door on an Atlas building: {door}")
            address = dict(
                addressId=door,
                address=r["label"],
                siteId=r["site_id"],
                name=None,
                entrance=entrance,
                accessPoint=r["access_point"],
            )
            b["addresses"].append(address)
        address.update(doorId=door, label=r["label"], path=[])
        doors[door] = address, entrance
    if source_doors:
        raise ValueError(f"Missing Atlas address {next(iter(source_doors))}")
    for name in ("gates", "walks"):
        seen = set()
        for r in rows(name):
            door = r["door_id"]
            if door not in doors:
                continue
            if door in seen:
                raise ValueError(f"Duplicate {name} row for {door}")
            seen.add(door)
            a, _ = doors[door]
            if name == "gates":
                a["gate"] = point(r.geometry().GetPoint())
            else:
                a["path"] = [point(p) for p in r.geometry().GetPoints()]
    for door, (a, source) in doors.items():
        if "gate" not in a:
            raise ValueError(f"Missing gate for {door}")
        check_access(door, a["entrance"], source, a["gate"], a["path"])

    streets = geo.MultiLineString([r["points"] for r in data["roads"] + data["lanes"]])
    for b in structures.values():
        if b["addresses"]:
            b.update(b["addresses"][0])
        else:
            # Unaddressed stores need a facade direction, never a searchable door.
            ring = b["ring"]
            sides = zip(ring, ring[1:] + ring[:1])
            front = min(sides, key=lambda side: streets.distance(geo.LineString(side)))
            b.update(
                address=None,
                addressId=None,
                siteId=None,
                name=None,
                entrance=front[0],
                entranceGenerated=True,
            )
    data["additionalBuildings"] = sorted(additional, key=lambda b: b["id"])


def clipped(points):
    cut = geo.LineString(points).intersection(WINDOW)
    return (
        [[round(x, 2), round(z, 2)] for x, z in cut.coords] if not cut.is_empty else []
    )


def network(layer, project, router):
    roads = []
    by_node = defaultdict(list)
    for key, edge in sorted(router.edges.items()):
        points = clipped([project(*p) for p in edge["coordinates"]])
        if not points:
            continue
        road = {k: edge[k] for k in ("name", "class", "kind")}
        road.update(id=key, width=WIDTHS[edge["class"]], points=points)
        roads.append(road)
        by_node[edge["from_node"]].append((road, points[1]))
        by_node[edge["to_node"]].append((road, points[-2]))
    bridges = []
    for r in layer("net_crossings"):
        x, z = project(*r.geometry().GetPoint()[:2])
        if r["kind"] != "bridge" or not WINDOW.covers(geo.Point(x, z)):
            continue
        road, (u, v) = max(by_node[r["node_id"]], key=lambda p: p[1][1])
        bridges.append(
            dict(
                id=r["id"],
                name=road["name"],
                kind=r["kind"],
                x=x,
                z=z,
                width=road["width"],
                yaw=round(math.atan2(u - x, v - z), 6),
            )
        )
    river = []
    for r in sorted(
        (r for r in layer("water_reaches") if r["river_id"] == 278),
        key=lambda r: r["river_seq"],
    ):
        points = clipped([project(*p[:2]) for p in r.geometry().GetPoints()])
        if points:
            if river and river[-1] != points[0]:
                raise ValueError("Disconnected river in Marindi window")
            river.extend(points[1:] if river else points)
            river_name = r["river_name"]
    return dict(
        roads=roads,
        bridges=sorted(bridges, key=lambda b: b["name"]),
        river=river,
        riverName=river_name,
    )


def district(addresses=None):
    db = ogr.Open(str(PACKAGE), 0)
    layer = db.GetLayerByName
    version = max(
        (r["id"] for r in layer("model_releases")),
        key=lambda s: tuple(map(int, s.split("."))),
    )
    services = {r["id"]: r.items() for r in layer("services")}
    center = [services[MARKET][k] for k in ("longitude", "latitude")]
    project = partial(local, center)
    blocks = buildings(layer, project, services)
    router = Router(PACKAGE)
    streets = network(layer, project, router)
    island = next(b["id"] for b in streets["bridges"] if b["name"] == "Island Road")

    def journey(origin, mode, season, closed=()):
        trip = router.route(origin, MARKET, mode, season=season, closed=closed)
        if trip["status"] != "reachable":
            raise ValueError(f"No {mode} route from {origin} to {MARKET}")
        points = []
        for step in trip["steps"]:
            for p in step["coordinates"]:
                q = project(*p)
                if not points or points[-1] != q:
                    points.append(q)
        return dict(
            points=points,
            **{
                k: trip[k]
                for k in (
                    "origin",
                    "destination",
                    "mode",
                    "season",
                    "closed",
                    "minutes",
                    "metres",
                )
            },
        )

    journeys = dict(
        walk=journey(HOME, "walk", "dry"),
        open=journey("ST-0014", "drive", "dry"),
        closed=journey("ST-0014", "drive", "dry", [island]),
        wetWalk=journey(HOME, "walk", "rainy"),
        wetOpen=journey("ST-0014", "drive", "rainy"),
        wetClosed=journey("ST-0014", "drive", "rainy", [island]),
    )
    address_id = next(
        r["address_id"] for r in layer("household_links") if r["id"] == HOME
    )
    building = next(b for b in blocks if b["addressId"] == address_id)
    x, z = building["entrance"]
    home = dict(
        id=HOME,
        x=x,
        z=z,
        address=building["address"],
        addressId=address_id,
        buildingId=building["id"],
        stop=journeys["walk"]["points"][0],
    )
    ground = terrain(center)
    result = dict(
        version=version,
        center=center,
        buildings=blocks,
        home=home,
        terrain=ground,
        horizon=horizon(center, ground["base"]),
        mobile=mobile(center),
        journeys=journeys,
        **streets,
    )
    if addresses:
        enrich(result, addresses, services[MARKET]["settlementId"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export Marindi's offline district")
    parser.add_argument(
        "--addresses", type=Path, help="Matching address edition GeoPackage"
    )
    args = parser.parse_args()
    print(
        "globalThis.marindiDistrict = "
        + json.dumps(district(args.addresses), separators=(",", ":"), allow_nan=False)
        + ";"
    )
