"""Build representative lots, entrances and a weighted residential sample.

    python -B scripts/national_homes.py OUTPUT_DIRECTORY [--transport transport.gpkg] [--terrain DIRECTORY]

Coordinates are in metres (EPSG:32744). See HOMES.md for sampling limits.
"""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapely as geo
from osgeo import gdal, ogr, osr
from pyproj import Transformer
from shapely.affinity import rotate

DATA = Path(__file__).resolve().parents[1] / "data"
PROJECT = Transformer.from_crs(4326, 32744, always_xy=True)
INVERSE = Transformer.from_crs(32744, 4326, always_xy=True)
LAYERS = {
    "parcels": "Illustrative lots and valley fields. Field IDs repeat farm_plots.area_id.",
    "buildings": "Footprints from roof polygons, the market model and sample infill.",
    "addresses": "Building access points. The market ATM and school shelter have separate entrances.",
    "household_links": "Nine story households joined to entrances and weighted origins.",
    "premises_links": "Authored premises and units sharing or occupying an entrance.",
    "residential_points": "Representative origins. Sum households and residents, never count buildings.",
    "market_perimeter": "Illustrated perimeter street around Marindi market. Excluded from routing.",
}


def rows(name):
    with (DATA / "country" / f"{name}.csv").open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def project(g):
    return geo.transform(g, PROJECT.transform, interleaved=False)


def features(name):
    for f in json.loads((DATA / "country" / f"{name}.geojson").read_text())["features"]:
        yield f["properties"], project(geo.geometry.shape(f["geometry"]))


def layer(db, name):
    for f in db.GetLayerByName(name):
        yield f.items(), project(geo.from_wkb(bytes(f.geometry().ExportToWkb())))


def apportion(total, weights):
    """Largest remainders with a floor of one for each representative."""
    weights = np.asarray(weights, dtype=float)
    if total < len(weights) or not np.all(weights > 0):
        raise ValueError("Need a positive weight and at least one unit per origin")
    units = np.ones(len(weights), dtype=int)
    indices = np.arange(len(weights))
    while len(indices):
        quota = total * weights[indices] / weights[indices].sum()
        small = quota < 1
        if not small.any():
            units[indices] = base = np.floor(quota).astype(int)
            order = np.argsort(base - quota, kind="stable")
            units[indices[order[: total - base.sum()]]] += 1
            break
        total -= small.sum()
        indices = indices[~small]
    return units


def distribute(area, points, households, residents):
    """Use nearest-origin areas so detailed roof drawing cannot inflate a town."""
    if len(points) == 1:
        weights = [area.area]
    else:
        # Equidistant origins can produce self-crossing Voronoi rings at
        # full UTM precision. Round only the allocation sites, before tessellation.
        sites = geo.set_precision(geo.MultiPoint(points), 0.001)
        cells = geo.voronoi_polygons(sites, extend_to=area, ordered=True)
        weights = geo.area(geo.intersection(geo.get_parts(cells), area))
        if not math.isclose(sum(weights), area.area, rel_tol=1e-4):
            raise ValueError("Nearest-origin cells do not cover the residential area")
    counts = apportion(households, weights)
    # Split people by household weights, without rounding across place boundaries.
    people = apportion(residents, counts)
    return zip(counts, people, weights, strict=True)


def bearing(shape):
    a, b = shape.minimum_rotated_rectangle.exterior.coords[:2]
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90


def boxes(x, y, w, h, angle):
    """Vectorised rectangular pads following the local block orientation."""
    a = math.radians(angle)
    dx = w * np.array([-0.5, 0.5, 0.5, -0.5])
    dy = h * np.array([-0.5, -0.5, 0.5, 0.5])
    return geo.polygons(
        np.stack(
            [
                np.asarray(x)[..., None] + dx * math.cos(a) - dy * math.sin(a),
                np.asarray(y)[..., None] + dx * math.sin(a) + dy * math.cos(a),
            ],
            axis=-1,
        )
    )


