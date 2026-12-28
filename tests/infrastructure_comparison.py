"""M2 routes must augment the fixed G2 comparison without changing the sample or till budget."""

import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import infrastructure_comparison as compare
import population_households as ph


class Comparison(unittest.TestCase):
    def test_ties_and_missing(self):
        ids = ["A", "B"]
        group = ids, np.array([5.0, 12.0, np.inf, 1.0]), np.array([1, 0, -1, 0])
        dt, target = compare.improve(
            group,
            (np.array([0, 1, 2]), np.array([0, 1, 1]), np.array([250.0, 800.0, 50.0])),
            "dry",
        )
        np.testing.assert_array_equal(dt, [5.0, 12.0, 1.0, 1.0])
        np.testing.assert_array_equal(target, [0, 0, 1, 0])
        self.assertEqual(group[2][0], 1)
        self.assertEqual(group[1][2], np.inf)

    def test_access(self):
        before = {
            (r["service"], r["case"], r["season"]): r
            for r in ph.read_csv(OUT / "access/national.csv")
        }
        counts = set()
        for row in ph.read_csv(OUT / "sensitivity/access.csv"):
            key = row["service"], row["case"], row["season"]
            counts.add(key)
            original = before[key]
            for limit in ("15", "30", "60"):
                self.assertGreaterEqual(
                    int(row["within" + limit]), int(original["within" + limit])
                )
            self.assertGreater(int(row["quicker"]), 0)
            self.assertLessEqual(int(row["quicker"]), 1318200)
            self.assertLessEqual(int(row["unreachable"]), int(original["unreachable"]))
        self.assertEqual(len(counts), 6)

    def test_runs(self):
        before = {r["run"]: r for r in ph.read_csv(OUT / "payday/national.csv")}
        after = list(ph.read_csv(OUT / "sensitivity/payday.csv"))
        self.assertEqual(len(after), 9)
        for r in after:
            n = before[r["run"]]
            for k in (
                "credits",
                "active",
                "days",
                "open_xsl",
                "stock",
                "seed",
                "slot_min",
            ):
                self.assertEqual(r[k], n[k])
            self.assertLessEqual(
                int(r["far"]) + int(r["isolated"]), int(n["far"]) + int(n["isolated"])
            )
            self.assertEqual(
                sum(int(r[k]) for k in ("paid", "queue", "empty", "far", "isolated")),
                int(n["credits"]),
            )


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
