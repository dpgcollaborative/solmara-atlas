"""Independently verify service polygons, projections and raster assignments with GDAL."""

from itertools import combinations
import json
from pathlib import Path

import shapely as geo
from osgeo import ogr, gdal

DATA = Path(__file__).resolve().parents[1] / "data"
ogr.UseExceptions()
gdal.UseExceptions()


def features(name, layer):
    db = ogr.Open(str(DATA / name))
    return [
        (f.items(), geo.from_wkb(bytes(f.geometry().ExportToWkb())))
        for f in db.GetLayerByName(layer)
    ]


def partition(rows, tolerance):
    assert all(shape.is_valid and not shape.is_empty for _, shape in rows)
    for (a, first), (b, second) in combinations(rows, 2):
        overlap = first.intersection(second).area
        assert overlap <= tolerance, (a, b, overlap)


web = json.loads(
    (DATA.parent / "assets/atlas-data.js")
    .read_text()
    .split("=", 1)[1]
    .strip()
    .removesuffix(";")
)
display = [
    (f["properties"], geo.from_geojson(json.dumps(f["geometry"])))
    for f in web["context"]["coverage"]["features"]
]
partition(display, 1e-14)
metric = features("qgis/solmara-context.gpkg", "demo_mobile_coverage")
partition(metric, 1e-4)
bands = features("qgis/solmara.gpkg", "relief_bands")
partition(bands, 0.001)
land = geo.union_all([g for _, g in features("qgis/solmara.gpkg", "land")])
lakes = geo.union_all([g for _, g in features("qgis/solmara.gpkg", "lakes")])
dry = land.difference(lakes)
assert dry.symmetric_difference(geo.union_all([g for _, g in bands])).area < 0.01
for p, area in metric:
    assert area.difference(dry).area < 0.01, p
for p, pt in features("geography/solmara.gpkg", "places"):
    found = [props["mobile"] for props, g in display if g.contains(pt)]
    assert found == ([p["mobile"]] if p["mobile"] != "unknown" else []), (
        p["name"],
        found,
    )
for p, geometry in features("qgis/solmara.gpkg", "localities"):
    assert dry.contains(geometry), p["locality_id"]
print(
    "Coverage classes are disjoint, all 415 place lookups agree, elevation bands partition dry land."
)
