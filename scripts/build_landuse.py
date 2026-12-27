"""Draw illustrative neighbourhoods and cut them out of the valley cropland.

Run after build_country.py and the geography export with the Python bundled
with QGIS. Distances are metres in the base map's UTM zone. The outlines
describe groups of blocks, not surveyed buildings, ownership or boundaries.
"""

import argparse
import csv
import shutil
import json
import math
from collections import defaultdict
from itertools import pairwise
from pathlib import Path
from random import Random

import numpy as np
import shapely as geo
from osgeo import gdal, ogr
from pyproj import Transformer
from shapely.affinity import rotate, translate
from shapely.geometry import mapping, shape

from valley_fields import valley_fields

DATA = Path(__file__).resolve().parents[1] / "data"
COUNTRY = DATA / "country"
PROJECT = Transformer.from_crs(4326, 32744, always_xy=True)
GEOGRAPHIC = Transformer.from_crs(32744, 4326, always_xy=True)


def layer(atlas, name):
    return [
        (f.items(), geo.from_wkb(bytes(f.geometry().ExportToWkb())))
        for f in atlas.GetLayerByName(name)
    ]


def projected(g):
    return geo.transform(g, PROJECT.transform, interleaved=False)


def terrain_exclusions(path):
    """Illustrative grade limits for districts and irrigated field strips."""
    dem = gdal.Open(str(path))
    west, dx, rx, north, ry, dy = dem.GetGeoTransform()
    if (
        rx
        or ry
        or dx <= 0
        or dy >= 0
        or dem.GetSpatialRef().GetAuthorityCode(None) != "4326"
    ):
        raise ValueError("Expected the north-up Solmara elevation grid")
    height = dem.ReadAsArray().astype(float)
    height[height == dem.GetRasterBand(1).GetNoDataValue()] = np.nan
    slope = np.hypot(*np.gradient(height, -dy * 110610, dx * 109450))

    def cells(mask):
        j, i = np.nonzero(mask)
        shapes = geo.box(i, j, i + 1, j + 1)
        # Dissolve in pixel space for exact shared edges. A narrow margin
        # absorbs coordinate rounding in the subsequent WGS 84 export.
        region = geo.coverage_union_all(shapes)
        return geo.transform(
            region,
            lambda x, y: PROJECT.transform(west + x * dx, north + y * dy),
            interleaved=False,
        ).buffer(1, quad_segs=1)

    # Keep inhabited headlands defined by the more precise vector shore
    # where the DEM has no gradient. Farms require a sampled valley floor.
    return cells(slope > 0.25), cells((slope > 0.12) | ~(height < 300))


def point(row):
    return geo.Point(
        *PROJECT.transform(float(row["longitude"]), float(row["latitude"]))
    )


def block(origin, width, height, bearing):
    shape = geo.box(-width / 2, -height / 2, width / 2, height / 2)
    return translate(rotate(shape, bearing), origin.x, origin.y)


def riverside_field():
    """Illustrate the registered centre and area, without inferring title boundaries."""
    origin = projected(geo.Point(79.19856889, -10.33577162))
    # Follow the bend on the north bank. The two 250 m trapezoids each
    # average 80 m across and keep the centroid on the published point.
    strip = geo.Polygon(
        [(-250, -16), (0, -64), (250, -16), (250, 16), (0, 64), (-250, 16)]
    )
    return translate(rotate(strip, -19.25), origin.x, origin.y)


def marindi(market):
    # The market stands on the north bank. Blocks extend up Island Road
    # past the hospital and along the two roads across the river. Leave
    # irrigated fields on the south bank and east of the road bend.
    outline = geo.Polygon(
        [
            (-1090, -340),
            (-1210, -205),
            (-1190, 230),
            (-1030, 420),
            (-1340, 720),
            (-1430, 1050),
            (-1130, 1130),
            (-930, 1010),
            (-780, 1220),
            (-1010, 1440),
            (-810, 1600),
            (-490, 1540),
            (-315, 1820),
            (-170, 1850),
            (-60, 2030),
            (320, 1940),
            (410, 1650),
            (715, 1580),
            (930, 1810),
            (1200, 1650),
            (1330, 1510),
            (1640, 1320),
            (1470, 1070),
            (1550, 860),
            (1830, 750),
            (1900, 550),
            (1660, 450),
            (1800, 130),
            (1370, -80),
            (1320, -390),
            (1050, -500),
            (1220, -710),
            (1520, -980),
            (1410, -1130),
            (1080, -1020),
            (720, -670),
            (510, -630),
            (160, -390),
            (-230, -485),
            (-400, -880),
            (-640, -1120),
            (-910, -920),
            (-790, -680),
            (-840, -420),
        ]
    )
    fringe = outline.buffer(-45).buffer(103).simplify(9)
    return translate(fringe, market.x, market.y)


