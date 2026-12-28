"""Refresh miniature/heights.js with GDAL's ogr2ogr on PATH."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def export_heights():
    # Take centroids in the atlas's metric CRS before transforming to lon/lat.
    collection = subprocess.check_output(
        [
            "ogr2ogr",
            "-f",
            "GeoJSON",
            "/vsistdout/",
            ROOT / "data/source/solmara-2026.4.gpkg",
            "-dialect",
            "SQLite",
            "-sql",
            "SELECT ST_Centroid(geom) AS geom, elevation_m "
            "FROM elevation_cells ORDER BY fid",
            "-t_srs",
            "EPSG:4326",
            "-lco",
            "COORDINATE_PRECISION=6",
        ]
    )
    samples = [
        [*feature["geometry"]["coordinates"], feature["properties"]["elevation_m"]]
        for feature in json.loads(collection)["features"]
    ]
    data = json.dumps(samples, separators=(",", ":"))
    output = ROOT / "miniature/heights.js"
    output.parent.mkdir(exist_ok=True)
    output.write_text(f"globalThis.solmaraHeights = {data};\n", encoding="utf-8")


if __name__ == "__main__":
    export_heights()
