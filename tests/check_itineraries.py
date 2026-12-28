"""Audit every portable trip geometry against its full precision network path."""

import json
from pathlib import Path
import sys

from osgeo import ogr, osr
import shapely

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_travel import route_coordinates  # noqa: E402

ogr.UseExceptions()
directory = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data/qgis"
matrix = json.loads((ROOT / "data/country/travel.json").read_text())
package = directory / "solmara-country.gpkg"
assert package.stat().st_size < 100 * 1024 * 1024, (
    "Atlas package exceeds portable file size"
)
db = ogr.Open(str(package))
geo = osr.SpatialReference()
geo.ImportFromEPSG(4326)
geo.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
utm = osr.SpatialReference()
utm.ImportFromEPSG(32744)
transform = osr.CoordinateTransformation(geo, utm)
seen = set()
worst = 0
for record in db.GetLayerByName("facility_trips"):
    key = "/".join(record[name] for name in ("originId", "siteId", "season", "mode"))
    assert key not in seen
    seen.add(key)
    trip = matrix["trips"][key]
    assert all(
        record[name] == trip[name]
        for name in ("minutes", "status", "metres", "ferryWait")
    ), key
    if not trip["metres"]:
        assert not record.geometry(), key
        continue
    line = shapely.from_wkb(bytes(record.geometry().ExportToWkb()))
    full = shapely.LineString(
        [p[:2] for p in transform.TransformPoints(route_coordinates(matrix, trip))]
    )
    assert full.coords[0] == line.coords[0] and full.coords[-1] == line.coords[-1], key
    error = shapely.hausdorff_distance(line, full)
    assert error <= 0.01001, (key, error)
    worst = max(worst, error)
assert len(seen) == len(matrix["trips"]) == 21000
print(f"{len(seen)} trips match. Largest drawing deviation {worst:.5f} m.")