def neighbourhood(place, origin, roads, shore):
    """Grow adjoining rows of blocks along the local road axis."""
    if place["place_id"] == "ST-0516":
        return marindi(origin), 3

    rng = Random(place["place_id"])
    road = roads.geometries[roads.nearest(origin)]
    if road.distance(origin) < 500:
        a, b = road.coords
        bearing = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    else:
        bearing = rng.uniform(-75, 75)

    # Nominal residents per square kilometre before clipping. Give port
    # towns space to grow inland when the gazetteer point is at the quay.
    population = int(place["residents"])
    density = {"port-city": 10500, "town": 7000}.get(place["place_type"], 4500)
    width = math.sqrt(population / density) * 1000
    if shore.distance(origin) < width / 4:
        width *= 1.3
    count = 8 if density > 4500 else 4
    strips = []
    for i in range(count):
        y = i / count - 0.5
        reach = 0.75 - 0.65 * abs(y + 0.5 / count)
        strips.append(
            geo.box(
                -width * reach * rng.uniform(0.72, 1.15),
                width * y,
                width * reach * rng.uniform(0.72, 1.15),
                width * ((i + 1) / count - 0.5),
            )
        )
    shape = rotate(geo.union_all(strips), bearing, origin=(0, 0))
    corner = min(65, width * 0.065)
    fringe = shape.buffer(-corner).buffer(corner, quad_segs=2)
    return translate(fringe, origin.x, origin.y), bearing


def site_block(site, bearing):
    if site["kind"].endswith("hospital") or site["kind"] == "university":
        size = 230, 165
    elif site["category"] == "education":
        size = 142, 105
    elif site["category"] in ("health", "economy", "emergency"):
        size = 105, 76
    else:
        size = 64, 48
    return block(point(site), *size, bearing)


def civic_blocks(place, origin, bearing, sites):
    shops, services = [], []
    if place["place_id"].startswith("ST-"):
        size = min(360, max(75, math.sqrt(int(place["residents"]))))
        shops.append(block(origin, size, 0.7 * size, bearing))
    for site in sites:
        if site["category"] == "finance" or site["kind"] == "market":
            shops.append(site_block(site, bearing))
        else:
            services.append((site["name"], site_block(site, bearing)))
    uses = [("service", name, g) for name, g in services]
    if shops:
        civic = geo.union_all([shape for _, shape in services])
        centre = geo.union_all(shops).difference(civic.buffer(0.5, join_style="mitre"))
        uses.append(("centre", place["name"], centre))
    return uses


def feature(properties, geometry):
    lonlat = geo.transform(geometry, GEOGRAPHIC.transform, interleaved=False)
    rounded = geo.orient_polygons(geo.set_precision(lonlat, 1e-7))
    if rounded.geom_type not in ("Polygon", "MultiPolygon") or rounded.is_empty:
        raise ValueError(f"Missing polygon for {properties}")
    return dict(type="Feature", properties=properties, geometry=mapping(rounded))


def validate(features, dry, rivers, routes=None):
    """Check the exported coordinates, including any holes and shoreline cuts."""
    polygons = [
        geo.transform(shape(f["geometry"]), PROJECT.transform, interleaved=False)
        for f in features
    ]
    if not all(p.is_valid for p in polygons):
        raise ValueError("Invalid land-use polygon")
    combined = geo.union_all(polygons)
    if sum(p.area for p in polygons) - combined.area > 0.01:
        raise ValueError("Overlapping land-use polygons")
    if not dry.covers(combined) or rivers.intersects(combined):
        raise ValueError("Land use extends into water")
    if routes is not None and routes.intersects(combined):
        raise ValueError("A travel route crosses a block or roof")


