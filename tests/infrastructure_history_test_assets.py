"""Check physical classroom allocations and bounded equipment records."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history_assets as assets  # noqa: E402
from infrastructure_history_model import DAY, inputs, validate, visible  # noqa: E402


class Assets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, cls.anchors = inputs(ROOT / "data")
        cls.rows = assets.build(cls.sites, cls.anchors)
        validate(cls.rows, cls.sites, cls.anchors)
        cls.school = assets.tables(cls.sites, cls.anchors)["school_capacity"]

    def station(self, on, known=DAY):
        return {
            row["aspect"]: row["value"]
            for row in visible(self.rows, on, known)
            if row["site"] == "HF-012"
        }

    def test_cases_and_annual_capacity(self):
        for r in self.rows:
            self.assertEqual(r["case"], "marindi" if r["site"] == "SC-001" else "pyr")
        self.assertEqual(len(self.school), 24)
        years = range(2015, 2027)
        self.assertEqual(
            {(r["as_of"], r["site_id"]) for r in self.school},
            {(f"{y}-01-01", site) for y in years for site in ("SC-001", "SC-005")},
        )
        for row in self.school:
            self.assertEqual(row["basis"], "assumption")
            self.assertEqual(row["seats_per_room"], 30)
            self.assertEqual(
                row["primary_seats"] + row["lower_secondary_seats"],
                row["seats_per_shift"],
            )
            self.assertEqual(row["seats_per_shift"], row["classrooms"] * 30)
            if row["site_id"] == "SC-001":
                self.assertEqual(row["lower_secondary_seats"], 0)
                self.assertEqual(
                    row["primary_seats"], 180 if row["as_of"] < "2019" else 210
                )

    def test_reassignment_and_expansion_have_different_effects(self):
        pyr = {
            r["as_of"]: (r["primary_seats"], r["lower_secondary_seats"])
            for r in self.school
            if r["site_id"] == "SC-005"
        }
        self.assertEqual(pyr["2015-01-01"], (180, 60))
        self.assertEqual(pyr["2022-01-01"], (210, 60))
        self.assertEqual(pyr[DAY], (180, 90))

    def test_lamp_enters_the_may_record_in_june(self):
        self.assertNotIn("task_light", self.station("2025-05-29"))
        self.assertNotIn("task_light", self.station("2025-05-31", "2025-05-31"))
        self.assertEqual(
            self.station("2025-05-31", "2025-06-02")["task_light"], "working"
        )

    def test_station_roster_and_late_repair_record(self):
        self.assertFalse(self.station("2019-12-31"))
        self.assertEqual(self.station("2020-01-01")["nurses"], "1")
        self.assertEqual(self.station("2025-01-01")["nurses"], "2")
        self.assertEqual(self.station(DAY), {"nurses": self.sites["HF-012"]["nurses"]})
        self.assertEqual(self.station("2025-06-02")["task_light"], "working")
        self.assertEqual(self.station("2025-06-03")["task_light"], "out_of_service")
        self.assertEqual(
            self.station("2025-06-05", "2025-06-05")["task_light"], "out_of_service"
        )
        self.assertEqual(self.station("2025-06-05")["task_light"], "working")
        self.assertNotIn("task_light", self.station("2025-07-01"))

    def test_conflicting_inputs(self):
        for site, key, value in (
            ("HF-012", "nurses", "1"),
            ("SC-005", "services", "Primary classes"),
            ("SC-001", "service", "secondarySchools"),
        ):
            sites = self.sites | {site: self.sites[site] | {key: value}}
            with self.assertRaisesRegex(ValueError, site):
                assets.build(sites, self.anchors)


if __name__ == "__main__":
    unittest.main()
