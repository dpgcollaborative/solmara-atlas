"""Reference periods, matched model runs and the national geography."""

import csv
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import unittest
import tempfile

import numpy as np
from osgeo import ogr, gdal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import climate_model as m  # noqa: E402


def rows(path):
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


class Climate(unittest.TestCase):
    def test_calendar_and_calibration(self):
        weather, models, metadata = m.inputs()
        self.assertEqual(weather.shape, (44, 12, 2))
        np.testing.assert_allclose(
            weather[:30].mean(axis=0)[:, 1],
            [316, 237, 219, 165, 59, 40, 25, 35, 43, 73, 110, 234],
        )
        # NASA returns a daily rate in the monthly product. Count leap days,
        # ignore the annual month-13 entry and keep the original sequence.
        raw = json.loads((m.SOURCES / "power.json").read_text())["properties"][
            "parameter"
        ]
        self.assertAlmostEqual(
            weather[3, 1, 1] / weather[4, 1, 1],
            29 * raw["PRECTOTCORR"]["198402"] / (28 * raw["PRECTOTCORR"]["198502"]),
        )
        self.assertEqual(len(models), 8)
        self.assertTrue(all(v.shape == (16, 12, 2) for v in models.values()))
        self.assertEqual(len(metadata["models"]), 16)
        self.assertIn("access-cm2", metadata["models"])
        self.assertNotIn("gfdl-cm4", metadata["models"])
        self.assertTrue(all((v[:, :, 1] > 0).all() for v in models.values()))

    def test_missing_and_out_of_range(self):
        with self.assertRaises(ValueError):
            m.transfer(np.array([[23.0, 0.0]]), np.array([[24.0, 50.0]]))
        with self.assertRaises(ValueError):
            m.transfer(np.array([[23.0, 10.0]]), np.array([[24.0, -999.0]]))
        np.testing.assert_allclose(
            m.transfer(np.array([[28.0, 90.0]]), np.array([[29.2, 81.0]])), [[1.2, 0.9]]
        )

    def test_keep_months_paired_before_quantiles(self):
        data = np.zeros((3, 12, 2))
        data[:, :, 0] = 25
        data[0, 0, 1] = data[1, 5, 1] = data[2, 8, 1] = 100
        summary = m.metrics(data)
        np.testing.assert_allclose(summary[..., 1], [100] * 3)
        np.testing.assert_allclose(summary[..., 2], [0, 100, 100])
        np.testing.assert_allclose(summary[..., 0], [25] * 3)
        self.assertEqual(np.median(data[..., 1], axis=0).sum(), 0)

    def test_shared_baseline(self):
        weather, models, meta = m.inputs()
        source = json.loads((m.SOURCES / "past.json").read_text())["data"]
        target = json.loads((m.SOURCES / "future.json").read_text())["data"]
        for key in ["ssp126_2040", "ssp370_2080", "ssp585_2080"]:
            pathway, start = key.split("_")
            for i, model in enumerate(meta["models"]):
                for v in ("pr", "tas"):
                    a = source[v][model]["COM"]
                    b = target[v][start + "-" + str(int(start) + 19)][pathway][model][
                        "COM"
                    ]
                    for n in range(1, 13):
                        av = a[f"1995-{n:02}"]
                        bv = b[f"{start}-{n:02}"]
                        self.assertAlmostEqual(
                            models[key][i, n - 1, int(v == "pr")],
                            bv / av if v == "pr" else bv - av,
                        )

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            with self.assertRaises(FileExistsError):
                m.build(folder)


