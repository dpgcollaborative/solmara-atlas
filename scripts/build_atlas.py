"""Derive the service atlas, projected desktop layers and offline web data.

Run with QGIS Python after the national geography and network builds. Source
material lives under data/source. Never read a previous derivative as terrain.
"""

import csv
import json
import shutil
import sqlite3
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import shapely as geo
from osgeo import gdal, ogr, osr

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOURCE = DATA / "source"
MODEL = DATA / "geography"
DESKTOP = DATA / "qgis"
BANDS = [
    "Coastal lowlands",
    "Foothills",
    "Uplands",
    "Mountain slopes",
    "Summit terrain",
]
LEVELS = [200, 600, 1500, 2300]
CLASSES = [None, "none", "voice-only", "patchy-4g", "reliable-4g"]
gdal.UseExceptions()
ogr.UseExceptions()
gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")


def crs(epsg):
    source = osr.SpatialReference()
    source.ImportFromEPSG(epsg)
    source.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return source


METRIC, WGS = crs(32744), crs(4326)
PROJECT = osr.CoordinateTransformation(WGS, METRIC)
GEOGRAPHIC = osr.CoordinateTransformation(METRIC, WGS)


def transform(shape, operation):
    geometry = ogr.CreateGeometryFromWkb(geo.to_wkb(shape))
    geometry.Transform(operation)
    return geo.from_wkb(bytes(geometry.ExportToWkb()))


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def shape(feature):
    return geo.from_wkb(bytes(feature.GetGeometryRef().ExportToWkb()))


def ogr_shape(geometry):
    if not geometry.is_valid or geometry.is_empty:
        raise ValueError(f"Bad geometry: {geo.is_valid_reason(geometry)}")
    return ogr.CreateGeometryFromWkb(geo.to_wkb(geometry))


def feature(geometry, **properties):
    return {
        "type": "Feature",
        "properties": properties,
        "geometry": json.loads(geo.to_geojson(geometry)),
    }


def collection(features):
    return {"type": "FeatureCollection", "features": list(features)}


def polygons(geometry):
    if geometry.geom_type == "Polygon":
        return geo.MultiPolygon([geometry])
    return geo.MultiPolygon(
        [
            p
            for p in geo.get_parts(geometry)
            if p.geom_type == "Polygon" and not p.is_empty
        ]
    )


def model_layers():
    db = ogr.Open(str(MODEL / "solmara.gpkg"))

    def layer(key):
        return [(f.items(), shape(f)) for f in db.GetLayerByName(key)]

    return {
        key: layer(key)
        for key in ["places", "transport_edges", "rivers", "water_reaches", "lakes"]
    }


def grid(name):
    source = gdal.Open(str(MODEL / (name + ".tif")))
    band = source.GetRasterBand(1)
    values = band.ReadAsArray()
    values[values == band.GetNoDataValue()] = 0
    return source.GetGeoTransform(), values


