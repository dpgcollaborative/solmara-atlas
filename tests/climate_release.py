"""An extracted study must be coherent even after relocation."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from zipfile import ZipFile

import numpy as np
from osgeo import gdal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import climate_atlas as delivery  # noqa: E402
import climate_model as model  # noqa: E402


class Archive(unittest.TestCase):
    def test_existing_destination(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            with self.assertRaises(FileExistsError):
                delivery.build(folder)

    def test_complete_relocated_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / "study folder"
            shutil.copytree(FOLDER, copy)
            count = delivery.verify(copy)
            self.assertGreaterEqual(count, 36)
            self.assertTrue((copy / "Climate.qgz").exists())
            self.assertTrue((copy / "Climate.html").exists())
            with ZipFile(copy / "Climate.qgz") as z:
                self.assertIsNone(z.testzip())
            for key in [
                "national.csv",
                "sources/past.json",
                "coast/threshold_100m.tif",
                "storms/hospital.csv",
            ]:
                p = copy / key
                body = p.read_bytes()
                p.write_bytes(body + b"!")
                with self.assertRaisesRegex(ValueError, "changed"):
                    delivery.verify(copy)
                p.write_bytes(body)
            self.assertEqual(delivery.verify(copy), count)

    def test_closeup_never_repeats_a_shared_home_cell(self):
        raw = (
            (FOLDER / "Climate.html")
            .read_text()
            .split('<script id="data" type="application/json">', 1)[1]
            .split("</script>", 1)[0]
        )
        cells = json.loads(raw)["home_cells"]
        self.assertEqual(len(cells), 25604)
        self.assertEqual(len({(i, j) for i, j, c in cells}), len(cells))
        self.assertEqual(sum(0 < c <= 5 for i, j, c in cells), 3887)

    def test_scenario_examples(self):
        data = json.loads((FOLDER / "catalog.json").read_text())
        self.assertEqual(data["parent"], "2026.7")
        self.assertEqual(data["edition"], "climate-1")
        self.assertEqual(len(data["grids"]), 4)
        src = model.csv_rows(FOLDER / "places.csv")
        locations = [(float(p["longitude"]), float(p["latitude"])) for p in src]
        answers = {
            (r["place_id"], r["case"]): r for r in model.csv_rows(FOLDER / "annual.csv")
        }
        for fn, details in data["grids"].items():
            with gdal.Open(str(FOLDER / fn)) as ds:
                a = ds.ReadAsArray()
                self.assertEqual(np.count_nonzero(a != -9999), 762649)
                values = model.storm.sample(a, ds.GetGeoTransform(), locations)
            expected = [
                float(answers[p["place_id"], details["case"]][details["variable"]])
                for p in src
            ]
            np.testing.assert_allclose(values, expected, rtol=0, atol=0.001)


if __name__ == "__main__":
    FOLDER = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else ROOT / "data/climate"
    unittest.main()