class Products(unittest.TestCase):
    def test_relations(self):
        f = FOLDER
        places = rows(f / "places.csv")
        keys = {p["place_id"] for p in places}
        self.assertEqual(len(keys), 415)
        self.assertEqual(sum(int(p["residents"]) for p in places), 1318200)
        self.assertEqual(sum(int(p["households"]) for p in places), 313233)
        self.assertEqual(len(set(p["commune_code"] for p in places)), 66)
        self.assertEqual(len(set(p["district_code"] for p in places)), 12)
        with (
            ogr.Open(str(f / "climate.gpkg")) as db,
            ogr.Open(str(ROOT / "data/current/solmara.gpkg")) as src,
        ):
            self.assertEqual(db.GetLayerByName("islands").GetFeatureCount(), 3)
            ref = {
                g["place_id"]: g.geometry().GetPoint_2D(0)
                for g in src.GetLayerByName("places")
            }
            self.assertEqual(
                ref,
                {
                    g["place_id"]: g.geometry().GetPoint_2D(0)
                    for g in db.GetLayerByName("places")
                },
            )
        self.assertEqual(sum(int(p["coast_1m"]) for p in places), 35083)
        self.assertEqual(sum(int(p["coast_samples_1m"]) for p in places), 30927)
        self.assertEqual(sum(int(p["terrain_review_people"]) for p in places), 129)
        self.assertEqual(len(rows(f / "terrain_review.csv")), 26)
        self.assertTrue(
            all(
                0
                <= float(p["home_p10_m"])
                <= float(p["home_p50_m"])
                <= float(p["home_p90_m"])
                for p in places
            )
        )
        self.assertEqual(sum(int(p["stranded_14"]) for p in places), 66466)
        named = {p["name"]: p for p in places}
        self.assertLess(
            float(named["Marindi"]["rain_mm"]), float(named["Navaro"]["rain_mm"])
        )
        self.assertLess(
            float(named["Orvan"]["temp_c"]), float(named["Marindi"]["temp_c"]) - 3
        )

    def test_site_descriptions_use_the_actual_approach(self):
        sites = {r["service_id"]: r for r in rows(FOLDER / "service_sites.csv")}
        self.assertEqual(len(sites), 70)
        for key in ("HF-011", "HF-012"):
            self.assertEqual(sites[key]["placement"], "near the landing trail")
            self.assertEqual(sites[key]["dry_vehicle"], "0")
            self.assertEqual(sites[key]["edge_classes"], "trail")
        self.assertEqual(sites["AG-003"]["dry_vehicle"], "0")
        self.assertEqual(sites["MK-001"]["dry_vehicle"], "1")
        self.assertEqual(sum(r["screened_1m"] == "1" for r in sites.values()), 2)

    def test_population_grid_and_home_climate(self):
        # Recombine the released grids using the place/cell counts. A coastal
        # cell can serve several places, so it gets only one polygon and total.
        cells = rows(FOLDER / "coast/home_cells.csv")
        keys = {(int(c["row"]), int(c["col"])) for c in cells}
        self.assertEqual(len(keys), 25604)
        with ogr.Open(str(FOLDER / "climate.gpkg")) as db:
            grid = db.GetLayerByName("home_grid")
            self.assertIsNotNone(grid)
            self.assertEqual(grid.GetFeatureCount(), len(keys))
            sums = Counter()
            for c in cells:
                sums[(int(c["row"]), int(c["col"]))] += int(c["residents"])
            for feature in grid:
                self.assertEqual(
                    sums.pop((feature["row"], feature["col"])), feature["residents"]
                )
            self.assertFalse(sums)
            self.assertEqual(
                db.GetLayerByName("residential").GetFeatureCount(), 416 * 9
            )
        lookup = {
            (r["area_id"], r["case"]): r for r in rows(FOLDER / "residential.csv")
        }
        for fn, key, field in [
            ("baseline_rain_mm", "baseline", "rain_mm"),
            ("projections/ssp245_2040_dry_mm", "ssp245_2040", "dry_mm"),
            ("projections/ssp585_2080_temp_c", "ssp585_2080", "temp_c"),
        ]:
            with gdal.Open(str(FOLDER / (fn + ".tif"))) as src:
                values = src.ReadAsArray()
            totals, weights = Counter(), Counter()
            for c in cells:
                w = int(c["residents"])
                value = float(values[int(c["row"]), int(c["col"])])
                for name in (c["place_id"], "XS"):
                    totals[name] += value * w
                    weights[name] += w
            for name in totals:
                self.assertAlmostEqual(
                    float(lookup[name, key][field]),
                    totals[name] / weights[name],
                    delta=0.001,
                )
        self.assertLess(float(lookup["XS", "baseline"]["rain_mm"]), 2053.3)

    def test_weight_districts_before_computing_the_model_spread(self):
        # Paired monthly factors before any median. Averaging the published
        # place medians first differs by nearly a millimetre in Ovasse.
        site = {p["place_id"]: p["district_code"] for p in rows(FOLDER / "places.csv")}
        cells = rows(FOLDER / "coast/home_cells.csv")
        with gdal.Open(str(FOLDER / "baseline_dry_mm.tif")) as src:
            dry = src.ReadAsArray().astype(float)
        with gdal.Open(str(FOLDER / "baseline_rain_mm.tif")) as src:
            wet = src.ReadAsArray().astype(float) - dry
        monthly = (
            np.array(
                [
                    float(v["rain_mm"])
                    for v in rows(FOLDER / "national_history.csv")
                    if 1995 <= int(v["year"]) <= 2014
                ]
            )
            .reshape(20, 12)
            .mean(0)
        )
        dry_month = np.array([5 <= month <= 10 for month in range(1, 13)])
        fractions = np.stack(
            [monthly * mask / monthly[mask].sum() for mask in [dry_month, ~dry_month]]
        )
        data = rows(FOLDER / "model_changes.csv")
        factors = {
            key: np.array(
                [float(v["rain_factor"]) for v in data if v["case"] == key]
            ).reshape(16, 12)
            for key in {v["case"] for v in data}
        }
        aggregates = {}
        for c in cells:
            i, j, n = int(c["row"]), int(c["col"]), int(c["residents"])
            aggregate = aggregates.setdefault(site[c["place_id"]], np.zeros(3))
            aggregate += [n * dry[i, j], n * wet[i, j], n]
        for record in rows(FOLDER / "districts.csv"):
            key = record["case"]
            if key == "baseline":
                continue
            d, w, pop = aggregates[record["district_code"]]
            self.assertEqual(pop, int(record["residents"]))
            per_model = factors[key] @ (np.array([d, w]) @ fractions / pop)
            np.testing.assert_allclose(
                np.percentile(per_model, [10, 50, 90]),
                [float(record[f]) for f in ("rain_mm_p10", "rain_mm", "rain_mm_p90")],
                atol=0.001,
                rtol=0,
            )

    def test_study_inputs_stay_separate(self):
        analogue = rows(FOLDER / "comoros.csv")
        self.assertEqual(len(analogue), 88)
        b = {(r["case"], r["indicator"]): r for r in analogue}
        self.assertEqual(float(b["ssp370_2040", "tas"]["delta_median"]), 1.11)
        self.assertEqual(float(b["ssp370_2040", "pr"]["delta_median"]), 21.18)
        self.assertEqual(float(b["ssp245_2080", "prpercnt"]["delta_median"]), -4.68)
        self.assertTrue(all(r["country"] == "COM" for r in analogue))
        with ogr.Open(str(FOLDER / "climate.gpkg")) as db:
            for name, count in (
                ("annual", 3735),
                ("monthly", 44820),
                ("districts", 108),
                ("national", 9),
                ("model_changes", 1536),
            ):
                layer = db.GetLayerByName(name)
                self.assertEqual(layer.GetFeatureCount(), count)
                self.assertEqual(layer.GetGeomType(), ogr.wkbNone)
            result = db.ExecuteSQL(
                "SELECT count(*) FROM monthly a JOIN places p ON a.place_id=p.place_id"
            )
            self.assertEqual(result.GetNextFeature().GetField(0), 44820)
            db.ReleaseResultSet(result)
        series = {r["case"]: r for r in rows(FOLDER / "national.csv")}
        self.assertGreater(
            float(series["ssp245_2080"]["rain_mm"]),
            float(series["baseline"]["rain_mm"]),
        )
        self.assertLess(
            float(series["ssp245_2040"]["dry_mm"]), float(series["baseline"]["dry_mm"])
        )

    def test_rasters(self):
        z, gt, _ = m.storm.read(ROOT / "data/national/elevation_100m.tif")
        for key, lo, hi in [("temp_c", 4, 30), ("rain_mm", 400, 7100)]:
            v, t, _ = m.storm.read(FOLDER / f"baseline_{key}.tif")
            self.assertEqual(gt, t)
            np.testing.assert_array_equal(v == -9999, z == -9999)
            self.assertGreater(v[z > 0].min(), lo)
            self.assertLess(v[z > 0].max(), hi)
            with gdal.Open(str(FOLDER / f"baseline_{key}.tif")) as ds:
                self.assertEqual(ds.GetSpatialRef().GetAuthorityCode(None), "4326")
                self.assertEqual(ds.GetRasterBand(1).GetNoDataValue(), -9999)

    def test_regional_variability_and_national_balance(self):
        # The eastern lowlands and north-west must not be copies of one series.
        by_id = {}
        with gzip.open(FOLDER / "history.csv.gz", "rt") as fp:
            for r in csv.DictReader(fp):
                if (
                    r["place_id"] in {"ST-0649", "ST-0516", "ST-0739"}
                    and r["month"] == "1"
                ):
                    by_id.setdefault(r["place_id"], []).append(float(r["rain_mm"]))
        correlations = np.corrcoef(list(by_id.values()))[np.triu_indices(3, k=1)]
        self.assertTrue(np.all(correlations > 0.15))
        self.assertLess(float(correlations.min()), 0.98)
        national = rows(FOLDER / "national_history.csv")
        self.assertAlmostEqual(
            sum(float(r["rain_mm"]) for r in national[:360]) / 30, 2100, delta=0.003
        )
        self.assertEqual(len(national), 528)

    def test_annual_from_individual_members(self):
        import itertools

        changes = rows(FOLDER / "model_changes.csv")
        keys = sorted({r["case"] for r in changes})
        ids = [p["place_id"] for p in rows(FOLDER / "places.csv")]
        reference = np.array(
            [
                [float(r["temp_c"]), float(r["rain_mm"])]
                for r in rows(FOLDER / "monthly.csv")
                if r["case"] == "baseline"
            ]
        ).reshape(len(ids), 12, 2)
        results = rows(FOLDER / "annual.csv")
        for key in keys:
            delta = np.array(
                [
                    [float(r["temp_delta_c"]), float(r["rain_factor"])]
                    for r in changes
                    if r["case"] == key
                ]
            ).reshape(16, 12, 2)
            temp = reference[None, :, :, 0] + delta[:, None, :, 0]
            rain = reference[None, :, :, 1] * delta[:, None, :, 1]
            archives = np.stack(
                [
                    np.average(temp, axis=2, weights=m.DAYS),
                    rain.sum(axis=2),
                    rain[:, :, 4:10].sum(axis=2),
                    rain[:, :, :4].sum(axis=2) + rain[:, :, 10:].sum(axis=2),
                ],
                axis=0,
            )
            q = np.percentile(archives, [10, 50, 90], axis=1)
            values = [r for r in results if r["case"] == key]
            self.assertEqual([r["place_id"] for r in values], ids)
            for i, j in itertools.product(range(3), range(4)):
                column = m.MEASURES[j] + ("_p10", "", "_p90")[i]
                np.testing.assert_allclose(
                    q[i, j], [float(r[column]) for r in values], rtol=0, atol=0.015
                )

    def test_complete_replay_and_statistics(self):
        series = Counter()
        with gzip.open(FOLDER / "history.csv.gz", "rt") as fp:
            for r in csv.DictReader(fp):
                self.assertGreaterEqual(float(r["rain_mm"]), 0)
                series[r["place_id"]] += 1
        self.assertEqual(set(series.values()), {528})
        self.assertEqual(len(series), 415)
        annual = rows(FOLDER / "annual.csv")
        self.assertEqual(len(annual), 415 * 9)
        for r in annual:
            if r["case"] == "baseline":
                self.assertAlmostEqual(
                    float(r["wet_mm"]) + float(r["dry_mm"]),
                    float(r["rain_mm"]),
                    delta=0.002,
                )
            for name in ("rain_mm", "temp_c", "dry_mm"):
                self.assertLessEqual(float(r[name + "_p10"]), float(r[name]))
                self.assertGreaterEqual(float(r[name + "_p90"]), float(r[name]))
        self.assertEqual(len(rows(FOLDER / "monthly.csv")), 415 * 9 * 12)
        self.assertEqual(len(rows(FOLDER / "districts.csv")), 12 * 9)


if __name__ == "__main__":
    FOLDER = (
        Path(sys.argv.pop(1))
        if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
        else ROOT / "data/climate"
    )
    unittest.main()
