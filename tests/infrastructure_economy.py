"""Can the evidence support the demo without reassigning a household a job?"""

import sys
import unittest
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import infrastructure_economy as ie
import population_households as ph


class Geography(unittest.TestCase):
    def test_elevation(self):
        # Exclude ocean and any grade whose stencil extends offshore.
        h = np.arange(9 * 9, dtype=float).reshape(9, 9)
        h[4, 6] = np.nan
        grade = ie.gradient(h)
        self.assertTrue(np.isnan(grade[4, 6]))
        self.assertTrue(np.isnan(grade[3, 6]))
        self.assertAlmostEqual(float(grade[3, 3]), np.hypot(1, 9))
        self.assertTrue(np.isnan(grade[0, 1]))

    def test_boundary(self):
        row = dict(
            place_id="example",
            zone="coastal-fishing",
            sea_m=2001,
            place_type="village",
            elevation_m=0,
            urban_rainy_min=45,
            urban_dry_min=40,
            farm_m=5000,
        )
        self.assertEqual(ie.classify(row), "inland")
        self.assertEqual(ie.classify(row, coast=3000), "shore")
        self.assertEqual(ie.classify(dict(row, zone="peri-urban")), "fringe")


class Profiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = {
            r["place_id"]: r
            for r in ph.read_csv(ph.ROOT / "data/population/places.csv")
        }
        cls.places = {r["place_id"]: r for r in ph.read_csv(OUT / "economy/places.csv")}
        cls.profiles = {
            r["profile"]: r for r in ph.read_csv(OUT / "economy/profiles.csv")
        }

    def test_every_settlement(self):
        self.assertEqual(len(self.places), 415)
        self.assertEqual(self.base.keys(), self.places.keys())
        self.assertGreaterEqual(len(self.profiles), 15)
        self.assertEqual(
            sum(int(r["residents"]) for r in self.profiles.values()), 1318200
        )
        for pid, r in self.places.items():
            for key in (
                "zone",
                "name",
                "district_code",
                "commune_code",
                "residents",
                "households",
            ):
                self.assertEqual(r[key], self.base[pid][key])
            self.assertIn(r["profile"], self.profiles)
            self.assertTrue(r["market_id"] and r["wet_market_id"])
            self.assertGreater(int(r["terrain_cells"]), 0)
            self.assertLessEqual(int(r["slope_cells"]), int(r["terrain_cells"]))
            if r["district_code"] != "XS-0202":
                self.assertEqual(r["field_scope"], "outside")
            if r["zone"] == "coastal-fishing" and float(r["sea_m"]) > 2000:
                self.assertNotEqual(r["profile"], "shore")
        self.assertEqual(
            {r["profile"] for r in self.places.values()}, self.profiles.keys()
        )

    def test_examples(self):
        checks = {
            "ST-0325": "beans",
            "ST-0014": "packing",
            "ST-0271": "landing",
            "ST-0516": "hall",
            "ST-0692": "vegetables",
            "ST-0012": "port",
            "ST-0649": "capital",
            "ST-0739": "island",
            "ST-0904": "trail",
        }
        for k, v in checks.items():
            self.assertEqual(self.places[k]["profile"], v)
        self.assertIn("L-008", self.places["ST-0271"]["receipts"])
        self.assertEqual(self.places["ST-0325"]["field_scope"], "outside")
        self.assertEqual(self.places["ST-0325"]["market_id"], "I1-MK-ST-0325")
        self.assertIn("MK-001", self.places["ST-0516"]["anchors"])

    def test_profiles_and_industries(self):
        mix = defaultdict(set)
        for r in ph.read_csv(OUT / "economy/activities.csv"):
            self.assertIn(r["place_id"], self.places)
            mix[r["place_id"]].add(r["activity"])
            if r["flow"] in {"transfer", "food"}:
                self.assertFalse(r["isic4_division"])
            self.assertIn(r["evidence"], {"example", "candidate"})
        self.assertEqual(mix.keys(), self.places.keys())
        self.assertGreaterEqual(min(map(len, mix.values())), 3)
        self.assertIn("own_fish", mix["ST-0271"])
        self.assertIn("fish_sale", mix["ST-0271"])
        self.assertNotIn("fish_sale", mix["LC-040103-06"])

    def test_separate_roles_from_new_pharmacy_and_facilities(self):
        rows = {
            (r["place_id"], r["activity"]): r
            for r in ph.read_csv(OUT / "economy/activities.csv")
        }
        self.assertEqual(rows["ST-0238", "pharmacy"]["evidence"], "candidate")
        wage = rows["ST-0238", "pharmacist"]
        self.assertEqual((wage["source_ids"], wage["isic4_division"]), ("L-016", ""))
        self.assertEqual(rows["ST-0238", "director"]["source_ids"], "L-015")
        for row in rows.values():
            if row["source_ids"].startswith(("AG-", "TR-")):
                self.assertEqual(row["evidence_scope"], "facility only")
            if row["evidence"] == "candidate":
                self.assertFalse(row["source_ids"])

    def test_seasons_and_sensitivity(self):
        cells = Counter()
        for r in ph.read_csv(OUT / "economy/seasonality.csv"):
            cells[r["place_id"], r["case"]] += 1
            self.assertEqual(
                r["road_season"],
                "rainy" if int(r["month"]) in (11, 12, 1, 2, 3, 4) else "dry",
            )
            self.assertGreater(float(r["rain_mm"]), 0)
        self.assertEqual(len(cells), 415 * 9)
        self.assertEqual(set(cells.values()), {12})
        variations = set()
        for r in ph.read_csv(OUT / "economy/sensitivity.csv"):
            if int(r["changes"]):
                variations.add(r["factor"])
        self.assertGreaterEqual(len(variations), 3)


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
