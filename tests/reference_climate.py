"""Run with QGIS Python, optionally followed by the assembled G2 folder."""

from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from zipfile import ZipFile

import numpy as np
from osgeo import gdal, ogr
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reference_climate as study  # noqa: E402
from climate_model import csv_rows, read_json  # noqa: E402


class Locations(unittest.TestCase):
    def test_partial_sample_is_reported_as_missing(self):
        water = np.array([[0, 1], [2, -9999]])
        gt = (4, 1, 0, 7, 0, -1)
        places = {"A": dict(homes=[], residents=12, households=6)}
        rows = [
            ("A", 4, 2, 4.5, 6.5),
            ("A", 3, 1, 3.9, 6.5),
            ("A", 5, 3, 5.5, 5.5),
        ]
        study.samples(places, rows, gt, water)
        p = places["A"]
        self.assertEqual(p["homes"], [((0, 0), 4, 2)])
        self.assertEqual(
            (p["unknown_samples"], p["unknown_residents"], p["unknown_households"]),
            (2, 8, 4),
        )
        with self.assertRaisesRegex(ValueError, "weights"):
            study.samples(
                {"A": dict(homes=[], residents=13, households=6)}, rows, gt, water
            )

    def test_mixed_editions_and_resuming_an_existing_build_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "A4"):
            study.addresses(study.FIELD / "addresses/addresses.gpkg", "wrong")
        with self.assertRaises(FileExistsError):
            study.build(study.FIELD)


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = FOLDER / "climate"
        cls.payload = json.loads(
            (cls.out / "Climate.html")
            .read_text()
            .split('<script id="data" type="application/json">')[1]
            .split("</script>")[0]
        )

    def test_provenance_and_unchanged_weather(self):
        self.assertGreater(study.verify(FOLDER), 40)
        cat = read_json(self.out / "catalog.json")
        self.assertEqual(
            (cat["edition"], cat["parent"], cat["occupancy"], cat["site_revision"]),
            ("2026.8-C3", "2026.8-G2", "2026.8-A4", "2026.8-S1"),
        )
        self.assertEqual(self.payload["edition"], cat["edition"])
        for name in (
            "monthly.csv",
            "history.csv.gz",
            "storms/hospital.csv",
            "coast/threshold_100m.tif",
        ):
            self.assertEqual(
                (self.out / name).read_bytes(), (study.SOURCE / name).read_bytes()
            )
        for name in ("residential.csv", "districts.csv", "coast/home_cells.csv"):
            self.assertNotEqual(
                (self.out / name).read_bytes(), (study.SOURCE / name).read_bytes()
            )
        for name in cat["grids"]:
            with gdal.Open(str(self.out / name)) as grid:
                self.assertEqual(grid.GetMetadataItem("edition"), cat["edition"])

    def test_coastal_results_cover_each_person_once_in_all_outputs(self):
        coast = read_json(self.out / "coast/summary.json")
        self.assertEqual(
            [x["home_residents"] for x in coast["levels"]],
            [2330, 5990, 32943, 165587, 233063],
        )
        self.assertEqual(
            self.payload["coast"], {str(x["level_cm"]): x for x in coast["levels"]}
        )
        cells = csv_rows(self.out / "coast/home_cells.csv")
        with gdal.Open(str(self.out / "coast/threshold_100m.tif")) as src:
            codes = src.ReadAsArray()
        self.assertEqual(sum(int(c["occupied_doors"]) for c in cells), 251817)
        for cell in cells:
            self.assertEqual(
                int(cell["threshold_code"]), codes[int(cell["row"]), int(cell["col"])]
            )
        for n, level in enumerate(coast["levels"], 1):
            level_id = str(level["level_cm"])
            self.assertEqual(
                sum(
                    int(c["residents"])
                    for c in cells
                    if 0 < int(c["threshold_code"]) <= n
                ),
                level["home_residents"],
            )
            self.assertEqual(
                sum(p["coast"][level_id][0] for p in self.payload["places"].values()),
                level["home_residents"],
            )
        with closing(
            sqlite3.connect((self.out / "climate.gpkg").as_uri() + "?mode=ro", uri=True)
        ) as db:
            self.assertEqual(
                db.execute(
                    "SELECT SUM(residents),SUM(households),SUM(occupied_doors),COUNT(*) FROM home_grid"
                ).fetchone(),
                (1318200, 313233, 251817, len(self.payload["home_cells"])),
            )
            self.assertEqual(
                db.execute(
                    "SELECT SUM(coast_1m),SUM(coast_samples_1m) FROM places"
                ).fetchone(),
                (32943, coast["levels"][2]["screened_residents"]),
            )
            self.assertEqual(
                db.execute(
                    "SELECT COUNT(*),SUM(residents),COUNT(rear_m) FROM terrain_review WHERE site_revision='2026.8-S1'"
                ).fetchone(),
                (26, 129, 13),
            )
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM terrain_review WHERE platforms=2 AND internal_risers>0"
                ).fetchone(),
                (13,),
            )
        with ZipFile(self.out / "Climate.qgz") as archive:
            xml = archive.read(
                next(n for n in archive.namelist() if n.endswith(".qgs"))
            )
            self.assertIn(b"32,943 residents", xml)
            self.assertNotIn(b"35,083 residents", xml)

    def test_comparator_is_measured_from_the_staged_national_origins(self):
        # Independently count the +1 m comparator. The dry unreached class
        # is zero, while a non-land class is missing coverage.
        with gdal.Open(str(self.out / "coast/threshold_100m.tif")) as src:
            codes = src.ReadAsArray()
            inverse = gdal.InvGeoTransform(src.GetGeoTransform())
        transform = Transformer.from_crs(32744, 4326, always_xy=True)
        expected = {}
        with ogr.Open(str(FOLDER / "solmara.gpkg")) as db:
            for f in db.GetLayerByName("residential_points"):
                xy = transform.transform(*f.geometry().GetPoint_2D())
                j, i = np.floor(gdal.ApplyGeoTransform(inverse, *xy)).astype(int)
                inside = 0 <= i < codes.shape[0] and 0 <= j < codes.shape[1]
                code = codes[i, j] if inside else 255
                p = expected.setdefault(f["place_id"], [0, 0, 0])
                p[0] += 1
                if 1 <= code <= 3:
                    p[1] += f["residents"]
                if code > 5:
                    p[2] += f["residents"]
        rows = csv_rows(self.out / "coast/places.csv")
        self.assertEqual(
            expected,
            {
                r["place_id"]: [
                    int(r[k])
                    for k in ("samples", "screened_residents", "unknown_residents")
                ]
                for r in rows
                if r["level_cm"] == "100"
            },
        )
        for key, (_, people, missing) in expected.items():
            obs = self.payload["places"][key]["coast"]["100"]
            self.assertEqual((obs[5], obs[7]), (people, missing))

    def test_s1_approach_only_and_current_walk_references(self):
        self.assertTrue(
            "Low-ground estimate from covered samples"
            in (self.out / "Climate.html").read_text()
        )
        pads = {p["walk_id"]: p for p in csv_rows(self.out / "terrain_review.csv")}
        self.assertEqual(len(pads), 26)
        with gzip.open(FOLDER / "walks/effective.csv.gz", "rt", newline="") as src:
            for walk in csv.DictReader(src):
                if walk["source"] != "terrace":
                    continue
                p = pads.pop(walk["walk_id"])
                for k in ("place_id", "door_id", "residents", "steps"):
                    self.assertEqual(p[k], walk[k])
                self.assertFalse(
                    {"walk_grade_pct", "edge_id", "effective_m"} & p.keys()
                )
        self.assertFalse(pads)
        info = read_json(self.out / "summary.json")
        self.assertIn("walks/effective.csv.gz", info["terrain"]["interpretation"])
        for path in (
            "summary.json",
            "catalog.json",
            "coast/summary.json",
            "storms/summary.json",
            "climate_grid.py",
        ):
            self.assertNotIn("2026.8-A3", (self.out / path).read_text())
        self.assertNotIn(
            "2026.8-A3",
            (self.out / "Climate.html").read_text().split('<script id="data"')[0],
        )

    def test_home_weather_is_weighted_by_resident_before_model_summary(self):
        cells = csv_rows(self.out / "coast/home_cells.csv")
        loc = np.array([[int(r["row"]), int(r["col"])] for r in cells])
        weights = np.array([int(r["residents"]) for r in cells])
        rows = csv_rows(self.out / "residential.csv")
        self.assertEqual(len(rows), 416 * 9)
        for r in rows:
            area = r["area_id"]
            p = self.payload["all"] if area == "XS" else self.payload["places"][area]
            self.assertEqual(
                [float(r[k]) for k in ("temp_c", "rain_mm", "dry_mm", "wet_mm")],
                p["residential"][r["case"]],
            )
        for key in ("temp_c", "rain_mm", "dry_mm"):
            with gdal.Open(str(self.out / f"baseline_{key}.tif")) as src:
                at_home = np.average(src.ReadAsArray()[tuple(loc.T)], weights=weights)
            baseline = next(
                r for r in rows if r["area_id"] == "XS" and r["case"] == "baseline"
            )
            self.assertAlmostEqual(float(baseline[key]), at_home, delta=0.001)


if __name__ == "__main__":
    FOLDER = (
        Path(sys.argv.pop(1)).resolve()
        if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
        else None
    )
    unittest.main(defaultTest=("Locations", "Release") if FOLDER else "Locations")
