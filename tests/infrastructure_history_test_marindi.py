"""Reconcile the fictional Marindi history with the P2 directory."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from infrastructure_history_marindi import build, tables  # noqa: E402
from infrastructure_history_model import inputs, validate, visible  # noqa: E402


class Marindi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, cls.anchors = inputs(ROOT / "data")
        cls.rows = build(cls.sites, cls.anchors)
        validate(cls.rows, cls.sites, cls.anchors)
        cls.capacity = tables(cls.sites, cls.anchors)["marindi_capacity"]

    def states(self, on, known="2026-01-01"):
        return {
            (row["site"], row["aspect"]): row["value"]
            for row in visible(self.rows, on, known)
        }

    def test_capacity_changes_balance_and_reach_the_snapshot(self):
        initial = {
            ("HF-002", "beds"): 87,
            ("HF-002", "appointment_slots"): 16,
            ("HC-001", "appointment_slots"): 12,
            ("PS-002", "appointment_slots"): 6,
        }
        self.assertEqual(len(self.capacity), 12 * len(initial))
        for pair, start in initial.items():
            site, aspect = pair
            series = [r for r in self.capacity if (r["site_id"], r["aspect"]) == pair]
            self.assertEqual(
                [r["as_of"] for r in series], [f"{y}-01-01" for y in range(2015, 2027)]
            )
            self.assertEqual(int(series[0]["value"]), start)
            self.assertEqual(series[0]["change_from_previous"], "")
            self.assertEqual(series[-1]["value"], self.sites[site][aspect])
            self.assertEqual(series[-1]["basis"], "snapshot")
            for row in series:
                if aspect == "appointment_slots":
                    self.assertIn("illustrative", row["unit"])
                else:
                    self.assertEqual(row["unit"], "beds")
            for prev, row in zip(series, series[1:]):
                self.assertEqual(row["known"], "2026-01-01")
                self.assertEqual(row["value"], self.states(row["as_of"])[pair])
                self.assertEqual(
                    int(row["change_from_previous"]),
                    int(row["value"]) - int(prev["value"]),
                )
                self.assertEqual(prev["basis"], "assumption")

    def test_intake_refit_does_not_change_beds_or_announce_recovery_early(self):
        slots = "HF-002", "appointment_slots"
        self.assertEqual(self.states("2025-08-03")[slots], "24")
        self.assertEqual(self.states("2025-08-04")[slots], "16")
        self.assertEqual(self.states("2025-08-04")["HF-002", "beds"], "115")
        self.assertEqual(self.states("2025-08-18", "2025-08-18")[slots], "16")
        self.assertEqual(self.states("2025-08-18", "2025-08-19")[slots], "24")

    def test_earlier_versions_of_the_counter_schedule(self):
        counter = "PS-002", "appointment_slots"
        # A late return first overstated the time reserved for appointments.
        for known, slots in (
            ("2024-01-01", "9"),
            ("2024-01-09", "15"),
            ("2024-01-16", "12"),
        ):
            self.assertEqual(self.states("2024-01-01", known)[counter], slots)
        self.assertEqual(self.states("2023-12-17")[counter], "9")
        self.assertEqual(self.states("2023-12-18")[counter], "12")
        annual = next(
            r
            for r in self.capacity
            if r["as_of"] == "2024-01-01" and r["site_id"] == "PS-002"
        )
        self.assertEqual(annual["recorded"], "2024-01-16")
        self.assertEqual(int(annual["change_from_previous"]), 3)

    def test_bank_service_start_and_school_meals(self):
        bank = "BK-001", "benefit_deposits"
        self.assertEqual(self.states("2024-09-08")[bank], "no")
        self.assertEqual(self.states("2024-09-09")[bank], "yes")
        event = next(r for r in self.rows if r["source"] == "E-004")
        self.assertEqual(event["basis"], "source")
        self.assertEqual(event["start"], self.anchors["E-004"]["date"])
        self.assertEqual(event["site"], self.anchors["E-004"]["site_id"])
        self.assertEqual(self.states("2015-01-01")["SC-001", "school_meals"], "no")
        self.assertEqual(self.states("2026-01-01")["SC-001", "school_meals"], "yes")

    def test_connection_difference_is_not_a_dated_upgrade(self):
        self.assertNotIn(("HC-001", "connection"), self.states("2025-12-31"))
        self.assertEqual(self.states("2026-01-01")["HC-001", "connection"], "fixed")

    def test_reject_conflicting_directory_or_anchor(self):
        for site, field, value in (
            ("HF-002", "beds", "114"),
            ("HC-001", "appointment_slots", ""),
            ("SC-001", "services", "Primary classes"),
        ):
            sites = self.sites | {site: self.sites[site] | {field: value}}
            with self.assertRaisesRegex(ValueError, site):
                build(sites, self.anchors)
        anchors = self.anchors | {
            "E-004": self.anchors["E-004"] | {"phase": "scenario"}
        }
        with self.assertRaisesRegex(ValueError, "E-004"):
            build(self.sites, anchors)


if __name__ == "__main__":
    unittest.main()
