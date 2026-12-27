"""Distinguish fewer ferry visits, rebooking, and additional monthly visits."""

from pathlib import Path
import sys
import unittest
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_operations as po  # noqa: E402
from population_households import read_csv  # noqa: E402
from population_profile import load  # noqa: E402

if __name__ == "__main__":
    STAGE = Path(sys.argv.pop(1)).resolve()


class Response(unittest.TestCase):
    def test_calendar(self):
        self.assertEqual(po.rebook((2, 5, 8, 11), (2, 11)), (3, 5, 8, 12))
        self.assertEqual(po.rebook((2, 5, 8, 11), (11, 12)), (1, 2, 5, 8))
        self.assertEqual(po.rebook((1, 2, 3, 7), (1, 2)), (3, 4, 5, 7))
        self.assertEqual(po.rebook((2, 5, 8, 11), ()), (2, 5, 8, 11))
        with self.assertRaisesRegex(ValueError, "calendar"):
            po.rebook((2, 2), (4, 5))
        with self.assertRaisesRegex(ValueError, "capacity"):
            po.rebook(tuple(range(1, 13)), (2, 3))

    def test_programmes(self):
        plans = po.envelopes(load()["programmes"])
        self.assertEqual(sum(r["baseline_year_xsl"] for r in plans), 1709400000)
        self.assertEqual(sum(r["single_event_xsl"] for r in plans), 90000000)
        self.assertEqual(sum(r["payments_per_month"] for r in plans), 113500)
        self.assertEqual(
            [r["unit"] for r in plans if r["code"] == "CRC"], ["household"]
        )
        with self.assertRaisesRegex(ValueError, "frequency"):
            po.envelopes(
                dict(
                    load()["programmes"],
                    CRC=dict(caseload=1, amount_xsl=10, frequency="monthly"),
                )
            )

    def test_exact_comparison(self):
        rows = list(read_csv(STAGE / "operations/calendar.csv"))
        self.assertEqual(len(rows), 16 * 2 * 4 * 14)
        keys = set()
        results = {}
        for r in rows:
            key = (r["cancel_months"], r["plan"], r["reach_pct"])
            cell = (*key, r["district_code"], r["ferry_id"])
            self.assertNotIn(cell, keys)
            keys.add(cell)
            self.assertEqual(int(r["attempts"]), int(r["held"]) + int(r["cancelled"]))
            self.assertEqual(
                int(r["completed"]) + int(r["expired"]), int(r["contactable"])
            )
            self.assertLessEqual(int(r["completed"]), 6 * int(r["held"]))
            self.assertLessEqual(int(r["age_months"]), 11 * int(r["completed"]))
            results.setdefault(key, [0] * 3)
            for i, k in enumerate(("attempts", "held", "completed")):
                results[key][i] += int(r[k])
        self.assertEqual(results["02+11", "quarterly", "50"], [56, 52, 312])
        self.assertEqual(results["02+11", "island_monthly", "50"], [72, 68, 329])
        self.assertEqual(results["02+11", "monthly", "50"], [168, 164, 858])
        self.assertEqual(results["02+11", "rebook", "50"], [60, 56, 329])
        self.assertEqual(results["none", "quarterly", "25"], [56, 56, 297])
        self.assertEqual(results["none", "monthly", "25"], [168, 168, 578])
        for (closed, plan, pct), t in results.items():
            if plan == "rebook":
                self.assertEqual(t[1], 56)
                self.assertLessEqual(t[0], 60)
                self.assertGreaterEqual(t[2], results[closed, "quarterly", pct][2])
                self.assertLessEqual(t[2], results["none", "quarterly", pct][2])
        summary = json.loads((STAGE / "operations/summary.json").read_text())
        self.assertEqual(summary["closure_pairs"], 15)
        self.assertEqual(summary["one_event_year_xsl"], 1799400000)


if __name__ == "__main__":
    unittest.main()
