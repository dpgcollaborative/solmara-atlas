"""Freeze the dry G2 settlement-to-settlement comparison for both R1 seasons."""

import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from journey_cost_survey import _nearest, pairs  # noqa: E402
from service_journey_regional import paths  # noqa: E402


class HealthSurvey(unittest.TestCase):
    def test_all_anchors_against_reverse_trips_from_country_centres(self):
        raw = (ROOT / "data/regional-access/journeys.js").read_text()
        network = json.loads(
            raw.strip().removeprefix("const study=").removesuffix(";")
        )["network"]
        with (ROOT / "data/country/services.csv").open(newline="") as file:
            clinics = {
                row["id"]: row["settlementId"]
                for row in csv.DictReader(file)
                if row["kind"] == "health-centre"
            }
        # The G2 public graph is undirected. Reverse sums can differ by roundoff.
        self.assertEqual(len(clinics), 7)
        reverse = {
            site: paths(network, place, "mixed", "dry")
            for site, place in clinics.items()
        }
        rows = pairs(ROOT)
        self.assertEqual(len(rows), 415)
        self.assertEqual([r["place"] for r in rows], sorted(network["places"]))
        for row in rows:
            self.assertEqual(set(row), {"place", "site", "seconds"})
            place = row["place"]
            seconds, chosen = min(
                (trips[place]["seconds"], site)
                for site, trips in reverse.items()
                if place in trips
            )
            self.assertEqual(row["site"], chosen, place)
            self.assertAlmostEqual(row["seconds"], seconds, delta=1e-8, msg=place)
        self.assertEqual(
            {r["site"]: r["place"] for r in rows if r["seconds"] == 0}, clinics
        )

    def test_exact_ties_use_site_id_and_no_rounding(self):
        clinics = {"HF-013": "A", "HC-001": "B", "HC-002": "C"}
        trips = {"A": {"seconds": 1.125}, "B": {"seconds": 1.125}}
        self.assertEqual(
            _nearest("X", trips, clinics),
            {"place": "X", "site": "HC-001", "seconds": 1.125},
        )
        trips["A"]["seconds"] = 1.1249999
        self.assertEqual(_nearest("X", trips, clinics)["site"], "HF-013")
        with self.assertRaisesRegex(ValueError, "X"):
            _nearest("X", {}, clinics)


if __name__ == "__main__":
    unittest.main()
