"""Count the surviving P2 health inventory by opening year."""

import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history_network as network  # noqa: E402
from infrastructure_history_model import inputs, read  # noqa: E402


class Network(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, _ = inputs(ROOT / "data")
        cls.ref = ROOT / "data" / "reconciled"

    def test_opening_year_is_not_an_exact_date(self):
        sites, years = network.inventory(self.ref, self.sites)
        self.assertEqual(len(sites), 261)
        self.assertEqual(len(set(x["site_id"] for x in sites)), 261)
        self.assertEqual([y["year"] for y in years], list(range(1965, 2026)))
        self.assertEqual(sum(r["opened"] for r in years), 261)
        self.assertEqual(years[-1]["opened_by_year_end"], 261)
        self.assertEqual(
            [years[-1][k] for k in ("hospitals", "centres", "stations")], [14, 102, 145]
        )
        self.assertEqual(
            {x["opening_year"] for x in sites if x["site_id"] == "HF-012"}, {"2019"}
        )
        self.assertNotIn("HC-003", {x["site_id"] for x in sites})
        self.assertEqual(Counter(x["position"] for x in sites)["entrance"], 15)
        self.assertEqual(
            Counter(x["opening_year"] for x in sites),
            Counter(
                x["openingYear"]
                for x in read(self.ref / "registers/health/facilities.csv")
            ),
        )
        for i, year in enumerate(years):
            self.assertEqual(
                year["opened_by_year_end"], sum(y["opened"] for y in years[: i + 1])
            )

    def test_link_drift(self):
        for edit in [dict(opening_year="2020"), dict(place_id="ST-0516")]:
            modified = self.sites | {"HF-012": self.sites["HF-012"] | edit}
            with self.assertRaisesRegex(ValueError, "HF-012"):
                network.inventory(self.ref, modified)

    def test_g2_boundaries_and_display_points(self):
        doors = network.premises(self.ref.parent / "reference", self.sites)
        buildings = network.buildings(doors, self.sites)
        self.assertEqual(len(buildings), 69)
        self.assertEqual(len({r["host_building_id"] for r in buildings}), 69)
        self.assertEqual(sum(r["entrances"] for r in buildings), 71)
        self.assertEqual(sum(r["site_count"] for r in buildings), 70)
        school = next(r for r in buildings if r["site_ids"] == "SC-006")
        self.assertEqual(
            (school["entrances"], school["marker_door_id"]), (2, "D-0271-07654")
        )
        hall = next(r for r in buildings if r["site_ids"] == "AT-002|MK-001")
        self.assertEqual(
            (hall["built_year"], hall["marker_door_id"]), (2020, "D-0516-10948")
        )
        self.assertEqual(sum(r["category"] == "predates" for r in buildings), 8)
        self.assertEqual(sum(r["category"] == "linked" for r in buildings), 7)
        self.assertEqual(sum(r["category"] == "other" for r in buildings), 54)
        districts = network.districts(self.ref)
        self.assertEqual(len(districts), 12)
        self.assertEqual(
            {d["code"] for d in districts},
            {s["district_code"] for s in self.sites.values()},
        )
        self.assertTrue(
            all(
                d["path"].startswith("M") and d["path"].endswith("Z") for d in districts
            )
        )
        self.assertTrue(
            all(0 <= p <= 1000 for s in self.sites.values() for p in network.point(s))
        )
        p = self.sites["PS-004"]
        self.assertEqual(
            network.point(p), network.xy(float(p["door_lon"]), float(p["door_lat"]))
        )
        self.assertNotEqual(
            network.point(self.sites["HF-169"]), network.point(self.sites["HC-001"])
        )


if __name__ == "__main__":
    unittest.main()
