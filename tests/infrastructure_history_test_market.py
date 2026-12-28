"""Check the two entrances at Marindi Market Hall against the sealed editions."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from infrastructure_history_market import build  # noqa: E402
from infrastructure_history_model import DAY, inputs, validate, visible  # noqa: E402
from infrastructure_history_network import premises  # noqa: E402


class Market(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, cls.sources = inputs(ROOT / "data")
        cls.rows = build(cls.sites, cls.sources)
        validate(cls.rows, cls.sites, cls.sources)

    def view(self, on, known=DAY):
        return {
            (r["site"], r["aspect"]): r["value"] for r in visible(self.rows, on, known)
        }

    def test_one_roof_two_entrances_and_a_later_installation(self):
        doors = {
            r["site_id"]: r
            for r in premises(ROOT / "data/reference", self.sites)
            if r["site_id"] in {"MK-001", "AT-002"}
        }
        hall, atm = doors["MK-001"], doors["AT-002"]
        self.assertEqual(hall["built_year"], 2020)
        self.assertEqual(hall["host_building_id"], atm["host_building_id"])
        self.assertNotEqual(hall["door_id"], atm["door_id"])
        self.assertEqual((hall["entrance"], atm["entrance"]), ("main", "atm"))
        self.assertFalse(self.view("2020-12-31"))
        installed = next(r for r in self.rows if r["aspect"] == "installation")
        self.assertEqual(installed["site"], "AT-002")
        self.assertEqual(installed["kind"], "event")
        self.assertEqual(installed["basis"], "assumption")
        self.assertGreater(int(installed["start"][:4]), hall["built_year"])
        self.assertEqual({r["case"] for r in self.rows}, {"marindi"})

    def test_layout_and_opening_snapshot(self):
        stalls = "MK-001", "stalls"
        self.assertEqual(self.view("2022-01-01")[stalls], "36")
        self.assertEqual(self.view("2025-08-28")[stalls], "48")
        self.assertEqual(
            self.view(DAY),
            {stalls: "48", ("AT-002", "requires"): "power|bank_link|card"},
        )
        self.assertTrue(
            all(r["basis"] == "snapshot" for r in visible(self.rows, DAY, DAY))
        )
        for site, days, opens, closes in (
            ("MK-001", "123456", "06:30", "17:00"),
            ("AT-002", "1234567", "06:00", "22:00"),
        ):
            row = self.sites[site]
            self.assertEqual(
                (row["days"], row["opens"], row["closes"]), (days, opens, closes)
            )

    def test_a_clear_path_does_not_establish_a_bank_connection(self):
        day = self.view("2025-08-28")
        self.assertEqual(day["MK-001", "south_entrance"], "closed")
        self.assertEqual(day["AT-002", "east_approach"], "clear")
        self.assertEqual(day["AT-002", "bank_link_test"], "failed")
        self.assertEqual(self.view("2025-08-29")["AT-002", "bank_link_test"], "passed")
        self.assertFalse(any(site == "AT-002" for site, _ in self.view("2025-08-30")))
        timeline = {s["date"] for s in self.sources.values()}
        self.assertFalse({r["start"] for r in self.rows} & timeline)

    def test_reopening_report_changes_august_in_hindsight(self):
        entrance = "MK-001", "south_entrance"
        self.assertEqual(self.view("2025-08-29")[entrance], "closed")
        self.assertEqual(self.view("2025-08-31", "2025-08-31")[entrance], "closed")
        self.assertEqual(self.view("2025-08-31", "2025-09-02")[entrance], "clear")
        self.assertNotIn(entrance, self.view("2025-09-30"))

    def test_reject_inconsistent_directory(self):
        for site, edit in (
            ("AT-002", {"door_id": self.sites["MK-001"]["door_id"]}),
            ("AT-002", {"host_building_id": "elsewhere"}),
            ("AT-002", {"requires": "power|card"}),
            ("MK-001", {"stalls": "49"}),
            ("MK-001", {"operator": "MCB"}),
        ):
            with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, site):
                build(self.sites | {site: self.sites[site] | edit}, self.sources)


if __name__ == "__main__":
    unittest.main()
