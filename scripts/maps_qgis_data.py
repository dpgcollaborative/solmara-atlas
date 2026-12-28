"""Export the checked Maps tiles as an indexed GeoPackage and aligned rasters."""

import argparse
from array import array
from base64 import b64decode
from collections import Counter
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import maps_qgis_climate as climate

ROOT = Path(__file__).resolve().parents[1]
EPSG = 32744


def check_sources(versions):
    for key, file, name in (
        ("g2", "atlas", "geography"),
        ("p2", "services", "services"),
    ):
        pointer = json.loads((ROOT / "data" / (file + ".json")).read_text())
        if (versions[key], versions[name]) != (
            pointer["manifest_sha256"],
            pointer["current"],
        ):
            raise ValueError(f"Maps does not match the active {name} edition")


def overview():
    script = (ROOT / "maps/tiles/overview.js").read_text()
    if not script.startswith('solmaraTile("overview",') or not script.endswith(");\n"):
        raise ValueError("Expected the Maps overview")
    _, bundle, edition = json.loads("[" + script[12:-3] + "]")
    check_sources(bundle["versions"])
    return bundle, json.loads(decompress(b64decode(bundle["overview"]))), edition


def stats(p):
    fields = {k: p[k] for k in ("name", "residents", "older", "dry", "rain", "delay")}
    for metric in ("older", "dry", "rain", "delay"):
        fields[metric + "_pct"] = (
            100 * p[metric] / p["residents"] if p["residents"] else None
        )
    return fields


def geography(atlas):
    for p in atlas["places"]:
        row = dict(
            place_id=p["id"],
            district=p["district"],
            commune=p["commune"],
            province=p["province"],
            kind=p["type"],
            elevation_m=p["elevation"],
            households=p["households"],
            **stats(p),
        )
        yield "settlements", row, climate.point(*p["xy"])
    for p in atlas["sites"]:
        row = dict(
            site_id=p["id"],
            place_id=p["place"],
            door_id=p["door"] or "",
            **{
                k: p.get(k) or ""
                for k in (
                    "name",
                    "service",
                    "kind",
                    "label",
                    "operator",
                    "position",
                    "source",
                    "services",
                    "access",
                )
            },
        )
        yield "services", row, climate.point(*p["xy"])
    for r in atlas["regions"]:
        # The two offshore district components are disjoint islands.
        yield (
            r["level"] + "s",
            dict(code=r["id"], parent=r["parent"], **stats(r)),
            dict(type="MultiPolygon", coordinates=[[ring] for ring in r["rings"]]),
        )
    for name in ("islands", "lakes", "rivers", "roads", "contours", "boundaries"):
        for p in atlas[name]:
            area = name in ("islands", "lakes")
            xy = p["xy"]
            # The authored West Coast Road includes an empty placeholder.
            if name == "roads" and not xy and p["name"] == "West Coast Road":
                continue
            row = {k: v for k, v in p.items() if k not in ("xy", "approach")}
            if name == "roads":
                row["approach"] = int(p.get("approach", False))
            yield (
                name,
                row,
                dict(
                    type="Polygon" if area else "LineString",
                    coordinates=[xy] if area else xy,
                ),
            )
    for x, y, z in atlas["peaks"]:
        yield "summits", dict(elevation_m=z), climate.point(x, y)


def from_maps(theme):
    script = ROOT / "maps/explore" / f"qgis-{theme}.mjs"
    with subprocess.Popen(
        ["node", str(script)], stdout=subprocess.PIPE, encoding="utf8"
    ) as process:
        try:
            for row in process.stdout:
                yield json.loads(row)
        finally:
            process.stdout.close()
        if process.wait():
            raise RuntimeError("Maps export failed for " + theme)


def area_history(atlas):
    """Match the browser's unweighted averages of settlement centres."""
    places = climate.read_tile("history")["places"]
    for region in atlas["regions"]:
        level = region["level"]
        members = [
            places[p["id"]] for p in atlas["places"] if p[level + "Id"] == region["id"]
        ]
        geometry = dict(
            type="MultiPolygon", coordinates=[[ring] for ring in region["rings"]]
        )
        for records in zip(*(climate.history(s) for s in members), strict=True):
            r = records[0]
            means = {
                k: sum(item[k] for item in records) / len(records)
                for k in (
                    "temp_c",
                    "rain_mm",
                    "normal_temp_c",
                    "normal_rain_mm",
                    "delta_temp_c",
                    "delta_rain_mm",
                )
            }
            yield (
                level + "_history",
                dict(
                    code=region["id"],
                    name=region["name"],
                    centres=len(members),
                    month_start=r["month_start"],
                    **means,
                ),
                geometry,
            )


def features(atlas):
    yield from geography(atlas)
    yield from area_history(atlas)
    names = {p["id"]: p["name"] for p in atlas["places"]}
    centres = {p["id"]: p["xy"] for p in atlas["places"]}
    for table, row, geom in climate.features(centres):
        if "place_id" in row:
            row["place_name"] = names[row["place_id"]]
        yield table, row, geom
    yield from from_maps("landscape")
    yield from from_maps("streets")


def field_type(ogr, name, value):
    if name == "month_start":
        return ogr.OFTDate
    if name.endswith(("_pct", "_mm", "_c", "_p10", "_p90", "_m")) or name in (
        "minutes",
        "area",
    ):
        return ogr.OFTReal
    if isinstance(value, int):
        return ogr.OFTInteger64
    if isinstance(value, float):
        return ogr.OFTReal
    return ogr.OFTString


