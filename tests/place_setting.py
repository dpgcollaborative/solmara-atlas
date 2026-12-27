"""Check the physical setting separately from the livelihood classification."""

import csv
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import place_setting as site  # noqa: E402


class PlaceSetting(unittest.TestCase):
    def test_screen_needs_three_steep_complete_measurements(self):
        grades = np.array([[26, 26, 26], [31, 25, 30], [30, np.nan, 31], [5, 6, 7]])
        review, unknown = site.screen(grades)
        np.testing.assert_array_equal(review, [True, False, False, False])
        np.testing.assert_array_equal(unknown, [False, False, True, False])

    def test_percentiles_are_resident_weighted_observed_levels(self):
        self.assertEqual(site.levels([7, 4, 1], [1, 8, 1]), (1, 4, 4))
        with self.assertRaisesRegex(ValueError, "Missing occupied building elevation"):
            site.levels([7, None], [1, 1])

    def test_full_register_and_export(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
            path = Path(directory) / "review.csv"
            places = site.settings(review_path=path)
            with path.open(newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
        with (ROOT / "data/current/current_places.csv").open(encoding="utf-8") as file:
            residents = {
                row["id"]: int(row["residents"]) for row in csv.DictReader(file)
            }
        self.assertEqual(places.keys(), residents.keys())
        for key, p in places.items():
            self.assertLessEqual(p["home_p10_m"], p["home_p50_m"])
            self.assertLessEqual(p["home_p50_m"], p["home_p90_m"])
            self.assertTrue(0 <= p["centre_grade_pct"] < 12)
            self.assertTrue(p["sea_m"] > 0 and p["river_m"] > 0)
            self.assertLessEqual(
                p["terrain_review_people"] + p["terrain_unknown_people"], residents[key]
            )
        # Marindi is closer to Lake Indara than to the ocean.
        m = places["ST-0516"]
        self.assertAlmostEqual(m["sea_m"], 4928.421, delta=0.01)
        self.assertAlmostEqual(m["river_m"], 242.636, delta=0.01)
        self.assertAlmostEqual(m["centre_grade_pct"], 0.9687, delta=0.001)
        self.assertEqual([m[f"home_p{q}_m"] for q in (10, 50, 90)], [14.6, 26.4, 85.0])
        self.assertEqual(places["ST-0208"]["terrain_unknown_people"], 1544)
        self.assertEqual(
            sum(p["terrain_unknown_people"] for p in places.values()), 36411
        )
        self.assertEqual(sum(p["terrain_review_people"] for p in places.values()), 129)
        self.assertEqual(len(rows), 26)
        self.assertEqual(len({row["building_id"] for row in rows}), 26)
        self.assertEqual(sum(int(row["residents"]) for row in rows), 129)
        alvindi = next(row for row in rows if row["door_id"] == "D-040303-01-04743")
        self.assertEqual(alvindi["place_id"], "LC-040303-01")
        for span, expected in zip((10, 20, 30), (32.29, 31.66, 25.24), strict=True):
            self.assertAlmostEqual(
                float(alvindi[f"grade_{span}m_pct"]), expected, delta=0.01
            )


if __name__ == "__main__":
    unittest.main()
