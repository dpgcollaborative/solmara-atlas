"""Check the portable grid exporter in isolation and against the place tables."""

import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from osgeo import gdal, osr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import climate_grid as grid  # noqa: E402

gdal.UseExceptions()
CASE = "ssp245_2040"
GT = (79, 0.001, 0, -10, 0, -0.001)


def rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


class Export(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.output = self.folder / "result.tif"
        models = ["a", "b", "c"]
        info = dict(
            edition="climate-1",
            models=models,
            reference="1995-2014",
            member="r1i1p1f1",
            cases={"baseline": {}, CASE: {}},
        )
        (self.folder / "summary.json").write_text(json.dumps(info))
        self.history = self.folder / "national_history.csv"
        self.changes = self.folder / "model_changes.csv"
        with self.history.open("w", newline="") as file:
            table = csv.writer(file)
            table.writerow(["year", "month", "temp_c", "rain_mm"])
            for year in range(1994, 2016):
                for month in range(1, 13):
                    jan = 100 if 1995 <= year <= 2014 else 500
                    table.writerow([year, month, 20, jan if month == 1 else 10])
        with self.changes.open("w", newline="") as file:
            table = csv.writer(file)
            table.writerow(["case", "model", "month", "temp_delta_c", "rain_factor"])
            for month in range(12, 0, -1):
                # Season ratios of 2 and 0.5 reverse between models a and b.
                table.writerow([CASE, "b", month, 1, 0.5 if 5 <= month <= 10 else 2])
                table.writerow([CASE, "c", month, 2, 1])
                table.writerow(
                    [
                        CASE,
                        "a",
                        month,
                        10 if month == 2 else 0,
                        {1: 0.25, 6: 7}.get(month, 1),
                    ]
                )
        self.raster("rain_mm", [100, 200, 100])
        self.raster("dry_mm", [50, 40, 80])
        self.raster("temp_c", [20, 21, 22])

    def raster(self, measure, pixels, unit="", transform=GT, kind=gdal.GDT_Float32):
        path = self.folder / f"baseline_{measure}.tif"
        with gdal.GetDriverByName("GTiff").Create(str(path), 4, 1, 1, kind) as ds:
            ref = osr.SpatialReference()
            ref.ImportFromEPSG(4326)
            ds.SetSpatialRef(ref)
            ds.SetGeoTransform(transform)
            band = ds.GetRasterBand(1)
            band.SetNoDataValue(-9999)
            band.SetUnitType(unit)
            band.WriteArray(np.array([[*pixels, -9999]]))

    def check_grid(self, measure, expected, **options):
        dest = self.folder / f"{measure}-{options.get('stat', 'single')}.tif"
        grid.build(self.folder, CASE, measure, dest, **options)
        with gdal.Open(str(dest)) as ds:
            self.assertEqual(ds.GetGeoTransform(), GT)
            self.assertEqual(ds.GetSpatialRef().GetAuthorityCode(None), "4326")
            self.assertEqual(ds.GetMetadataItem("case"), CASE)
            self.assertEqual(ds.GetMetadataItem("measure"), measure)
            self.assertEqual(ds.GetMetadataItem("reference"), "1995-2014")
            label = options.get("model", options.get("stat", "median"))
            self.assertEqual(ds.GetMetadataItem("selection"), label)
            band = ds.GetRasterBand(1)
            self.assertEqual(
                band.GetUnitType(), "degC" if measure == "temp_c" else "mm"
            )
            self.assertEqual(band.GetNoDataValue(), -9999)
            np.testing.assert_allclose(
                ds.ReadAsArray()[0], [*expected, -9999], atol=0.00001
            )

    def test_paired_model_ranks_change_by_pixel(self):
        self.check_grid("dry_mm", [50, 40, 80])
        self.check_grid("wet_mm", [50, 160, 20])
        self.check_grid("rain_mm", [125, 200, 100])
        self.check_grid("rain_mm", [105, 168, 84], stat="p10")
        self.check_grid("rain_mm", [125, 312, 156], stat="p90")

    def test_model_and_february(self):
        self.check_grid("rain_mm", [125, 160, 170], model="a")
        self.check_grid(
            "temp_c", np.array([20, 21, 22]) + 10 * 28.25 / 365.25, model="a"
        )

    def test_integer_storage_preserves_fractional_warming(self):
        self.raster("temp_c", [20, 21, 22], "degC", kind=gdal.GDT_Int16)
        self.check_grid(
            "temp_c", np.array([20, 21, 22]) + 10 * 28.25 / 365.25, model="a"
        )

    def test_reject_kelvin(self):
        self.raster("temp_c", [290, 291, 292], "K")
        with self.assertRaisesRegex(ValueError, "degC"):
            grid.build(self.folder, CASE, "temp_c", self.output)
        self.assertFalse(self.output.exists())

    def test_out_of_range_model(self):
        self.changes.write_text(
            self.changes.read_text().replace(",a,1,0,0.25", ",a,1,0,1e100")
        )
        with self.assertRaisesRegex(ValueError, "range"):
            grid.build(self.folder, CASE, "rain_mm", self.output, model="a")
        self.assertFalse(self.output.exists())

    def test_portable_cli_and_no_overwrite(self):
        script = self.folder / "climate_grid.py"
        shutil.copyfile(ROOT / "scripts/climate_grid.py", script)
        cmd = [
            sys.executable,
            "-B",
            str(script),
            ".",
            CASE,
            "rain_mm",
            "result.tif",
            "--model",
            "b",
        ]
        result = subprocess.run(cmd, cwd=self.folder, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        with gdal.Open(str(self.output)) as ds:
            np.testing.assert_equal(ds.ReadAsArray()[0], [125, 340, 80, -9999])
            self.assertEqual(ds.GetMetadataItem("member"), "r1i1p1f1")
        original = self.output.read_bytes()
        result = subprocess.run(cmd, cwd=self.folder, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exist", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.output.read_bytes(), original)

    def test_selections(self):
        for case, options in [
            ("baseline", {}),
            ("missing", {}),
            (CASE, {"model": "bad"}),
            (CASE, {"stat": "p80"}),
            (CASE, {"stat": "median", "model": "a"}),
        ]:
            with self.assertRaises(ValueError):
                grid.build(self.folder, case, "rain_mm", self.output, **options)
        self.assertFalse(self.output.exists())

    def test_missing_duplicate_or_invalid_records(self):
        for path, before, after in [
            (self.history, "1996,1,20,100", "1996,2,20,100"),
            (self.history, "1996,1,20,100\n", ""),
            (self.changes, "rain_factor", "rain_percent"),
            (self.changes, ",a,1,0,0.25", ",a,2,0,0.25"),
            (self.changes, ",a,1,0,0.25", ",a,1,0,nan"),
            (self.changes, ",a,1,0,0.25", ",a,1,0,-1"),
            (self.changes, f"{CASE},a,1,0,0.25\n", ""),
        ]:
            text = path.read_text()
            self.assertIn(before, text)
            path.write_text(text.replace(before, after))
            with self.subTest(after=after), self.assertRaises(ValueError):
                grid.build(self.folder, CASE, "rain_mm", self.output)
            path.write_text(text)
            self.assertFalse(self.output.exists())

    def test_invalid_baselines(self):
        for pixels, unit, transform in [
            ([100, 200, 100], "cm", GT),
            ([100, 200, 100], "mm", (78, *GT[1:])),
            ([100, 200, -9999], "mm", GT),
            ([100, 200, 25], "mm", GT),
            ([100, 200, np.nan], "mm", GT),
        ]:
            self.raster("rain_mm", pixels, unit, transform)
            with (
                self.subTest(pixels=pixels, unit=unit, transform=transform),
                self.assertRaises(ValueError),
            ):
                grid.build(self.folder, CASE, "rain_mm", self.output)
            self.assertFalse(self.output.exists())


class Atlas(unittest.TestCase):
    def test_all_future_place_values(self):
        places = rows(FOLDER / "places.csv")
        self.assertEqual(len(places), 415)
        annual = {(r["case"], r["place_id"]): r for r in rows(FOLDER / "annual.csv")}
        cases = sorted({case for case, _ in annual} - {"baseline"})
        self.assertEqual(len(cases), 8)
        with gdal.Open(str(FOLDER / "baseline_rain_mm.tif")) as src:
            x, dx, _, y, _, dy = src.GetGeoTransform()
            mask = src.ReadAsArray() == -9999
        cc = [round((float(p["longitude"]) - x) / dx - 0.5) for p in places]
        rr = [round((float(p["latitude"]) - y) / dy - 0.5) for p in places]
        for case in cases:
            for measure in ("rain_mm", "dry_mm", "wet_mm", "temp_c"):
                for stat, suffix in (("p10", "_p10"), ("median", ""), ("p90", "_p90")):
                    with (
                        self.subTest(case=case, measure=measure, stat=stat),
                        tempfile.TemporaryDirectory() as work,
                    ):
                        dest = Path(work) / "projection.tif"
                        grid.build(FOLDER, case, measure, dest, stat=stat)
                        with gdal.Open(str(dest)) as ds:
                            field = ds.ReadAsArray()
                        np.testing.assert_array_equal(field == -9999, mask)
                        target = [
                            float(annual[case, p["place_id"]][measure + suffix])
                            for p in places
                        ]
                        # CSV rounds to 0.001 and the two rasters round to float32.
                        np.testing.assert_allclose(
                            field[rr, cc], target, rtol=0, atol=0.001
                        )


if __name__ == "__main__":
    FOLDER = (
        Path(sys.argv.pop(1))
        if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
        else ROOT / "data/climate"
    )
    unittest.main()