def write_vectors(path, records):
    from osgeo import ogr, osr

    ogr.UseExceptions()
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(EPSG)
    tables = {}
    counts = Counter()
    with ogr.GetDriverByName("GPKG").CreateDataSource(str(path)) as db:
        db.StartTransaction()
        for name, row, geo in records:
            if name not in tables:
                print("Creating", name, flush=True)
                kind = getattr(ogr, "wkb" + geo["type"])
                layer = db.CreateLayer(name, srs, kind, options=["SPATIAL_INDEX=NO"])
                for field, value in row.items():
                    layer.CreateField(
                        ogr.FieldDefn(field, field_type(ogr, field, value))
                    )
                tables[name] = (layer, layer.GetLayerDefn(), tuple(row), geo["type"])
            layer, definition, fields, kind = tables[name]
            if geo["type"] != kind or fields != tuple(row):
                raise ValueError(
                    f"Inconsistent feature schema for {name}: {tuple(row)}"
                )
            feature = ogr.Feature(definition)
            for i, value in enumerate(row.values()):
                if value is not None:
                    feature.SetField(i, value)
            geom = ogr.CreateGeometryFromJson(json.dumps(geo, allow_nan=False))
            if geom is None or geom.IsEmpty():
                raise ValueError(f"Invalid geometry for {name} {counts[name]}")
            feature.SetGeometryDirectly(geom)
            layer.CreateFeature(feature)
            counts[name] += 1
        db.CommitTransaction()
        print("Indexing spatial layers", flush=True)
        for name in tables:
            result = db.ExecuteSQL(f"SELECT CreateSpatialIndex('{name}', 'geom')")
            if result.GetNextFeature().GetField(0) != 1:
                raise ValueError("Cannot index " + name)
            db.ReleaseResultSet(result)
    with sqlite3.connect(path) as conn:
        for name, cols in {
            "district_history": ["month_start"],
            "commune_history": ["month_start"],
            "climate_history": ["month_start", "place_id"],
            "climate_projection": ["scenario"],
            "climate_annual": ["year"],
            "climate_normals": ["month"],
            "services": ["service"],
            "proposed_doors": ["door_id"],
            "registered_doors": ["door_id"],
            "settlements": ["place_id"],
            "registered_buildings": ["map_id"],
            "proposed_buildings": ["map_id"],
        }.items():
            for col in cols:
                conn.execute(f"CREATE INDEX idx_{name}_{col} ON {name}({col})")
    return counts


def write_rasters(folder, bundle, atlas):
    from osgeo import gdal, osr

    srs = osr.SpatialReference()
    srs.ImportFromEPSG(EPSG)

    def save(name, meta, data, kind, nodata):
        w, h, step = meta["width"], meta["height"], meta["step"]
        if len(data) != w * h * gdal.GetDataTypeSize(kind) // 8:
            raise ValueError("Unexpected grid size for " + name)
        with gdal.GetDriverByName("GTiff").Create(
            str(folder / (name + ".tif")),
            w,
            h,
            1,
            kind,
            options=["TILED=YES", "COMPRESS=DEFLATE"],
        ) as dest:
            dest.SetSpatialRef(srs)
            dest.SetGeoTransform(
                [
                    meta.get("left", meta.get("x")),
                    step,
                    0,
                    meta.get("top", meta.get("y")),
                    0,
                    -step,
                ]
            )
            band = dest.GetRasterBand(1)
            band.SetNoDataValue(nodata)
            band.WriteRaster(0, 0, w, h, data, buf_type=kind)

    raw = array("h", decompress(b64decode(bundle["grid"])))
    if sys.byteorder == "big":
        raw.byteswap()
    save("Elevation", bundle["dem"], raw.tobytes(), gdal.GDT_Int16, -9999)
    cover = atlas["cover"]
    save("Land cover", cover, bytes(map(int, cover["grid"])), gdal.GDT_Byte, 0)
    coast = climate.read_tile("coast")["grid"]
    save("Coast", coast, bytes(coast["data"]), gdal.GDT_Byte, 0)
    storm = climate.read_tile("storm")["grid"]
    save("Runoff", storm, array("f", storm["data"]).tobytes(), gdal.GDT_Float32, -1)


def inputs():
    for name in ("atlas", "services"):
        yield ROOT / "data" / (name + ".json")
    # The drawing helpers affect geometry even when a source tile is unchanged.
    for name in (
        "qgis-streets.mjs",
        "qgis-landscape.mjs",
        "qgis-tile.mjs",
        "entry.mjs",
        "fields-draw.js",
        "urban.mjs",
        "parks.mjs",
        "settlement.mjs",
        "landscape.mjs",
    ):
        yield ROOT / "maps/explore" / name
    for group in ("tiles", "climate"):
        yield from sorted((ROOT / "maps" / group).glob("*.js"))


def fingerprint():
    h = sha256()
    for p in inputs():
        h.update(p.relative_to(ROOT).as_posix().encode())
        h.update(sha256(p.read_bytes()).digest())
    return h.hexdigest()


def build(folder):
    from osgeo import gdal

    gdal.UseExceptions()
    bundle, atlas, edition = overview()
    signature = fingerprint()
    folder.mkdir()
    write_rasters(folder, bundle, atlas)
    counts = write_vectors(folder / "Maps.gpkg", features(atlas))
    for view in ("registered", "proposed"):
        if (
            counts[view + "_buildings"] != bundle["buildings"]
            or counts[view + "_doors"] != bundle["doors"]
        ):
            raise ValueError("Incomplete settlement export for " + view)
    if signature != fingerprint():
        raise ValueError("Maps inputs changed during export")
    versions = {
        k: bundle["versions"][k]
        for k in ("geography", "services", "addresses", "housing", "g2", "p2")
    }
    manifest = dict(
        versions,
        climate=climate.EDITION,
        tile_edition=edition,
        source_sha256=signature,
        features=counts,
    )
    (folder / "atlas.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder.resolve())
