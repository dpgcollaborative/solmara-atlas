"""Use the QGIS Python environment to check the published land-use overlays."""

import argparse
import json
from pathlib import Path

import numpy as np
import shapely as geo
from osgeo import gdal, ogr
from pyproj import Transformer

DATA = Path(__file__).resolve().parents[1] / "data"
PROJECT = Transformer.from_crs(4326, 32744, always_xy=True)


def check(directory):
    atlas = ogr.Open(str(directory / "solmara.gpkg"))

    def geometries(layer):
        for feature in atlas.GetLayerByName(layer):
            if layer == "transport_edges" and feature["kind"] == "ferry":
                continue
            yield geo.from_wkb(bytes(feature.geometry().ExportToWkb()))

    def country(layer):
        data = json.loads((DATA / "country" / f"{layer}.geojson").read_text())
        return [geo.geometry.shape(f["geometry"]) for f in data["features"]]

    def project(shapes):
        return geo.transform(shapes, PROJECT.transform, interleaved=False)

    water = project([*geometries("water_reaches"), *geometries("lakes")])
    roads = project([*geometries("transport_edges"), *country("streets")])
    network = json.loads((DATA / "country/network.json").read_text())
    paths = project([geo.LineString(e["points"]) for e in network["edges"]])
    fields = json.loads((DATA / "country/farmland.geojson").read_text())["features"]
    registered = [
        f for f in fields if f["properties"]["area_id"] == "NAGDI-PARCEL-000006"
    ]
    assert len(registered) == 1, "Missing or duplicated Marindi agricultural parcel"
    parcel = project(geo.geometry.shape(registered[0]["geometry"]))
    anchor = project(geo.Point(79.19856889, -10.33577162))
    assert parcel.centroid.distance(anchor) < 0.02 and parcel.contains(anchor)
    assert abs(parcel.area - 40000) < 5
    assert registered[0]["properties"]["district_code"] == "XS-0202"
    district = next(
        geo.from_wkb(bytes(f.geometry().ExportToWkb()))
        for f in atlas.GetLayerByName("adm2")
        if f["admin_code"] == "XS-0202"
    )
    assert project(district).covers(parcel)
    # Check the whole polygon against the scaled bank, including the
    # parts of each field edge between the viewer's vertex samples.
    for f in atlas.GetLayerByName("water_reaches"):
        channel = project(geo.from_wkb(bytes(f.geometry().ExportToWkb())))
        half_width = min(135, 31 + 8 * f["area_km2"] ** 0.5)
        assert parcel.distance(channel) > half_width + 25
    assert not geo.intersects(parcel, paths).any()
    banks = geo.STRtree(water)
    lanes = geo.STRtree(roads)
    raster = gdal.Open(str(directory / "elevation.tif"))
    z = raster.ReadAsArray().astype(float)
    z[z == raster.GetRasterBand(1).GetNoDataValue()] = np.nan
    slope = np.hypot(*np.gradient(z, 400))
    west, dx, _, north, _, dy = raster.GetGeoTransform()
    errors = []
    for name in ("farmland", "built-up", "blocks", "roofs"):
        parts = geo.get_parts(country(name))
        footprints = project(parts)
        assert len(parts) and geo.is_valid(footprints).all(), name
        # A town includes its streets. Its blocks, roof groups and fields
        # must leave room for the carriageway, even on a seasonal route.
        checks = [("water", banks, 24)]
        if name != "built-up":
            checks.append(("roads", lanes, 4))
        if name != "farmland":
            assert geo.distance(parcel, footprints).min() > 24, name
        for label, index, setback in checks:
            row, _ = index.query(footprints, predicate="dwithin", distance=setback)
            if len(row):
                errors.append(f"{name}: {len(set(row))} too close to {label}")
        if name == "roofs":
            # A U-shaped roof can pass the polygon check while the box in
            # the close-up scene would still span a street or a doorway.
            boxes = geo.minimum_rotated_rectangle(footprints)
            routes = geo.STRtree([*roads, *paths])
            row, _ = routes.query(boxes, predicate="intersects")
            if len(row):
                errors.append(f"{len(set(row))} roof boxes across access routes")
        centres = geo.point_on_surface(parts)
        i = ((geo.get_x(centres) - west) / dx).astype(int)
        j = ((geo.get_y(centres) - north) / dy).astype(int)
        # The coast polygon takes precedence where 400 m samples are absent.
        bad = slope[j, i] > (0.12 if name == "farmland" else 0.25)
        if name == "farmland":
            bad |= z[j, i] >= 300
        if bad.any():
            errors.append(f"{name}: {bad.sum()} outside the terrain limits")
    assert not errors, ", ".join(errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=DATA / "geography")
    ogr.UseExceptions()
    gdal.UseExceptions()
    with gdal.config_option("GDAL_PAM_ENABLED", "NO"):
        check(parser.parse_args().directory)