def grid_corners(geometry, affine):
    """Node all boundaries at the same pixel corners before the nonlinear CRS change.

    Polygonize can encode the two sides of a boundary using different
    numbers of vertices. A single long line does not project like the
    neighbouring chain of individual cells.
    """
    west, dx, _, north, _, dy = affine

    def corners(ring):
        coords = []
        old = None
        for x, y in ring.coords:
            i, j = round((x - west) / dx), round((y - north) / dy)
            if old:
                u, v = old
                steps = max(abs(i - u), abs(j - v))
                if i != u and j != v:
                    raise ValueError("Non-orthogonal coverage grid")
                for k in range(1, steps):
                    coords.append(
                        (
                            west + dx * (u + (i - u) * k // steps),
                            north + dy * (v + (j - v) * k // steps),
                        )
                    )
            coords.append((west + dx * i, north + dy * j))
            old = (i, j)
        return coords

    return geo.MultiPolygon(
        [
            geo.Polygon(corners(p.exterior), [corners(r) for r in p.interiors])
            for p in geo.get_parts(geometry)
            if p.geom_type == "Polygon"
        ]
    )


def regions(name, land):
    """Contour elevations by linear interpolation. Keep categorical cell edges."""
    affine, values = grid(name)
    memory = gdal.GetDriverByName("MEM").Create(
        "", *values.shape[::-1], 1, gdal.GDT_Float32
    )
    memory.SetProjection(WGS.ExportToWkt())
    memory.SetGeoTransform(affine)
    band = memory.GetRasterBand(1)
    band.WriteArray(values)
    output = ogr.GetDriverByName("MEM").CreateDataSource("")
    layer = output.CreateLayer("classes", WGS, ogr.wkbUnknown)
    layer.CreateField(ogr.FieldDefn("value", ogr.OFTInteger))
    if name == "elevation":
        gdal.ContourGenerateEx(
            band,
            layer,
            options=[
                "POLYGONIZE=YES",
                "ELEV_FIELD_MIN=0",
                "FIXED_LEVELS=0,200,600,1500,2300,3100",
            ],
        )
    else:
        gdal.Polygonize(band, band, layer, 0)
    groups = defaultdict(list)
    for f in layer:
        key = int(f["value"])
        if name == "elevation":
            key = sum(key >= x for x in LEVELS)
        elif not key:
            continue
        groups[key].append(geo.make_valid(shape(f)))
    for key in sorted(groups):
        dissolved = geo.union_all(groups[key])
        if name == "mobile":
            dissolved = grid_corners(dissolved, affine)
        area = polygons(transform(dissolved, PROJECT).intersection(land))
        if not area.is_empty:
            yield key, area


def add_layer(db, name, title, description, kind, schema, rows):
    layer = db.CreateLayer(
        name, METRIC, kind, [f"IDENTIFIER={title}", f"DESCRIPTION={description}"]
    )
    for column, field in schema:
        layer.CreateField(ogr.FieldDefn(column, field))
    for properties, geometry in rows:
        record = ogr.Feature(layer.GetLayerDefn())
        for column, _ in schema:
            record[column] = properties[column]
        record.SetGeometry(ogr_shape(geometry))
        layer.CreateFeature(record)


def update_table(db, name, key, values):
    layer = db.GetLayerByName(name)
    remaining = set(values)
    for row in layer:
        code = row.GetFID() if key is None else row[key]
        props, geometry = values[code]
        for field, value in props.items():
            row[field] = value
        if geometry is not None:
            row.SetGeometry(ogr_shape(geometry))
        layer.SetFeature(row)
        remaining.remove(code)
    if remaining:
        raise ValueError(f"Unmatched {name} rows: {remaining}")


def alignments(edges):
    parts = defaultdict(dict)
    for p, line in edges:
        if p["kind"] != "alignment":
            continue
        part = parts[p["source_fid"]].setdefault(p["part"], [])
        coords = list(line.coords)
        if part and part[-1] != coords[0]:
            raise ValueError("Broken road at " + p["edge_id"])
        part.extend(coords[1:] if part else coords)
    return {
        fid: geo.MultiLineString(list(lines.values())) for fid, lines in parts.items()
    }


def build_base(path, web, model):
    shutil.copyfile(SOURCE / "solmara-2026.4.gpkg", path)
    db = ogr.Open(str(path), 1)
    db.StartTransaction()
    land = geo.union_all([shape(f) for f in db.GetLayerByName("land")])
    land = land.difference(
        geo.union_all([shape(f) for f in db.GetLayerByName("lakes")])
    )
    rows = list(regions("elevation", land))
    if [v for v, _ in rows] != list(range(5)):
        raise ValueError("Incomplete elevation bands")
    add_layer(
        db,
        "relief_bands",
        "Terrain by height",
        "Continuous bands of the national elevation grid in metres.",
        ogr.wkbMultiPolygon,
        [("relief_class", ogr.OFTInteger), ("label", ogr.OFTString)],
        [({"relief_class": v, "label": BANDS[v]}, g) for v, g in rows],
    )
    web["relief"] = collection(
        feature(transform(g, GEOGRAPHIC), band=v) for v, g in rows
    )
    # The current lowland area is a physical descriptor. Census weights
    # represent the baseline allocation and are retained independently.
    low = geo.union_all([g for v, g in rows if v < 2])
    communes = db.GetLayerByName("admin_communes")
    communes.CreateField(ogr.FieldDefn("allocation_km2", ogr.OFTReal))
    for f in communes:
        f["allocation_km2"] = f["habitable_km2"]
        f["habitable_km2"] = round(low.intersection(shape(f)).area / 1e6, 2)
        communes.SetFeature(f)
    # Keep the 1,752 source polygons and their IDs for old joins. Their
    # values sample the closest grid centre. The DEM remains authoritative.
    (west, dx, _, north, _, dy), dem = grid("elevation")
    elevations = {}
    for f in db.GetLayerByName("elevation_cells"):
        p = transform(shape(f).centroid, GEOGRAPHIC)
        m = round(float(dem[int((p.y - north) / dy), int((p.x - west) / dx)]))
        level = sum(m >= x for x in LEVELS)
        elevations[f.GetFID()] = (
            {"elevation_m": m, "relief_class": level, "label": BANDS[level]},
            None,
        )
    update_table(db, "elevation_cells", None, elevations)
    rivers = {p["source_id"]: p for p, _ in model["rivers"]}
    named = defaultdict(list)
    streams = []
    for p, line in model["water_reaches"]:
        if p["kind"] == "lake_link":
            continue
        rid = p["river_id"]
        if rid is not None:
            named[rid].append((p["river_seq"], line))
        streams.append(
            feature(
                line,
                reach_id=p["reach_id"],
                river_id=rid,
                name=p["river_name"],
                importance=rivers.get(rid, {}).get("importance", 2),
                season=p["season"],
                basin_id=p["basin_id"],
            )
        )
    web["rivers"] = collection(streams)
    # A legacy basin number is an Azgaar reference. A canonical BAS- key
    # identifies a model outlet. Change the field type explicitly.
    river_layer = db.GetLayerByName("rivers")
    river_layer.AlterFieldDefn(
        river_layer.FindFieldIndex("basin_id", 1),
        ogr.FieldDefn("basin_id", ogr.OFTString),
        ogr.ALTER_TYPE_FLAG,
    )
    update_table(
        db,
        "rivers",
        "source_id",
        {
            rid: (
                {"basin_id": rivers[rid]["basin_id"]},
                transform(geo.MultiLineString([g for _, g in sorted(lines)]), PROJECT),
            )
            for rid, lines in named.items()
        },
    )
    add_layer(
        db,
        "water_reaches",
        "Stream network",
        "All visible seasonal and perennial reaches in downstream order.",
        ogr.wkbLineString,
        [
            ("reach_id", ogr.OFTString),
            ("river_id", ogr.OFTInteger),
            ("name", ogr.OFTString),
            ("importance", ogr.OFTInteger),
            ("season", ogr.OFTString),
            ("basin_id", ogr.OFTString),
        ],
        [
            (
                f["properties"],
                transform(geo.from_geojson(compact(f["geometry"])), PROJECT),
            )
            for f in streams
        ],
    )
    roads = alignments(model["transport_edges"])
    web["roads"] = collection(
        feature(
            roads[r.GetFID()],
            **{"class": r["road_class"]},
            name=r["name"],
            source_id=r["source_id"],
            source_fid=r.GetFID(),
        )
        for r in db.GetLayerByName("roads")
    )
    projected = {key: transform(line, PROJECT) for key, line in roads.items()}
    update_table(
        db, "roads", None, {key: ({}, line) for key, line in projected.items()}
    )
    ferries = {
        p["ferry_id"]: (round(p["length_m"] / 1000, 2), line)
        for p, line in model["transport_edges"]
        if p["kind"] == "ferry"
    }
    update_table(
        db,
        "ferry_routes",
        "ferry_id",
        # The original metric vertices coincide exactly with the ports.
        # Round-tripping six-decimal web coordinates displaces the dock.
        {key: ({"length_km": km}, None) for key, (km, _) in ferries.items()},
    )
    for sailing in web["ferries"]["features"]:
        properties = sailing["properties"]
        properties["lengthKm"], line = ferries[properties["code"]]
        sailing["geometry"] = json.loads(geo.to_geojson(line))
    heights = {p["place_id"]: p["elevation_m"] for p, _ in model["places"]}
    network = geo.MultiLineString(
        [line for m in projected.values() for line in m.geoms]
    )
    localities = db.GetLayerByName("localities")
    for field in ("allocation_m", "allocation_road_m"):
        localities.CreateField(ogr.FieldDefn(field, ogr.OFTInteger))
    for f in localities:
        f["allocation_m"] = f["elevation_m"]
        f["allocation_road_m"] = f["road_distance_m"]
        f["elevation_m"] = round(heights[f["locality_id"]])
        f["road_distance_m"] = round(shape(f).distance(network))
        localities.SetFeature(f)
    farms = json.loads((DATA / "country/farmland.geojson").read_text())
    web["farmland"] = farms
    # Replace coarse historical agricultural polygons in a fresh working
    # copy. Keep the 24 source areas intact in the geographic inputs.
    table = db.GetLayerByName("farmland")
    for identifier in [f.GetFID() for f in table]:
        table.DeleteFeature(identifier)
    for f in farms["features"]:
        row = ogr.Feature(table.GetLayerDefn())
        for key in ["area_id", "name", "land_use", "district_code"]:
            row[key] = f["properties"][key]
        row.SetGeometry(
            ogr_shape(
                polygons(transform(geo.from_geojson(compact(f["geometry"])), PROJECT))
            )
        )
        table.CreateFeature(row)
    db.CommitTransaction()
    db = None
    with sqlite3.connect(path) as con:
        con.execute(
            "UPDATE gpkg_contents SET description=? WHERE table_name='farmland'",
            ("Modelled fields screened against roads, channels and relief.",),
        )
    return list(regions("mobile", land))


def update_context(path, web, zones):
    shutil.copyfile(SOURCE / "context-2026.4.gpkg", path)
    db = ogr.Open(str(path), 1)
    db.StartTransaction()
    table = db.GetLayerByName("demo_mobile_coverage")
    coverage = []
    for fid in [f.GetFID() for f in table]:
        table.DeleteFeature(fid)
    for key, geometry in zones:
        properties = dict(
            zoneId=f"RF-{key:02d}",
            name=["", "No signal", "Voice and SMS", "Patchy 4G", "Reliable 4G"][key],
            mobile=CLASSES[key],
        )
        row = ogr.Feature(table.GetLayerDefn())
        for field, value in properties.items():
            row[field] = value
        row.SetGeometry(ogr_shape(geometry))
        table.CreateFeature(row)
        coverage.append(
            feature(
                geo.set_precision(transform(geometry, GEOGRAPHIC), 1e-10), **properties
            )
        )
    web["context"]["coverage"] = collection(coverage)
    for kind in ("times", "routes"):
        data = json.loads((DATA / f"context/travel-{kind}.geojson").read_text())
        web["travel"][kind] = data
        # Segment timing arrays travel with the web animation. The two
        # GeoPackage layers share the fixed scalar itinerary schema.
        values = {
            f["properties"]["travelId"]: (
                {
                    k: v
                    for k, v in f["properties"].items()
                    if k not in {"segmentMinutes", "sailing"}
                },
                transform(geo.from_geojson(compact(f["geometry"])), PROJECT),
            )
            for f in data["features"]
        }
        # Newly local services remove some old trips and can add others.
        # Replace only the generated route rows in this private working copy.
        if kind == "routes":
            table = db.GetLayerByName("demo_travel_routes")
            for fid in [r.GetFID() for r in table]:
                table.DeleteFeature(fid)
            for props, geometry in values.values():
                row = ogr.Feature(table.GetLayerDefn())
                for key, value in props.items():
                    row[key] = value
                row.SetGeometry(ogr_shape(geometry))
                table.CreateFeature(row)
        else:
            update_table(db, "demo_travel_" + kind, "travelId", values)
    db.CommitTransaction()
    db = None


def main():
    web = json.loads(
        (SOURCE / "atlas-2026.4.js")
        .read_text()
        .split("=", 1)[1]
        .strip()
        .removesuffix(";")
    )
    catalog = json.loads((MODEL / "catalog.json").read_text())
    web["geography"] = {
        key: catalog[key]
        for key in ("version", "baseline", "status", "vertical_reference")
    }
    # These three historical layers are the constraints for the live 3D
    # reconstruction. Current applications always read the top-level layers.
    web["atlas"]["derivation"] = {
        k: web["atlas"][k] for k in ("roads", "rivers", "farmland")
    }
    web["comparison"] = {
        "context": {"coverage": web["context"]["coverage"]},
        "travel": {
            "routes": collection(
                f
                for f in web["travel"]["routes"]["features"]
                if f["properties"]["travelId"].startswith(
                    ("ST-0904/hospital/", "ST-0739/hospital/")
                )
            )
        },
    }
    model = model_layers()
    # Keep one searchable entry per geographic name. Reach keys preserve
    # seasonal segments, while submerged lake links are never drawn as rivers.
    lakes = {p["lake_id"]: p["name"] for p, _ in model["lakes"]}
    web["riverIndex"] = []
    for river, _ in model["rivers"]:
        segments = sorted(
            (
                p
                for p, _ in model["water_reaches"]
                if p["river_id"] == river["source_id"]
            ),
            key=lambda p: p["river_seq"],
        )
        web["riverIndex"].append(
            {
                "source_id": river["source_id"],
                "name": river["name"],
                "length_km": river["length_km"],
                "basin_id": river["basin_id"],
                "end_kind": river["end_kind"],
                "from_m": segments[0]["from_m"],
                "to_m": segments[-1]["to_m"],
                "via": next(
                    (lakes[p["lake_id"]] for p in segments if p["kind"] == "lake_link"),
                    None,
                ),
                "reaches": [p["reach_id"] for p in segments if p["kind"] == "river"],
            }
        )
    web["gazetteer"] = collection(feature(g, **p) for p, g in model["places"])
    with TemporaryDirectory() as work:
        scratch = Path(work)
        zones = build_base(scratch / "solmara.gpkg", web["atlas"], model)
        update_context(scratch / "solmara-context.gpkg", web, zones)
        # Keep the historic layers as queryable tables. Both print layouts
        # and the live map render the detailed bands and stream network.
        with (
            ZipFile(SOURCE / "solmara-2026.4.qgz") as src,
            ZipFile(scratch / "solmara.qgz", "w") as target,
        ):
            for info in src.infolist():
                body = src.read(info)
                if info.filename.endswith(".qgs"):
                    body = body.replace(
                        b"layername=elevation_cells", b"layername=relief_bands"
                    )
                    body = body.replace(b"layername=rivers", b"layername=water_reaches")
                target.writestr(info, body)
        for file in ("solmara.gpkg", "solmara-context.gpkg", "solmara.qgz"):
            shutil.copyfile(scratch / file, DESKTOP / file)
    (DATA / "context/mobile-coverage.geojson").write_text(
        compact(web["context"]["coverage"]) + "\n"
    )
    with (DATA / "administrative/solmara-gazetteer.csv").open("w", newline="") as out:
        names = [
            *web["gazetteer"]["features"][0]["properties"],
            "longitude",
            "latitude",
        ]
        writer = csv.DictWriter(out, names, lineterminator="\n")
        writer.writeheader()
        for p, g in model["places"]:
            writer.writerow({**p, "longitude": f"{g.x:.6f}", "latitude": f"{g.y:.6f}"})
    (ROOT / "assets/atlas-data.js").write_text(
        "globalThis.solmara = " + compact(web) + ";\n"
    )
    print(
        "Atlas",
        catalog["version"],
        "with",
        len(web["atlas"]["rivers"]["features"]),
        "streams and",
        len(zones),
        "coverage classes",
    )


if __name__ == "__main__":
    main()
