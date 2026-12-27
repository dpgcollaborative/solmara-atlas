"""Check the distinct Pyr service histories against the installed P2 registers."""

import csv
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history_pyr as pyr  # noqa: E402
from infrastructure_history_model import inputs, validate, visible  # noqa: E402


class Pyr(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, cls.anchors = inputs(ROOT / "data")
        cls.rows = pyr.build(cls.sites, cls.anchors)
        cls.visits = pyr.tables(cls.sites, cls.anchors)["pyr_visits"]

    def test_published_events_keep_their_site_date_and_phase(self):
        validate(self.rows, self.sites, self.anchors)
        expected = {
            "E-002": ("ID-003", "2022-08-19"),
            "E-009": ("ID-004", "2026-02-09"),
            "E-010": ("ID-004", "2026-02-16"),
            "E-011": ("ID-003", "2026-02-17"),
            "E-157": ("HF-012", "2026-02-09"),
            "E-164": ("HF-012", "2026-04-21"),
        }
        source = [r for r in self.rows if r["basis"] == "source"]
        self.assertEqual(len(source), len(expected))
        self.assertEqual({r["source"] for r in source}, set(expected))
        for r in source:
            anchor = self.anchors[r["source"]]
            self.assertEqual((r["site"], r["start"]), expected[r["source"]])
            self.assertEqual((anchor["site_id"], anchor["date"]), expected[r["source"]])
            phase = "history" if r["start"] < "2026-01-01" else "scenario"
            self.assertEqual(anchor["phase"], phase)
            self.assertNotIn(anchor["event"], r["summary"])
        self.assertNotIn("Halvi", str(self.rows))

    def test_repair_reaches_the_log_later(self):
        station = self.sites["HF-012"]
        self.assertEqual(station["opening_year"], "2019")
        self.assertEqual(station["connection"], "offline-radio")

        def radio(day, known):
            return [
                r["value"]
                for r in visible(self.rows, day, known)
                if r["site"] == "HF-012" and r["aspect"] == "radio"
            ]

        self.assertEqual(radio("2023-07-14", "2023-07-14"), ["out_of_service"])
        self.assertEqual(radio("2023-07-14", "2023-07-17"), ["working"])
        self.assertEqual(radio("2023-07-13", "2023-07-17"), ["out_of_service"])
        self.assertEqual(radio("2026-01-01", "2026-01-01"), [])

    def test_reports_join_to_plans_without_conflating_recovery(self):
        index = {r["key"]: r for r in self.rows}
        self.assertEqual(len(index), len(self.rows))
        for visit in self.visits:
            plan = index[visit["plan_key"]]
            report = index[visit["report_key"]]
            self.assertEqual(plan["basis"], "assumption")
            self.assertEqual(plan["aspect"], visit["activity"] + "_plan")
            self.assertEqual(visit["service"], self.sites[visit["site_id"]]["service"])
            self.assertLess(plan["recorded"], visit["planned_for"])
            self.assertEqual(plan["value"], visit["planned_for"])
            self.assertEqual(plan["site"], visit["site_id"])
            self.assertEqual(report["site"], visit["site_id"])
            self.assertEqual(report["recorded"], visit["recorded"])
            self.assertEqual(report["start"], visit["effective"])
            self.assertEqual(report["value"], visit["status"])
            self.assertEqual(report["basis"], visit["basis"])
        self.assertEqual(
            [(r["activity"], r["planned_for"], r["status"]) for r in self.visits],
            [
                ("id_intake", "2026-02-09", "delayed"),
                ("vaccine_cargo", "2026-02-09", "held_at_harbour"),
                ("id_intake", "2026-02-16", "offline_intake"),
                ("civil_intake", "2026-02-23", "held"),
                ("vaccination_visit", "2026-04-21", "catch_up"),
            ],
        )
        scenario = [r for r in self.rows if r["start"] >= "2026-01-01"]
        self.assertTrue(all(r["kind"] == "event" for r in scenario))
        self.assertEqual(
            {r["aspect"] for r in scenario if r["site"] == "HF-012"},
            {
                "vaccine_cargo",
                "vaccine_cargo_plan",
                "vaccination_visit",
                "vaccination_visit_plan",
            },
        )

    def test_civil_slots_belong_to_one_assumed_visiting_session(self):
        self.assertEqual(self.sites["PS-008"]["link"], "PS-004")
        self.assertEqual(self.sites["PS-008"]["kind"], "outreach")
        slots = [r for r in self.visits if r["offered_slots"] != ""]
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["site_id"], "PS-008")
        self.assertEqual(slots[0]["basis"], "assumption")
        self.assertEqual(int(slots[0]["offered_slots"]), 6)
        path = ROOT / "data/reconciled/population/registration/queue.csv"
        with path.open(encoding="utf-8", newline="") as stream:
            (plan,) = (
                r
                for r in csv.DictReader(stream)
                if r["ferry_id"] == "FR-02"
                and r["scenario"] == "quarterly"
                and int(r["month"]) == int(slots[0]["planned_for"][5:7])
            )
        self.assertEqual(plan["held_visits"], "1")
        self.assertEqual(int(plan["slots"]), int(slots[0]["offered_slots"]))

    def test_mislinked_outreach_is_rejected(self):
        sites = dict(self.sites)
        sites["PS-008"] = dict(sites["PS-008"], link="ID-003")
        with self.assertRaisesRegex(ValueError, "PS-008"):
            pyr.build(sites, self.anchors)

    def test_scenario_source_cannot_become_history(self):
        anchors = dict(self.anchors)
        anchors["E-009"] = dict(anchors["E-009"], phase="history")
        with self.assertRaisesRegex(ValueError, "E-009"):
            pyr.build(self.sites, anchors)


if __name__ == "__main__":
    unittest.main()