def infill(area, available, angle, urban, households, lots):
    """One staggered sample per grid cell where the roof layer is sparse."""
    spacing = math.sqrt(area.area * min(25 / households, 1 / 4))
    spacing = max(45, spacing)
    origin = area.centroid
    x0, y0, x1, y1 = rotate(area, -angle, origin=origin).bounds
    j, i = np.mgrid[
        0 : math.ceil((y1 - y0) / spacing), 0 : math.ceil((x1 - x0) / spacing)
    ]
    x = x0 + (i.ravel() + 0.25 + 0.5 * (j.ravel() % 2)) * spacing - origin.x
    y = y0 + (j.ravel() + 0.5) * spacing - origin.y
    a = math.radians(angle)
    x, y = (
        origin.x + x * math.cos(a) - y * math.sin(a),
        origin.y + x * math.sin(a) + y * math.cos(a),
    )
    width, depth = (17, 21) if urban else (26, 30)
    pads = boxes(x, y, width, depth, angle)
    geo.prepare(available)
    keep = geo.contains_properly(available, pads)
    # A nearby drawn roof already supplies an origin in this neighbourhood.
    if lots:
        occupied = geo.STRtree(lots)
        indices, _ = occupied.query(pads, predicate="dwithin", distance=spacing * 0.35)
        keep[indices] = False
    for i in np.flatnonzero(keep):
        w = (10 if urban else 8) + (i % 4)
        h = (13 if urban else 9) + (i % 3)
        yield boxes(x[i], y[i], w, h, angle), pads[i]


def fit(area, lots, anchor, angle):
    """Fit a small building near an address missing from the drawn roofs."""
    occupied = geo.STRtree(lots)
    geo.prepare(area)
    for w, h in ((14, 11), (10, 8), (7, 6)):
        steps = np.arange(16) * math.pi / 8
        radius = np.arange(0, 76, 4)[:, None]
        x = (anchor.x + np.cos(steps) * radius).ravel()
        y = (anchor.y + np.sin(steps) * radius).ravel()
        pads = boxes(x, y, w + 4, h + 4, angle)
        keep = geo.contains_properly(area, pads)
        keep[occupied.query(pads, predicate="intersects")[0]] = False
        if keep.any():
            i = np.flatnonzero(keep)[0]
            return boxes(x[i], y[i], w, h, angle), pads[i]
    raise ValueError(f"No suitable building pad near {anchor}")


def exclusions(db, tracks):
    network = json.loads((DATA / "country/network.json").read_text())
    lines = [g for p, g in layer(db, "transport_edges") if p["kind"] != "ferry"]
    lines.extend(g for _, g in features("streets"))
    lines.extend(tracks.geometries)
    paths = project(geo.MultiLineString([e["points"] for e in network["edges"]]))
    return geo.STRtree(
        [
            *[
                g.buffer(min(135, 31 + 8 * math.sqrt(p["area_km2"])))
                for p, g in layer(db, "water_reaches")
            ],
            *[g for p, g in features("blocks") if p["kind"] == "park"],
            *[g.buffer(5, quad_segs=2) for g in lines],
            *[g.buffer(3, quad_segs=2) for g in paths.geoms],
        ]
    )


class Terrain:
    """Keep new pads and allocation origins on dry cells at ≤25% grade."""

    def __init__(self, directory):
        slope = gdal.Open(str(directory / "slope_100m.tif"))
        water = gdal.Open(str(directory / "water_100m.tif"))
        self.x, self.dx, _, self.y, _, self.dy = slope.GetGeoTransform()
        degrees = slope.ReadAsArray()
        self.avoid = (
            (water.ReadAsArray() != 0)
            | (degrees < 0)
            | (degrees > math.degrees(math.atan(0.25)))
        )

    def unsuitable(self, extent):
        west, south, east, north = geo.transform(
            extent, INVERSE.transform, interleaved=False
        ).bounds
        x0 = int((west - self.x) / self.dx)
        x1 = int((east - self.x) / self.dx) + 1
        y0 = int((north - self.y) / self.dy)
        y1 = int((south - self.y) / self.dy) + 1
        j, i = np.nonzero(self.avoid[y0:y1, x0:x1])
        if not len(j):
            return geo.Polygon()
        i, j = i + x0, j + y0
        # Dissolve in pixel space for exact shared edges.
        region = geo.coverage_union_all(geo.box(i, j, i + 1, j + 1))
        return geo.transform(
            region,
            lambda x, y: PROJECT.transform(self.x + x * self.dx, self.y + y * self.dy),
            interleaved=False,
        ).buffer(0.1)


