"""Compare the QGIS feature stream with the shipped Maps climate scenarios."""

from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import maps_qgis_climate as climate  # noqa: E402


class ClimateLayers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.centres = {
            p.stem: (280000 + i, 8800000 + i)
            for i, p in enumerate(sorted((ROOT / "maps/tiles").glob("*.js")))
            if p.stem.startswith(("LC-", "ST-"))
        }

    def test_incomplete_join(self):
        with self.assertRaisesRegex(ValueError, "history.*centres"):
            next(climate.features({}))

    def test_maps_features(self):
        counts = Counter()
        exposed = Counter()
        paused = Counter()
        sample = {}
        for table, row, geom in climate.features(self.centres):
            counts[table] += 1
            self.assertEqual(row["edition"], "2026.8-C3")
            self.assertEqual(geom["type"], "Point")
            if table == "storm_crossings":
                paused[row["policy"], row["increase_pct"]] += row["paused"]
                if row["crossing_id"] == "TC-TN--29417990_-21832013":
                    self.assertEqual(
                        tuple(geom["coordinates"]), (317199.24, 8871713.17)
                    )
                continue
            self.assertEqual(tuple(geom["coordinates"]), self.centres[row["place_id"]])
            if table == "climate_coast":
                exposed[row["level_cm"]] += row["residents"]
            if row["place_id"] == "LC-010101-01":
                sample.setdefault(table, []).append(row)
        self.assertEqual(
            counts,
            {
                "climate_history": 415 * 528,
                "climate_normals": 415 * 13,
                "climate_annual": 415 * 44,
                "climate_projection": 415 * 9,
                "climate_coast": 415 * 5,
                "climate_storm": 415 * 8,
                "storm_crossings": 171 * 8,
            },
        )
        self.assertEqual(
            exposed, {25: 2330, 50: 5990, 100: 32943, 200: 165587, 300: 233063}
        )
        history = sample["climate_history"]
        self.assertEqual(
            [r["month_start"] for r in history],
            [
                f"{year}-{month:02d}-01"
                for year in range(1981, 2025)
                for month in range(1, 13)
            ],
        )
        self.assertEqual(history[0]["rain_mm"], 100.867)
        self.assertAlmostEqual(history[0]["delta_rain_mm"], 100.867 - 286.312)
        normals = {r["month"]: r for r in sample["climate_normals"]}
        self.assertEqual(normals[1]["rain_mm"], 286.312)
        annual = sample["climate_annual"]
        self.assertAlmostEqual(annual[0]["rain_mm"], 1315.593)
        self.assertEqual(annual[0]["normal_temp_c"], normals[0]["temp_c"])
        days = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
        self.assertAlmostEqual(
            annual[-1]["temp_c"],
            sum(r["temp_c"] * n for r, n in zip(history[-12:], days)) / 366,
        )
        future = {r["scenario"]: r for r in sample["climate_projection"]}["ssp245_2040"]
        self.assertEqual(future["period"], "2040-2059")
        self.assertEqual(future["dry_mm_p90"], 195.699)
        self.assertAlmostEqual(future["delta_dry_mm"], 179.25 - 191.612)
        routes = {(r["policy"], r["increase_pct"]): r for r in sample["climate_storm"]}
        self.assertEqual(routes["combined", 14]["hospital_id"], "HF-002")
        self.assertIsNone(routes["expanded", 14]["minutes"])
        self.assertEqual(routes["expanded", 14]["newly_unreachable"], 1)
        self.assertAlmostEqual(routes["expanded", 14]["delta_runoff_mm"], 92.69 - 79.11)
        storm = climate.read_tile("storm")
        for policy in ("combined", "expanded"):
            for level, report in zip(storm["levels"], storm["national"][policy]):
                self.assertEqual(paused[policy, level], report["crossings"])


if __name__ == "__main__":
    unittest.main()
