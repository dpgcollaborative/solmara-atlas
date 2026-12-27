"""An agent till cannot pay twice or turn a distant or late arrival into a payout."""

import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import infrastructure_payday as ip
import population_households as ph


class CounterRules(unittest.TestCase):
    def test_deadlines(self):
        requests = [("A", 659, 0), ("B", 650, 1), ("C", 650, 2), ("D", 656, 3)]
        self.assertEqual(
            list(ip.window(requests, 2, 4)),
            [
                ("B", "paid", 0),
                ("C", "paid", 4),
                ("D", "empty", None),
                ("A", "empty", None),
            ],
        )
        self.assertEqual(
            list(ip.window(requests, 6, 4)),
            [
                ("B", "paid", 0),
                ("C", "paid", 4),
                ("D", "queue", None),
                ("A", "queue", None),
            ],
        )
        self.assertEqual(list(ip.window([("E", 656, 0)], 1, 4)), [("E", "paid", 0)])
        for cash, duration in [(-1, 4), (1, 0)]:
            with self.assertRaises(ValueError):
                list(ip.window([], cash, duration))

    def test_cash_bounds(self):
        for demand in [[0, 0, 0], [2, 4, 0], [200, 0, 0], [20, 5, 500, 0, 3, 200]]:
            result = ip.allocate(demand, 24, minimum=6, maximum=48)
            self.assertEqual(sum(result), len(demand) * 24)
            self.assertTrue(all(6 <= x <= 48 and type(x) is int for x in result))
            self.assertEqual(result, ip.allocate(demand, 24, minimum=6, maximum=48))
        self.assertGreater(ip.allocate([0, 5, 80], 24)[2], 24)
        with self.assertRaises(ValueError):
            ip.allocate([0, 5], 4, minimum=5)


class Conservation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.national = {r["run"]: r for r in ph.read_csv(OUT / "payday/national.csv")}

    def test_crossfoot(self):
        self.assertGreaterEqual(len(self.national), 9)
        for folder, cols, dimension, expected in [
            (
                "places",
                ("credits", "far", "isolated", "paid", "queue", "empty"),
                "place_id",
                415,
            ),
            (
                "agents",
                ("stock", "remaining", "paid", "queue", "empty"),
                "site_id",
                635,
            ),
        ]:
            sums = defaultdict(Counter)
            unique = set()
            for row in ph.read_csv(OUT / ("payday/" + folder + ".csv")):
                k = (row["run"], row[dimension])
                self.assertNotIn(k, unique)
                unique.add(k)
                sums[k[0]].update({c: int(row[c]) for c in cols})
                if folder == "agents":
                    self.assertNotEqual(row["site_id"], "MM-003")
                    self.assertEqual(
                        int(row["remaining"]) + int(row["paid"]), int(row["stock"])
                    )
                    if row["online"] == "0":
                        self.assertEqual(int(row["paid"]), 0)
                else:
                    self.assertEqual(
                        sum(int(row[c]) for c in cols[1:]), int(row["credits"])
                    )
            self.assertEqual(len(unique), expected * len(self.national))
            for k, n in self.national.items():
                self.assertEqual(sums[k], Counter({c: int(n[c]) for c in cols}))

    def test_comparability(self):
        for n in self.national.values():
            self.assertEqual(int(n["credits"]), 15661)
            self.assertEqual(int(n["stock"]), 635 * 24)
            self.assertEqual(int(n["paid_xsl"]), int(n["paid"]) * 600)
            self.assertEqual(
                int(n["open_xsl"]), int(n["paid_xsl"]) + int(n["unspent_xsl"])
            )
        for case in ("dry", "rainy", "signal"):
            a, b, c = (
                self.national[case + "-" + policy]
                for policy in ("flat", "planned", "split")
            )
            for k in ("credits", "stock", "far", "isolated"):
                self.assertEqual(a[k], b[k])
                self.assertEqual(b[k], c[k])
        self.assertLess(int(self.national["rainy-flat"]["paid"]), 15661)
        self.assertGreater(
            int(self.national["dry-planned"]["paid"]),
            int(self.national["dry-flat"]["paid"]),
        )


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