def write(name, features):
    collection = dict(type="FeatureCollection", features=features)
    (COUNTRY / name).write_text(
        json.dumps(collection, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def subdivision(region, angle, rng, width, height, gap):
    """Lay out offset rows parallel to the long axis of a neighbourhood."""
    centre = region.centroid
    aligned = rotate(region, -angle, origin=centre)
    left, bottom, right, top = aligned.bounds
    y = bottom
    while y < top:
        north = y + height * rng.uniform(0.72, 1.25)
        if top - north < height / 2:
            north = top
        x = left - rng.uniform(0, width * 0.55)
        while x < right:
            east = x + width * rng.uniform(0.68, 1.32)
            if right - east < width / 2:
                east = right
            lot = geo.box(x, y, east, north).intersection(aligned)
            if lot.area > gap**2:
                inner = lot.buffer(-gap / 2, join_style="mitre")
                for part in geo.get_parts(inner):
                    if part.area > width * height * 0.12:
                        yield rotate(part, angle, origin=centre)
            x = east
        y = north


def axis(polygon):
    edges = pairwise(polygon.minimum_rotated_rectangle.exterior.coords)
    start, end = max(edges, key=lambda edge: math.dist(*edge))
    return math.degrees(math.atan2(end[1] - start[1], end[0] - start[0]))


def clear_roofs(shapes, access):
    """Keep walks to doors clear in both the map and the 3D box model."""
    for roof in shapes:
        if access.intersects(roof):
            continue
        if access.intersects(roof.minimum_rotated_rectangle):
            # A clipped corner lot can wrap around the end of a street.
            # Fit one smaller rectangular building inside the remaining lot.
            radius = geo.maximum_inscribed_circle(roof, tolerance=0.1)
            centre = geo.Point(radius.coords[0])
            roof = block(centre, 1.6 * radius.length, 1.1 * radius.length, axis(roof))
        yield roof


def town_detail(
    key, origin, angle, uses, roads, homes, blocks, roofs, *, valley, access
):
    """Draw urban texture within the land-use polygons. Gaps are schematic lanes."""
    rng = Random(key)
    neighbourhoods, buildings = defaultdict(list), defaultdict(list)
    housing = uses[-1][2]
    streets = geo.union_all(roads.geometries.take(roads.query(housing)))
    clear = housing.difference(streets.buffer(5, quad_segs=2))
    if key == "ST-0516":
        # Continue the riverfront grid to the west. Farther out, the wards
        # follow the lakeshore and the two bends of the northbound road.
        axes = [
            [(-1500, 15), (-820, 88), (0, 157), (658, 237), (1340, 120), (2100, 140)],
            [
                (-1640, 860),
                (-950, 700),
                (-449, 729),
                (70, 961),
                (639, 1067),
                (930, 1300),
                (1330, 2160),
            ],
            [(-1220, 2050), (-740, 1170), (-581, 579), (-657, -62)],
            [(610, 844), (670, 471), (740, 208), (1030, -510), (1610, -1180)],
            [(-180, 2170), (-270, 1210), (-167, 821)],
            [(-680, 1700), (230, 1460), (668, 1410), (1270, 980), (2070, 790)],
        ]
        divisions = translate(geo.MultiLineString(axes), origin.x, origin.y)
        clear = clear.difference(divisions.buffer(6, quad_segs=2))

    for region in geo.get_parts(clear):
        if region.area < 1100:
            continue
        # Change orientation between neighbourhoods, keeping adjacent blocks
        # within a neighbourhood aligned. Smaller villages follow their road.
        bearing = axis(region) if key == "ST-0516" else angle
        inner = origin.distance(region.centroid) < 940
        size = (136, 92) if inner else (188, 126)
        for cell in subdivision(region, bearing, rng, *size, 11):
            if cell.area < 1050 or cell.buffer(-9).is_empty:
                continue
            kind = "inner" if inner else "outer"
            choice = rng.random()
            if choice < 0.09 and all(cell.distance(p) > 30 for p in homes):
                kind = "park"
            elif choice < (0.15 if inner else 0.33):
                kind = "garden"
            neighbourhoods[kind].append(cell)
            # Rows represent groups of buildings. Concentrate detail in
            # the valley and around the sites used by the families.
            if kind == "park" or not (valley or homes and cell.distance(origin) < 700):
                continue
            for roof in subdivision(cell, bearing, rng, 38, 25, 11):
                if (
                    roof.area >= 115
                    and rng.random()
                    < {"inner": 0.76, "outer": 0.52, "garden": 0.2}[kind]
                ):
                    buildings["housing"].append(roof)

    for kind, _, polygon in uses[:-1]:
        pad = polygon.difference(streets.buffer(5, quad_segs=2))
        for roof in subdivision(pad, angle, rng, 56, 38, 14):
            if roof.area > 150:
                buildings[kind].append(roof)

    for grouped, target in ((neighbourhoods, blocks), (buildings, roofs)):
        for kind, shapes in grouped.items():
            if target is roofs:
                shapes = list(clear_roofs(shapes, access))
                if not shapes:
                    continue
            target.append(
                feature(dict(settlementId=key, kind=kind), geo.MultiPolygon(shapes))
            )


def build(geography):
    ogr.UseExceptions()
    gdal.UseExceptions()
    atlas = ogr.Open(str(DATA / "source/solmara-2026.4.gpkg"))
    physical = ogr.Open(str(geography / "solmara.gpkg"))
    with (DATA / "administrative/solmara-gazetteer.csv").open(encoding="utf-8") as f:
        places = list(csv.DictReader(f))
    country = json.loads((COUNTRY / "map.json").read_text())
    sites, homes = defaultdict(list), defaultdict(list)
    for site in country["sites"]:
        sites[site["settlementId"]].append(site)
    for home in country["homes"]:
        homes[home["settlementId"]].append(home)

    lakes = geo.union_all([projected(g) for _, g in layer(physical, "lakes")])
    dry = geo.union_all([g for _, g in layer(atlas, "land")]).difference(lakes)
    reaches = [
        (projected(g), r["area_km2"]) for r, g in layer(physical, "water_reaches")
    ]
    rivers = geo.union_all([line for line, _ in reaches])
    # The miniature uses a channel symbol scaled by upstream area. Leave
    # its full width clear of field strips and buildings. At neighbourhood
    # scale the envelope includes quays and existing occupied riverbanks.
    banks = geo.union_all(
        [
            line.buffer(min(135, 31 + 8 * math.sqrt(area)), quad_segs=4)
            for line, area in reaches
        ]
    )
    steep, upland = terrain_exclusions(geography / "elevation.tif")
    waterfront = rivers.buffer(60, quad_segs=4).union(lakes.buffer(30))
    available = dry.buffer(-0.5).difference(waterfront).difference(steep)
    communes = {
        r["admin_code"]: g.buffer(-0.5, join_style="mitre").intersection(available)
        for r, g in layer(atlas, "admin_communes")
    }
    roads = geo.STRtree(
        [
            geo.LineString([a, b])
            for r, g in layer(physical, "transport_edges")
            if r["kind"] != "ferry"
            for line in geo.get_parts(projected(g))
            for a, b in pairwise(line.coords)
        ]
    )
    local = json.loads((COUNTRY / "streets.geojson").read_text())["features"]
    network = json.loads((COUNTRY / "network.json").read_text())
    routes = projected(
        geo.MultiLineString([edge["points"] for edge in network["edges"]])
    )
    market = point(next(s for s in country["sites"] if s["id"] == "MK-001"))
    # Leave the market hall, square and south entrance clear of generic
    # roof groups, including the boxes used in the close-up scene.
    square = translate(geo.box(-45, -71, 45, 47), market.x, market.y)
    streets = geo.STRtree(
        [
            *roads.geometries,
            *(projected(shape(f["geometry"])) for f in local),
        ]
    )
    network_lines = geo.union_all(streets.geometries)
    parcel = riverside_field()
    if (
        not dry.covers(parcel)
        or parcel.distance(banks) < 25
        or any(parcel.intersects(g) for g in (network_lines, routes, upland))
    ):
        raise ValueError("Marindi agricultural parcel conflicts with the physical map")
    access = geo.union_all(
        [routes.buffer(3, quad_segs=2), network_lines, square, banks]
    )
    geo.prepare(access)
    built, outlines, blocks, roofs = [], [], [], []
    # Reserve smaller localities before expanding adjacent towns.
    for place in sorted(places, key=lambda p: int(p["residents"])):
        key, commune = place["place_id"], place["commune_code"]
        origin = point(place)
        housing, angle = neighbourhood(place, origin, roads, dry.boundary)
        uses = civic_blocks(place, origin, angle, sites[key])
        civic = [g for _, _, g in uses]
        houses = [housing] + [block(point(h), 150, 110, angle) for h in homes[key]]
        footprint = geo.union_all(houses + civic).intersection(communes[commune])
        # Drop isolated scraps smaller than a house left by clipping.
        footprint = geo.union_all(
            [g for g in geo.get_parts(footprint) if g.area >= 100]
        )
        # Half a metre between zones absorbs reprojection and rounding.
        communes[commune] = communes[commune].difference(
            footprint.buffer(0.5, join_style="mitre")
        )
        outlines.append(footprint)
        if key == "ST-0516":
            # Keep the entire fringe reserved from generated valley strips,
            # then leave the existing field and its verge out of the town.
            footprint = footprint.difference(parcel.buffer(25))
        residential = footprint.difference(
            geo.union_all(civic).buffer(0.5, join_style="mitre")
        )
        uses.append(("residential", place["name"], residential))
        uses = [(k, n, g.intersection(footprint)) for k, n, g in uses]
        for kind, name, geometry in uses:
            props = dict(settlementId=key, name=name, kind=kind)
            built.append(feature(props, geometry))
        valley = origin.distance(market) < 5000
        if key.startswith("ST-") or valley:
            detail = [(k, n, g.difference(banks)) for k, n, g in uses]
            town_detail(
                key,
                origin,
                angle,
                detail,
                streets,
                [point(h) for h in homes[key]],
                blocks,
                roofs,
                valley=valley,
                access=access,
            )

    # A metre of verge keeps field edges clear after coordinate rounding.
    developed = geo.union_all(outlines).buffer(1, join_style="mitre")
    fields = [
        feature(p, g)
        for p, g in valley_fields(atlas, dry, banks, developed, network_lines, upland)
    ]
    fields.append(
        feature(
            dict(
                area_id="NAGDI-PARCEL-000006",
                name="Marindi riverside field",
                district_code="XS-0202",
                land_use="cropland",
                tone=2,
            ),
            parcel,
        )
    )
    validate(built + fields, dry, rivers)
    validate(blocks, dry, rivers, network_lines)
    validate(roofs, dry, rivers, network_lines.union(routes))
    write("built-up.geojson", built)
    write("farmland.geojson", fields)
    write("blocks.geojson", blocks)
    write("roofs.geojson", roofs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--geography",
        type=Path,
        default=DATA / "geography",
        help="Directory containing the physical solmara.gpkg and elevation.tif",
    )
    parser.add_argument(
        "--app-map", type=Path, help="Also copy the land data to the premises map"
    )
    args = parser.parse_args()
    # Keep GDAL from writing a metadata sidecar beside the source GeoPackage.
    with gdal.config_option("GDAL_PAM_ENABLED", "NO"):
        build(args.geography)

    layers = {
        key: json.loads((COUNTRY / f"{name}.geojson").read_text())
        for key, name in (
            ("builtUp", "built-up"),
            ("blocks", "blocks"),
            ("roofs", "roofs"),
            ("farmland", "farmland"),
            ("streets", "streets"),
        )
    }
    layers["palette"] = json.loads((COUNTRY / "land-palette.json").read_text())
    asset = DATA.parent / "assets/land-data.js"
    asset.write_text(
        "globalThis.solmaraLand = "
        + json.dumps(layers, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )
    if args.app_map:
        shutil.copyfile(asset, args.app_map / asset.name)
        shutil.copyfile(asset.with_name("land.js"), args.app_map / "land.js")
