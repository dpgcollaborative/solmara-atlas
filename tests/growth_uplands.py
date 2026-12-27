"""Check each night and keep both mobility experiments separate."""

import sys
import unittest
from pathlib import Path
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from growth_uplands import nights, tally
from growth_build import BASE, read


class Uplands(unittest.TestCase):
    def test_check_intervals(self):
        self.assertEqual(tally(10, 2, [(0, 5, 11, "second")]), (0, 1, 1))
        self.assertEqual(tally(11, 2, [(0, 5, 11, "second")]), (0, 0, 2))
        with self.assertRaisesRegex(ValueError, "overlap"):
            tally(10, 2, [(0, 5, 11, "first"), (0, 10, 12, "second")])

    def test_unobserved_fields(self):
        from growth_uplands import gardens

        rows = gardens()
        self.assertEqual(len(rows), 6)
        this = [r for r in rows if r["season"] == 2026]
        self.assertEqual(sum(r["scenario_use"] == "cultivated" for r in this), 2)
        self.assertEqual(sum(r["recorded_use"] == "cultivated" for r in this), 1)
        self.assertEqual(
            {r["record_status"] for r in this}, {"recorded", "no entry", "use unknown"}
        )
        self.assertTrue(
            all(
                r["recorded_use"] == ""
                for r in this
                if r["record_status"] != "recorded"
            )
        )
        self.assertEqual(len({r["plot"] for r in rows}), 3)

    def test_orvan(self):
        with closing(read(BASE)) as db:
            rows = nights(db)
            self.assertEqual(nights(db), rows)
        a, b = rows[:16], rows[16:]
        self.assertEqual(len(b), 16)
        for group, n in [(a, 5), (b, 22)]:
            self.assertEqual({r["day"] for r in group}, set(range(4, 20)))
            self.assertTrue(
                all(
                    r["usual"] == n == r["first"] + r["second"] and not r["unknown"]
                    for r in group
                )
            )
        self.assertEqual(
            [sum(r[k] for r in a[1:-1]) for k in ("first", "second")], [43, 27]
        )
        self.assertEqual(a[7]["first"], 4)
        self.assertEqual(a[-1]["first"], 5)
        self.assertEqual([r["usual_second"] for r in b], [0] * 4 + [9] * 6 + [22] * 6)
        self.assertEqual((b[-3]["first"], b[-3]["usual_second"]), (1, 22))


if __name__ == "__main__":
    unittest.main()
