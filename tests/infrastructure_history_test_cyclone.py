"""Check the cyclone sample against the P2 register and successive reporting dates."""

from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history_cyclone as cyclone  # noqa: E402
from infrastructure_history_model import inputs, validate, visible  # noqa: E402

REVIEW = "2025-02-14"
DUE = "2025-03-10"
CLOSE = "2025-03-31"


class Cyclone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, cls.anchors = inputs(ROOT / "data")
        cls.rows = cyclone.build(cls.sites, cls.anchors)
        validate(cls.rows, cls.sites, cls.anchors)
        cls.returns = cyclone.tables(cls.sites, cls.anchors)["cyclone_returns"]

    def states(self, site, on, known):
        return {
            row["aspect"]: row["value"]
            for row in visible(self.rows, on, known)
            if row["site"] == site and row["kind"] == "state"
        }

    def test_only_three_source_events_and_no_shelter_state(self):
        facts = [row for row in self.rows if row["basis"] == "source"]
        self.assertCountEqual(
            [row["source"] for row in facts], ["E-005", "E-151", "E-152"]
        )
        for row in facts:
            anchor = self.anchors[row["source"]]
            self.assertEqual(row["kind"], "event")
            self.assertEqual(
                (row["start"], row["site"]), (anchor["date"], anchor["site_id"])
            )
            self.assertEqual(anchor["phase"], "history")
        (hall,) = [row for row in self.rows if row["site"] == "SC-006"]
        self.assertEqual((hall["aspect"], hall["value"]), ("shelter_hall", "opened"))
        self.assertTrue(self.sites["SC-006"]["shelter_address_id"])
        self.assertFalse(visible(self.rows, "2026-01-01", "2026-01-01"))

    def test_require_the_historical_anchor_and_shelter_entrance(self):
        anchors = self.anchors.copy()
        anchors["E-005"] = dict(anchors["E-005"], phase="scenario")
        with self.assertRaisesRegex(ValueError, "E-005"):
            cyclone.build(self.sites, anchors)
        sites = self.sites.copy()
        sites["SC-006"] = dict(sites["SC-006"], shelter_address_id="")
        with self.assertRaisesRegex(ValueError, "SC-006"):
            cyclone.build(sites, self.anchors)

    def test_sample_is_explicit_and_contains_no_inferred_district_outcome(self):
        sample = {"HF-169", "HF-171", "HF-172", "HF-173", "HF-174", "HF-175"}
        examples = [row for row in self.rows if row["basis"] == "assumption"]
        self.assertEqual({row["site"] for row in examples}, sample)
        for site in sample:
            self.assertLess(int(self.sites[site]["opening_year"]), 2025)
            self.assertEqual(self.sites[site]["position"], "centre")
        self.assertEqual(len(self.returns), 18)
        for day in (REVIEW, DUE, CLOSE):
            snapshot = [row for row in self.returns if row["recorded"] == day]
            self.assertCountEqual([row["site_id"] for row in snapshot], sample)
            for row in snapshot:
                self.assertEqual(row["effective"], REVIEW)
                self.assertEqual(row["basis"], "assumption")
                self.assertLessEqual(row["received"], day)

    def test_evidence_keys_never_reveal_future_or_superseded_records(self):
        by_key = {r["key"]: r for r in self.rows}
        for row in self.returns:
            known = row["recorded"]
            visible_keys = {r["key"] for r in visible(self.rows, REVIEW, known)}
            for key, aspect in (
                ("service_key", "clinic_service"),
                ("channel_key", "reporting_channel"),
                ("weekly_key", "weekly_return"),
            ):
                if not row[key]:
                    self.assertEqual(row[aspect], "unknown")
                    continue
                self.assertIn(row[key], visible_keys)
                fact = by_key[row[key]]
                self.assertEqual(
                    (fact["site"], fact["aspect"], fact["value"]),
                    (row["site_id"], aspect, row[aspect]),
                )
            if row["receipt_key"]:
                receipt = by_key[row["receipt_key"]]
                self.assertLessEqual(receipt["recorded"], known)
                self.assertEqual(
                    (receipt["site"], receipt["start"]),
                    (row["site_id"], row["received"]),
                )
            else:
                self.assertEqual(row["received"], "")

    def test_original_entry_correction_and_independent_recovery(self):
        self.assertEqual(
            self.states("HF-173", REVIEW, REVIEW)["clinic_service"], "closed"
        )
        corrected = self.states("HF-173", REVIEW, "2025-02-16")
        self.assertEqual(
            corrected,
            {
                "clinic_service": "open",
                "grid_supply": "off",
                "reporting_channel": "unavailable",
            },
        )
        self.assertEqual(
            self.states("HF-173", "2025-02-17", CLOSE)["grid_supply"], "restored"
        )
        self.assertEqual(
            self.states("HF-173", "2025-02-17", CLOSE)["reporting_channel"],
            "unavailable",
        )
        self.assertEqual(
            self.states("HF-173", DUE, DUE)["reporting_channel"], "available"
        )
        self.assertEqual(
            self.states("HF-174", REVIEW, CLOSE)["clinic_service"], "closed"
        )
        self.assertEqual(self.states("HF-174", DUE, CLOSE)["clinic_service"], "open")
        self.assertFalse(visible(self.rows, "2025-04-01", "2025-04-01"))

    def test_first_weekly_gap_is_not_a_monthly_or_operating_verdict(self):
        def snapshot(known):
            return {r["site_id"]: r for r in self.returns if r["recorded"] == known}

        early, due, final = map(snapshot, (REVIEW, DUE, CLOSE))
        self.assertEqual(early["HF-171"]["clinic_service"], "unknown")
        self.assertEqual(early["HF-173"]["clinic_service"], "closed")
        self.assertEqual({r["monthly_return"] for r in early.values()}, {"not_due"})
        silent = [r for r in due.values() if r["weekly_return"] == "outstanding"]
        self.assertEqual(
            Counter(r["clinic_service"] for r in silent),
            {"open": 3, "closed": 1, "unknown": 1},
        )
        for row in silent:
            if row["clinic_service"] == "open":
                self.assertEqual(row["reporting_channel"], "unavailable")
        self.assertEqual(due["HF-174"]["monthly_return"], "on_time")
        self.assertEqual(due["HF-171"]["received"], DUE)
        self.assertEqual(due["HF-171"]["monthly_return"], "on_time")
        self.assertEqual(due["HF-172"]["monthly_return"], "outstanding")
        self.assertEqual(due["HF-172"]["received"], "")
        self.assertEqual(final["HF-172"]["monthly_return"], "late")
        self.assertGreater(final["HF-172"]["received"], DUE)
        self.assertEqual(final["HF-175"]["clinic_service"], "unknown")
        self.assertEqual(final["HF-175"]["monthly_return"], "outstanding")
        self.assertEqual(
            Counter(r["monthly_return"] for r in final.values()),
            {"on_time": 3, "late": 2, "outstanding": 1},
        )


if __name__ == "__main__":
    unittest.main()