def address_records(
    records,
    place,
    centre,
    zones,
    roofs,
    excluded,
    anchors,
    premises,
    people,
    terrain,
    tracks,
):
    key = place["place_id"]
    urban = place["place_type"] in ("town", "port-city", "market-town")
    residential = zones["housing"]
    angle = bearing(residential)
    extent = geo.union_all(list(zones.values()))
    mask = geo.union_all(excluded.geometries.take(excluded.query(extent)))
    if terrain:
        mask = mask.union(terrain.unsuitable(extent))
    clear = {kind: g.difference(mask) for kind, g in zones.items()}
    buildings = []

    def add(kind, source, shape, lot):
        # A local metre grid key survives changes to feature order elsewhere.
        token = f"{key}-{round(shape.centroid.x)}-{round(shape.centroid.y)}"
        b = dict(
            token=token,
            shape=shape,
            lot=lot,
            kind=kind,
            source=source,
            site=None,
            home=None,
            anchor=centre,
            units=[],
        )
        buildings.append(b)
        return b

    for p, shape in roofs:
        margin = 2
        # A fixed locality point in Rudyr is close to a drawn building.
        # Narrow the yard there instead of moving a roof or the footpath.
        for i in tracks.query(shape, predicate="dwithin", distance=2):
            margin = min(margin, shape.distance(tracks.geometries[i]) / 2)
        if margin == 0:
            raise ValueError(f"Modelled track crosses a roof in {key}")
        add(p["kind"], "roof", shape, shape.buffer(margin, join_style="bevel"))

    def assign(anchor, kind, limit):
        choices = [
            b
            for b in buildings
            if b["kind"] == kind and not (b["home"] or b["site"] or b["units"])
        ]
        if choices:
            near = min(choices, key=lambda b: b["shape"].distance(anchor))
            if near["shape"].distance(anchor) < limit:
                return near
        pad = fit(clear[kind], [b["lot"] for b in buildings], anchor, angle)
        return add(kind, "infill", *pad)

    assigned = {}
    # AT-002 is on the outside wall of MK-001. Its travel stop still
    # determines which side of the hall faces the arriving customer.
    stops = {ref: pos for ref, pos, _ in anchors}
    for ref, pos, kind in anchors:
        if ref == "AT-002":
            continue
        if ref == "MK-001":
            # The tour draws the local detour around the regional junction.
            # X is east, tour Z is south. The main doors face the square.
            b = add(
                "centre",
                "market",
                boxes(pos.x, pos.y, 26, 36, 0),
                boxes(pos.x, pos.y, 30, 40, 0),
            )
            ring = geo.LineString(boxes(pos.x, pos.y - 12, 82, 114, 0).exterior.coords)
            records["market_perimeter"].append(
                (ring, dict(id="SQ-MK-001", place_id=key, site_id=ref))
            )
        else:
            b = assign(pos, kind, 60)
        b["home" if ref.startswith("HH-") else "site"] = ref
        b["anchor"] = pos
        assigned[ref] = b

    # Only PR-007 is explicitly the home of a story household. Other
    # unmapped premises receive independent modelled locations.
    for p in premises:
        if p["siteId"]:
            b = assigned[p["siteId"]]
        elif p["id"] == "PR-007":
            b = assigned["HH-0000007"]
        elif p["id"] == "PR-002":
            b = assign(assigned["HH-0000002"]["shape"].centroid, "housing", 0)
            b["kind"] = "farm-base"
        elif p["id"] == "PR-010":
            # 11 Registry Road shares the civic block with the permits
            # office at number 9. It has no published travel anchor.
            origin = assigned["PS-007"]["anchor"]
            b = assign(origin, "service", 42)
            b["anchor"] = origin
        else:
            b = assign(centre, "centre", 400)
        b["units"].append(p)

    for shape, lot in infill(
        residential,
        clear["housing"],
        angle,
        urban,
        place["households"],
        [b["lot"] for b in buildings],
    ):
        add("housing", "sample", shape, lot)

    # A track can bisect a small hamlet and clear every regular sampling
    # position. Fit a cottage in the largest remaining buildable pocket.
    if not any(
        b["kind"] == "housing"
        and not b["home"]
        and clear["housing"].covers(b["shape"].representative_point())
        for b in buildings
    ):
        radius = geo.maximum_inscribed_circle(clear["housing"], tolerance=0.1)
        pad = fit(
            clear["housing"],
            [b["lot"] for b in buildings],
            geo.Point(radius.coords[0]),
            angle,
        )
        add("housing", "sample", *pad)

    sector_numbers = Counter()
    samples = []
    residents, households = place["residents"], place["households"]
    west, _, _, north = extent.bounds
    for b in sorted(buildings, key=lambda b: b["token"]):
        shape, lot, token = b["shape"], b["lot"], b["token"]
        parcel_id, building_id, address_id = "LP-" + token, "BL-" + token, "AD-" + token
        records["parcels"].append(
            (
                lot,
                dict(
                    id=parcel_id,
                    place_id=key,
                    district_code=place["district_code"],
                    land_use=b["kind"],
                    area_m2=lot.area,
                ),
            )
        )
        records["buildings"].append(
            (
                shape,
                dict(
                    id=building_id,
                    place_id=key,
                    parcel_id=parcel_id,
                    kind=b["kind"],
                    source=b["source"],
                    area_m2=shape.area,
                ),
            )
        )
        location = shape.representative_point()
        door = geo.Point(geo.shortest_line(shape.boundary, b["anchor"]).coords[0])
        if b["site"] == "MK-001":
            door = geo.Point(b["anchor"].x, b["anchor"].y - 18)
        if b["units"]:
            address, basis = b["units"][0]["address"], "premises"
        elif b["home"] == "HH-0000001":
            address, basis = "4 Orchard Lane, Marindi", "modelled"
        else:
            row = int((north - location.y) // 250) + 1
            column = int((location.x - west) // 250) + 1
            sector = f"Sector {row:02d}-{column:02d}"
            sector_numbers[sector] += 1
            address, basis = (
                f"{sector_numbers[sector]} {sector}, {place['name']}",
                "sector",
            )
        number, way = address.split(",")[0].split(" ", 1)
        entry = dict(
            id=address_id,
            place_id=key,
            building_id=building_id,
            site_id=b["site"],
            number=number,
            street=way if basis != "sector" else None,
            sector=way if basis == "sector" else None,
            address=address,
            basis=basis,
            access_point="main",
        )
        records["addresses"].append((door, entry))
        if b["site"] == "MK-001":
            approach = geo.LineString([b["anchor"], stops["AT-002"]])
            atm = shape.exterior.intersection(approach)
            records["addresses"].append(
                (
                    atm,
                    dict(
                        entry,
                        id=address_id + "-ATM",
                        site_id="AT-002",
                        access_point="atm",
                    ),
                )
            )
        elif b["site"] == "SC-006":
            # The school hall opens separately during cyclone alerts.
            # Model that access halfway round the building from the main door.
            wall = shape.exterior
            shelter = wall.interpolate(
                (wall.project(door, normalized=True) + 0.5) % 1, normalized=True
            )
            records["addresses"].append(
                (
                    shelter,
                    dict(entry, id=address_id + "-SHELTER", access_point="shelter"),
                )
            )
        for p in b["units"]:
            records["premises_links"].append(
                (
                    door,
                    dict(
                        id=p["id"],
                        place_id=key,
                        address_id=address_id,
                        unit=p["unit"],
                        site_id=p["siteId"] or None,
                    ),
                )
            )

        if b["kind"] != "housing":
            continue
        r = dict(
            id="OR-" + token,
            place_id=key,
            district_code=place["district_code"],
            commune_code=place["commune_code"],
            address_id=address_id,
            anchor_m=location.distance(centre),
        )
        if b["home"]:
            ref = b["home"]
            residents -= people[ref]
            households -= 1
            records["household_links"].append(
                (
                    door,
                    dict(
                        id=ref, place_id=key, address_id=address_id, origin_id=r["id"]
                    ),
                )
            )
            records["residential_points"].append(
                (
                    location,
                    dict(
                        r,
                        kind="story",
                        households=1,
                        residents=people[ref],
                        weight_m2=0.0,
                    ),
                )
            )
        elif clear["housing"].covers(location):
            samples.append((location, r))

    if not samples:
        raise ValueError(f"No valid weighted household location for {key}")
    allocation = distribute(
        clear["housing"], [q for q, _ in samples], households, residents
    )
    for (q, r), (h, n, area) in zip(samples, allocation, strict=True):
        records["residential_points"].append(
            (
                q,
                dict(
                    r,
                    kind="sample",
                    households=int(h),
                    residents=int(n),
                    weight_m2=float(area),
                ),
            )
        )


def write(out, records, screens):
    out.mkdir(parents=True, exist_ok=True)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32744)
    formats = {int: ogr.OFTInteger, float: ogr.OFTReal}
    with ogr.GetDriverByName("GPKG").CreateDataSource(str(out / "homes.gpkg")) as db:
        db.StartTransaction()
        for name in LAYERS:
            shape, row = records[name][0]
            table = db.CreateLayer(
                name,
                srs,
                ogr.CreateGeometryFromWkb(shape.wkb).GetGeometryType(),
                options=[f"DESCRIPTION={LAYERS[name]}"],
            )
            for key, value in row.items():
                field = ogr.FieldDefn(key, formats.get(type(value), ogr.OFTString))
                if key == "id":
                    field.SetUnique(True)
                    field.SetNullable(False)
                table.CreateField(field)
            for shape, row in records[name]:
                f = ogr.Feature(table.GetLayerDefn())
                for key, v in row.items():
                    if v is not None:
                        f.SetField(key, v)
                f.SetGeometry(ogr.CreateGeometryFromWkb(shape.wkb))
                table.CreateFeature(f)
        db.CommitTransaction()
    weights = [p for _, p in records["residential_points"]]
    housing = sum(b["kind"] == "housing" for _, b in records["buildings"])
    info = dict(
        layers=LAYERS,
        crs="EPSG:32744",
        counts={k: len(v) for k, v in records.items()},
        screens=screens,
        housing_without_weights=housing - len(weights),
        households=sum(p["households"] for p in weights),
        residents=sum(p["residents"] for p in weights),
        buildings_by_source=Counter(b["source"] for _, b in records["buildings"]),
        road_generalization=["MK-001"],
    )
    (out / "homes.json").write_text(json.dumps(info, indent=2) + "\n")
    print(info["counts"])


def build(out, transport, terrain):
    db = ogr.Open(str(DATA / "geography/solmara.gpkg"))
    records = defaultdict(list)
    for p, g in layer(db, "farm_plots"):
        records["parcels"].append(
            (
                g,
                dict(
                    id=p["area_id"],
                    place_id=None,
                    district_code=p["district_code"],
                    land_use=p["land_use"],
                    area_m2=g.area,
                ),
            )
        )
    zones, roofs = defaultdict(dict), defaultdict(list)
    for p, g in features("built-up"):
        kind = "housing" if p["kind"] == "residential" else p["kind"]
        group = zones[p["settlementId"]]
        group[kind] = group[kind].union(g) if kind in group else g
    for p, g in features("roofs"):
        roofs[p["settlementId"]].extend((p, q) for q in geo.get_parts(g))
    anchors, premises = defaultdict(list), defaultdict(list)
    for p, g in layer(db, "services"):
        kind = (
            "centre" if p["category"] == "finance" or p["id"] == "MK-001" else "service"
        )
        anchors[p["settlementId"]].append((p["id"], g, kind))
    locations = {
        p["id"]: project(geo.Point(float(p["longitude"]), float(p["latitude"])))
        for p in rows("locations")
    }
    for p in rows("households"):
        anchors[p["settlementId"]].append((p["id"], locations[p["id"]], "housing"))
    for p in rows("premises"):
        premises[p["settlementId"]].append(p)
    people = Counter(p["householdId"] for p in rows("people"))
    paths = []
    if transport:
        model = ogr.Open(str(transport))
        paths = [g for p, g in layer(model, "net_edges") if p["modelled"]]
    tracks = geo.STRtree(paths)
    excluded = exclusions(db, tracks)
    suitability = Terrain(terrain) if terrain else None
    for place, centre in layer(db, "places"):
        key = place["place_id"]
        address_records(
            records,
            place,
            centre,
            zones[key],
            roofs[key],
            excluded,
            anchors[key],
            premises[key],
            people,
            suitability,
            tracks,
        )
    write(
        out, records, dict(terrain_100m=bool(terrain), modelled_tracks=bool(transport))
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--terrain", type=Path)
    parser.add_argument("--transport", type=Path)
    gdal.UseExceptions()
    ogr.UseExceptions()
    with gdal.config_option("GDAL_PAM_ENABLED", "NO"):
        args = parser.parse_args()
        build(args.out, args.transport, args.terrain)
