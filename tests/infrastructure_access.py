"""Door reach, branch tills and market opening filters are never interchangeable."""

import sys
import unittest
from pathlib import Path
from collections import Counter, defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import infrastructure_access as ia
import population_households as ph


class Access(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites = list(ph.read_csv(OUT / "sites.csv"))
        cls.runs = {
            (r["service"], r["case"], r["season"]): r
            for r in ph.read_csv(OUT / "access/national.csv")
        }

    def test_scope_and_calendar(self):
        for service, n in [
            ("wallet", 635),
            ("atms", 398),
            ("bankBranches", 113),
            ("markets", 44),
            ("hospitals", 14),
            ("civilOffices", 22),
        ]:
            selected = ia.select(self.sites, service, "network")
            self.assertEqual(len(selected), n)
        self.assertNotIn(
            "MM-003", {s["site_id"] for s in ia.select(self.sites, "wallet", "network")}
        )
        self.assertEqual(len(ia.select(self.sites, "cash", "authored")), 5)
        self.assertEqual(ia.select(self.sites, "markets", "sunday"), [])
        self.assertEqual(len(ia.select(self.sites, "markets", "regular")), 15)
        self.assertLess(
            len(ia.select(self.sites, "cash", "sunday")),
            len(ia.select(self.sites, "cash", "tuesday")),
        )
        with self.assertRaises(ValueError):
            ia.select(self.sites, "agencies", "network")
        with self.assertRaises(ValueError):
            ia.select(self.sites, "markets", "weekend")

    def test_population_and_bounds(self):
        self.assertGreaterEqual(len(self.runs), 44)
        totals = defaultdict(Counter)
        keys = set()
        cols = (
            "residents",
            "within15",
            "within30",
            "within60",
            "within120",
            "unreachable",
        )
        origin = {
            r["place_id"]: int(r["residents"])
            for r in ph.read_csv(ph.ROOT / "data/population/places.csv")
        }
        for r in ph.read_csv(OUT / "access/places.csv"):
            k = r["service"], r["case"], r["season"]
            self.assertNotIn((k, r["place_id"]), keys)
            keys.add((k, r["place_id"]))
            self.assertEqual(int(r["residents"]), origin[r["place_id"]])
            totals[k].update({c: int(r[c]) for c in cols})
            bands = [int(r[c]) for c in cols[1:-1]]
            self.assertEqual(sorted(bands), bands)
            self.assertLessEqual(bands[-1] + int(r["unreachable"]), int(r["residents"]))
        self.assertEqual(len(keys), 415 * len(self.runs))
        for k, r in self.runs.items():
            self.assertEqual(int(r["residents"]), 1318200)
            for col in cols:
                self.assertEqual(int(r[col]), totals[k][col])
            active = int(r["residents"]) - int(r["unreachable"])
            self.assertEqual(bool(r["p50_min"]), bool(active))

    def test_monotonicity_and_reference(self):
        for season, legacy in [("dry", 812756), ("rainy", 539177)]:

            def within(service, case):
                return int(self.runs[service, case, season]["within60"])

            self.assertEqual(within("hospitals", "authored"), legacy)
            for service in ("cash", "wallet", "markets", "hospitals", "civilOffices"):
                self.assertLessEqual(
                    within(service, "authored"), within(service, "network")
                )
            for case in ("saturday", "tuesday", "regular", "plus15"):
                self.assertLessEqual(
                    within("markets", case), within("markets", "network")
                )
            self.assertEqual(within("markets", "sunday"), 0)
            self.assertLessEqual(within("wallet", "network"), within("cash", "network"))
            self.assertGreater(within("cash", "network"), within("cash", "sunday"))

    def test_catchments(self):
        ids = {s["site_id"] for s in self.sites}
        total = Counter()
        for r in ph.read_csv(OUT / "access/catchments.csv"):
            self.assertIn(r["site_id"], ids)
            total[r["service"], r["case"], r["season"]] += int(r["residents"])
        for k, r in self.runs.items():
            self.assertEqual(total[k], 1318200 - int(r["unreachable"]))


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
