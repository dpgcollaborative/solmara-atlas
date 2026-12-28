"""Rehearse the alternative Pyr civil calendar without changing the historical ledger."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history_counter as counter  # noqa: E402
from infrastructure_history_model import inputs, read  # noqa: E402


class CounterExercise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ROOT / "data/reconciled"
        cls.sites, _ = inputs(ROOT / "data")
        rows = counter.build(cls.root, cls.sites)
        cls.refused = [r for r in rows if r["branch"] == "refused"]
        cls.resumed = [r for r in rows if r["branch"] == "resumed"]
        cls.rows = rows

    def test_same_cancellation_two_ordered_traces(self):
        self.assertEqual(self.rows, self.refused + self.resumed)
        self.assertEqual((len(self.refused), len(self.resumed)), (4, 16))
        for path in (self.refused, self.resumed):
            last = "2026-02-23"
            for n, r in enumerate(path, 1):
                self.assertEqual((r["trace"], r["sequence"]), ("PYR-" + r["branch"], n))
                self.assertTrue(last <= r["recorded"] < "2026-03-02")
                last = r["recorded"]
                self.assertTrue(r["role"] and r["summary"])
                self.assertEqual(
                    (r["site_id"], r["office"], r["operator"]),
                    ("PS-008", "PS-004", "CRPD"),
                )
                self.assertEqual(
                    (r["original_date"], r["original_status"]),
                    ("2026-02-23", "cancelled"),
                )
                self.assertEqual(r["replacement_date"], "2026-03-02" if n > 1 else "")
                self.assertEqual(r["capacity"], 6)
                self.assertEqual(r["rebooked"] + r["pending_prior"], 5)
                self.assertLessEqual(
                    r["rebooked"] + r["accepted"] + r["available"], r["released"]
                )
        for a, b in zip(self.refused[:2], self.resumed[:2]):
            self.assertEqual(dict(a, branch=b["branch"], trace=b["trace"]), b)

    def test_refusal_retains_cancellation_and_assigns_follow_up(self):
        self.assertEqual(
            [r["review"] for r in self.refused],
            ["none", "pending", "refused", "refused"],
        )
        for r in self.refused:
            self.assertEqual(
                (r["directory"], r["booking"], r["released"]),
                ("cancelled", "closed", 0),
            )
        self.assertEqual(self.refused[-1]["follow_up"], 5)

    def test_resume_from_applied_directory_before_single_release(self):
        approved, interrupted, resumed = self.resumed[2:5]
        self.assertEqual(
            [r["step"] for r in self.resumed[:6]],
            ["cancelled", "proposed", "approved", "interrupted", "resumed", "released"],
        )
        self.assertEqual([r["step"] for r in self.resumed].count("released"), 1)
        self.assertNotEqual(approved["role"], self.resumed[1]["role"])
        self.assertEqual(approved["review"], "approved")
        self.assertEqual(approved["directory"], "cancelled")
        for r in (interrupted, resumed):
            self.assertEqual(r["directory"], "replacement listed")
            self.assertEqual(r["booking"], "closed")
        self.assertEqual([r["released"] for r in self.resumed], [0] * 5 + [6] * 11)
        moves = self.resumed[6:11]
        self.assertEqual([r["rebooked"] for r in moves], list(range(1, 6)))
        self.assertTrue(all("consent" in r["summary"] for r in moves))
        self.assertEqual([r["available"] for r in moves], [0, 0, 0, 0, 1])

    def test_delayed_receipt_never_allocates_twice(self):
        tail = self.resumed[-5:]
        self.assertEqual(
            [r["step"] for r in tail],
            ["requested", "accepted", "replayed", "declined", "follow_up"],
        )
        self.assertEqual([r["requests"] for r in tail], [2] * 5)
        self.assertEqual([r["accepted"] for r in tail], [0, 1, 1, 1, 1])
        self.assertEqual([r["declined"] for r in tail], [0, 0, 0, 1, 1])
        self.assertEqual([r["booking"] for r in tail], ["open"] + ["full"] * 4)
        self.assertEqual([r["follow_up"] for r in tail], [0, 0, 0, 0, 1])

    def test_reject_wrong_office_or_operator(self):
        for key, change in (
            ("PS-008", dict(link="ID-003")),
            ("PS-004", dict(site_id="PS-005")),
            ("PS-004", dict(operator="other")),
        ):
            sites = {**self.sites, key: dict(self.sites[key], **change)}
            with self.assertRaisesRegex(ValueError, "CRPD"):
                counter.build(self.root, sites)

    def test_reject_ambiguous_capacity_or_missing_cancellation(self):
        queue = read(self.root / "population/registration/queue.csv")
        plan, disrupted = [
            r
            for r in queue
            if r["ferry_id"] == "FR-02"
            and r["month"] == "2"
            and r["scenario"] in ("quarterly", "quarterly_disrupted")
        ]
        for rows in (
            [plan, plan, disrupted],
            [dict(plan, slots="7"), disrupted],
            [plan, dict(disrupted, cancelled_visits="0")],
            [plan],
        ):
            with (
                patch.object(counter, "read", return_value=rows),
                self.assertRaisesRegex(ValueError, "FR-02"),
            ):
                counter.build(self.root, self.sites)


if __name__ == "__main__":
    unittest.main()
