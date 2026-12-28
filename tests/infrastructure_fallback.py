"""Check closures independently against every single-market journey."""

from collections import Counter
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_fallback as model  # noqa: E402
from infrastructure_routes import Search, Homes  # noqa: E402
from infrastructure_access import select, targets  # noqa: E402
from population_households import read_csv  # noqa: E402


class Closure(unittest.TestCase):
    def test_exact_cutoff_tie_and_no_connection(self):
        before = np.array([60.0, 59.0, 55.0, 60.00001, 30.0, np.inf])
        after = np.array([60.00001, 60.0, np.inf, 80.0, 30.0, np.inf])
        row, lost = model.loss(before, after, np.array([2, 5, 7, 11, 13, 17]))
        self.assertEqual(row["served60"], 27)
        self.assertEqual(row["lost60"], 9)
        self.assertEqual(row["cut"], 7)
        self.assertEqual(lost.tolist(), [True, False, True, False, False, False])

    def test_national_against_all_singletons(self):
        rows = list(read_csv(OUT / "fallback/markets.csv"))
        affected = list(read_csv(OUT / "fallback/places.csv"))
        self.assertEqual(len(rows), 176)
        self.assertEqual(
            len({(r["site_id"], r["case"], r["season"]) for r in rows}), 176
        )
        self.assertTrue(all(int(r["lost60"]) > 0 for r in affected))
        home = Homes(ROOT / "data/reference")
        sites = select(list(read_csv(OUT / "sites.csv")), "markets", "network")
        national = {
            (r["case"], r["season"]): int(r["within60"])
            for r in read_csv(OUT / "access/national.csv")
            if r["service"] == "markets"
        }
        for case in ("network", "plus15"):
            for season in ("dry", "rainy"):

                def chosen(r):
                    return r["case"] == case and r["season"] == season

                totals = {r["site_id"]: r for r in rows if chosen(r)}
                self.assertEqual(set(totals), {r["site_id"] for r in sites})
                count = np.zeros(len(home.ids), dtype=int)
                last = np.zeros(len(home.ids), dtype=int)
                first = np.full(len(home.ids), np.inf)
                second = np.full(len(home.ids), np.inf)
                for i, s in enumerate(sites):
                    costs, _ = Search(home.network, targets([s], case), season).all(
                        home
                    )
                    near = costs <= 60.0
                    count += near
                    last[near] = i
                    second = np.minimum(second, np.maximum(first, costs))
                    first = np.minimum(first, costs)
                single = count == 1
                self.assertEqual(home.people[count > 0].sum(), national[case, season])
                expected = Counter()
                for i, p, n in zip(
                    last[single], home.places[single], home.people[single], strict=True
                ):
                    expected[sites[i]["site_id"], p] += int(n)
                details = {
                    (r["site_id"], r["place_id"]): int(r["lost60"])
                    for r in affected
                    if chosen(r)
                }
                self.assertEqual(details, dict(expected))
                self.assertEqual(len(details), sum(1 for r in affected if chosen(r)))
                for i, s in enumerate(sites):
                    r = totals[s["site_id"]]
                    lost = single & (last == i)
                    can_reach = lost & np.isfinite(second)
                    self.assertEqual(
                        int(r["cut60"]), home.people[lost & ~can_reach].sum()
                    )
                    self.assertEqual(
                        int(r["alternative60"]), int(r["nearest60"]) - int(r["lost60"])
                    )
                    self.assertEqual(
                        int(r["affected_places"]), len(set(home.places[lost]))
                    )
                    if np.any(can_reach):
                        extra = np.average(
                            second[can_reach] - first[can_reach],
                            weights=home.people[can_reach],
                        )
                        self.assertAlmostEqual(
                            float(r["mean_extra_min"]), extra, delta=0.00051
                        )
                        self.assertTrue(
                            r["main_fallback"] in totals
                            and r["main_fallback"] != s["site_id"]
                        )
                    else:
                        self.assertEqual(r["mean_extra_min"], "")
                    self.assertEqual(int(r["served60"]), national[case, season])
                    self.assertEqual(
                        int(r["lost60"]), home.people[single & (last == i)].sum()
                    )
                    self.assertEqual(
                        int(r["after60"]), int(r["served60"]) - int(r["lost60"])
                    )


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
