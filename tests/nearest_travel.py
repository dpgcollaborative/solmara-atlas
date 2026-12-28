"""Check the legacy regional refresh on disposable inputs using QGIS Python."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ASSET = Path("assets/atlas-data.js")
ROUTES = Path("data/context/travel-routes.geojson")
OUTPUTS = (
    ASSET,
    ROUTES,
    Path("data/context/travel-times.csv"),
    Path("data/context/travel-times.geojson"),
)


class NearestTravel(unittest.TestCase):
    def test_refresh_preserves_timed_itineraries(self):
        with tempfile.TemporaryDirectory() as folder:
            stage = Path(folder)
            for path in [
                *OUTPUTS,
                Path("data/geography/solmara.gpkg"),
                Path("data/geography/catalog.json"),
                Path("data/source/travel.json"),
                Path("data/country/registration-offices.csv"),
                Path("data/country/services.csv"),
                Path("data/health/facilities.csv"),
            ]:
                (stage / path.parent).mkdir(exist_ok=True, parents=True)
                shutil.copyfile(ROOT / path, stage / path)
            for script in (
                "build_nearest_travel",
                "build_network",
                "simulate_access",
                "rebuild_geography",
            ):
                path = Path(f"scripts/{script}.py")
                (stage / path.parent).mkdir(exist_ok=True, parents=True)
                shutil.copyfile(ROOT / path, stage / path)
            # Blank old timings to ensure the refresh really derives the routes.
            (stage / ROUTES).write_text(
                '{"type":"FeatureCollection","name":"demo_travel_routes","features":[]}'
            )
            command = [sys.executable, "-B", "scripts/build_nearest_travel.py"]
            subprocess.run(command, cwd=stage, check=True)
            web = json.loads(
                (stage / ASSET).read_text().split("=", 1)[1].strip().rstrip(";")
            )
            rows = json.loads((stage / ROUTES).read_text())
            self.assertEqual(web["travel"]["routes"], rows)
            self.assertTrue(
                all(f["properties"]["segmentMinutes"] for f in rows["features"])
            )
            self.assertTrue(
                any(f["properties"].get("sailing") for f in rows["features"])
            )
            for path in OUTPUTS:
                self.assertEqual(
                    (stage / path).read_bytes(), (ROOT / path).read_bytes(), str(path)
                )
            subprocess.run(command, cwd=stage, check=True)


if __name__ == "__main__":
    unittest.main()
