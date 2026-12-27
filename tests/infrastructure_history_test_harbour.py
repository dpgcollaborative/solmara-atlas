"""Separate building dates, outage exposure, desk observations and sailings."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history_harbour as harbour  # noqa: E402
import infrastructure_history_months as months  # noqa: E402
import infrastructure_history_pyr as pyr  # noqa: E402
from infrastructure_history_model import DAY, inputs, validate, visible  # noqa: E402
from infrastructure_history_network import premises  # noqa: E402


class Harbour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, cls.anchors = inputs(ROOT / "data")
        cls.rows = harbour.build(cls.sites, cls.anchors)
        validate(cls.rows, cls.sites, cls.anchors)

    def view(self, day, known):
        return {
            (r["site"], r["aspect"]): r["value"] for r in visible(self.rows, day, known)
        }

    def test_buildings_do_not_date_services(self):
        years = {
            r["site_id"]: r["built_year"]
            for r in premises(ROOT / "data/reference", self.sites)
            if r["site_id"] in {"TR-001", "PS-004"}
        }
        self.assertEqual(years, {"TR-001": 1979, "PS-004": 2012})
        for r in self.rows:
            self.assertGreater(int(r["start"][:4]), years[r["site"]])
            self.assertRegex(r["key"], r"^HA-[0-9]{3}$")
            self.assertEqual(
                r["case"], "cyclone" if r["start"][:4] == "2025" else "pyr"
            )
            self.assertEqual(
                r["basis"], "snapshot" if r["start"] == DAY else "assumption"
            )

    def test_upgrade_and_p2_exposure_are_distinct_from_daily_operation(self):
        desk = ("PS-004", "power_loss")
        self.assertEqual(self.view("2022-10-28", "2022-10-28")[desk], "interrupted")
        self.assertEqual(self.view("2022-10-28", "2022-11-02")[desk], "backup")
        self.assertEqual(
            self.view(DAY, DAY),
            {
                desk: "backup",
                ("TR-001", "power_loss"): "interrupted",
            },
        )
        self.assertEqual(self.sites["TR-001"]["dependency_scope"], "place scenario")
        self.assertEqual(self.sites["PS-004"]["dependency_scope"], "facility")

    def test_terminal_enquiries_and_civil_check_do_not_establish_a_sailing(self):
        day = "2025-02-11"
        passenger = ("TR-001", "passenger_enquiries")
        self.assertNotIn(passenger, self.view(day, day))
        self.assertEqual(
            self.view(day, "2025-02-12"),
            {
                ("TR-001", "grid_supply"): "off",
                ("TR-001", "freight_intake"): "paused",
                passenger: "paper_only",
                ("PS-004", "power_loss"): "backup",
                ("PS-004", "backup_test"): "lamp_working",
            },
        )
        self.assertNotIn(passenger, self.view("2025-02-12", DAY))

    def test_late_freight_report_changes_february_only(self):
        reviewed = visible(self.rows, "2025-02-28", "2025-03-03")
        self.assertIn("HA-008", {r["key"] for r in reviewed})
        self.assertNotIn("still need", " ".join(r["summary"] for r in reviewed))
        self.assertEqual(
            self.view("2025-02-13", DAY)[("TR-001", "grid_supply")], "restored"
        )
        freight = [
            r for r in months.build(self.rows) if r["aspect"] == "freight_intake"
        ]
        self.assertEqual(
            [(r["month"], r["as_reported"], r["revised"]) for r in freight],
            [("2025-02", "paused", "resumed"), ("2025-03", "", "")],
        )
        self.assertEqual(
            self.view("2025-03-01", DAY), {("PS-004", "power_loss"): "backup"}
        )

    def test_separate_mainland_receipt_after_the_assumed_island_visit(self):
        visits = pyr.tables(self.sites, self.anchors)["pyr_visits"]
        (visit,) = (r for r in visits if r["site_id"] == "PS-008")
        (receipt,) = (r for r in self.rows if r["aspect"] == "pyr_return")
        self.assertLess(visit["effective"], receipt["start"])
        self.assertEqual(receipt["site"], "PS-004")
        self.assertEqual(receipt["value"], "packet_received")
        self.assertEqual(receipt["kind"], "event")
        self.assertEqual(receipt["start"], "2026-02-24")
        self.assertEqual(receipt["recorded"], "2026-02-25")

    def test_conflicting_inputs(self):
        for site, key, value in (
            ("PS-008", "link", "ID-003"),
            ("PS-004", "power_loss", "interrupted"),
            ("TR-001", "services", "Passenger tickets only"),
        ):
            sites = self.sites | {site: self.sites[site] | {key: value}}
            with self.assertRaisesRegex(ValueError, site):
                harbour.build(sites, self.anchors)


if __name__ == "__main__":
    unittest.main()
