"""Matched samples isolate the effect of planning with the wrong road assumptions."""

import sys
import unittest
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import population_households as ph


class Study(unittest.TestCase):
    def test_replays(self):
        paired = defaultdict(dict)
        lookup = {r["run"]: r for r in ph.read_csv(OUT / "sensitivity/payday.csv")}
        for r in ph.read_csv(OUT / "refit/trials.csv"):
            key = r["weather"], r["seed"], r["slot_min"]
            self.assertNotIn(r["policy"], paired[key])
            paired[key][r["policy"]] = r
            self.assertEqual(
                int(r["days"]), 2 if r["policy"] in {"split", "local_split"} else 1
            )
            self.assertEqual(int(r["stock"]), 15240)
            self.assertEqual(int(r["credits"]), 15661)
            self.assertEqual(int(r["paid"]) + int(r["remaining"]), 15240)
            self.assertEqual(
                sum(int(r[k]) for k in ("paid", "queue", "empty", "far", "isolated")),
                15661,
            )
            if key[1:] == ("2026", "4") and r["run"] in lookup:
                self.assertEqual(lookup[r["run"]], r)
        self.assertEqual(len(paired), 33)
        for data in paired.values():
            self.assertEqual(
                set(data), {"flat", "planned", "split", "local", "local_split"}
            )
            for key in ("credits", "far", "isolated", "active", "open_xsl"):
                self.assertEqual(len({r[key] for r in data.values()}), 1)

    def test_forecast(self):
        rows = list(ph.read_csv(OUT / "refit/plan.csv"))
        self.assertEqual(len(rows), 635)
        self.assertEqual(len({r["site_id"] for r in rows}), 635)
        self.assertTrue(any(r["local"] != r["regional"] for r in rows))
        for k in ("local", "regional"):
            self.assertEqual(sum(int(r[k]) for r in rows), 15240)
            self.assertTrue(all(6 <= int(r[k]) <= 48 for r in rows))

    def test_places(self):
        national = {
            r["run"]: int(r["paid"])
            for r in ph.read_csv(OUT / "refit/trials.csv")
            if r["seed"] == "2026"
            and r["slot_min"] == "4"
            and r["policy"].startswith("local")
        }
        after = defaultdict(int)
        for row in ph.read_csv(OUT / "refit/places.csv"):
            after[row["run"]] += int(row["paid"])
        self.assertEqual(len(national), 6)
        self.assertEqual(national, after)


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
