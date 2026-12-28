import json
import re
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import population_households as ph


class Portable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (OUT / "Infrastructure.html").read_text(encoding="utf-8")
        cls.data = json.loads(
            cls.text.split('<script type="application/json" id="atlas">')[1].split(
                "</script>"
            )[0]
        )

    def test_joins(self):
        d = self.data
        self.assertEqual(len(d["places"]), 415)
        self.assertEqual(len(d["sites"]), 2393)
        self.assertEqual(len(d["routes"]), 20)
        self.assertEqual(len(d["cuts"]), 176)
        self.assertEqual(len(d["profiles"]), 21)
        self.assertEqual(d["sites"]["AT-002"]["label"], "1 Market Square")
        self.assertEqual(len(d["accounts"]), 11)
        for r in d["routes"]:
            self.assertTrue(r["path"].startswith("M"))
            self.assertGreater(len(r["path"]), 45)
        self.assertEqual(d["edition"], "2026.8-I1")
        self.assertTrue(
            all(
                0 < row["x"] < 748 and 0 < row["y"] < 668
                for row in d["places"].values()
            )
        )
        self.assertGreater(len(d["map"]["relief"]), 35000)
        self.assertFalse(
            re.search('<(?:script|link|img)[^>]* (?:src|href)="https?://', self.text)
        )

    def test_facilitation(self):
        cards = self.data["exercises"]
        self.assertEqual(len(cards), 8)
        for i, card in enumerate(cards, 1):
            self.assertEqual(i, card["number"])
            self.assertIn(" and ", card["roles"])
            self.assertGreater(len(card["question"]), 22)
            self.assertGreater(len(card["evidence"]), 250)
            self.assertNotIn("**", card["roles"])
        self.assertIn("28,800", cards[-1]["evidence"])
        self.assertIn("07:00", cards[1]["question"])

    def test_operational_rollups(self):
        d = self.data
        for row in ph.read_csv(OUT / "access/national.csv"):
            k = "/".join(row[x] for x in ("service", "case", "season"))
            self.assertEqual(d["reach"][k]["within60"], int(row["within60"]))
            self.assertEqual(sum(d["reach"][k]["values"]), int(row["within60"]))
        self.assertEqual(len(d["pay"]), 24)
        self.assertEqual(
            d["pay"]["lanes/rainy-local"]["paid"],
            int(
                next(
                    r
                    for r in ph.read_csv(OUT / "refit/trials.csv")
                    if r["seed"] == "2026"
                    and r["slot_min"] == "4"
                    and r["run"] == "rainy-local"
                )["paid"]
            ),
        )
        for k, r in d["pay"].items():
            self.assertEqual(sum(x[1] for x in r["values"]), r["paid"], k)
            self.assertEqual(sum(x[0] for x in r["values"]), r["credits"], k)


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
