"""Check the delivered timeline against public sources in the compact checkout."""

import base64
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def records(name):
    with (ROOT / "data" / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (ROOT / "maps/history/timeline.js").read_text()
        key, encoded, edition = json.loads(
            "[" + text.removeprefix("solmaraTile(").removesuffix(");\n") + "]"
        )
        if (key, edition) != ("history-timeline", "history-v1"):
            raise ValueError("Incorrect history tile header")
        cls.data = json.loads(gzip.decompress(base64.b64decode(encoded, validate=True)))

    def test_population(self):
        values = self.data["population"]
        self.assertEqual(len(values), 83)
        for row in records("country/population-by-year.csv"):
            series = values[row["areaCode"]]
            self.assertEqual(len(series), 20)
            self.assertEqual(series[int(row["year"]) - 2007], int(row["residents"]))

    def test_growth(self):
        sites = list(self.data["urban"].values())
        self.assertEqual(len(sites), 415)
        for series in sites:
            self.assertEqual(len(series), 5)
            self.assertEqual(sorted(series), series)
        self.assertEqual(
            list(map(sum, zip(*sites))), [13110, 84952, 192091, 237929, 252261]
        )

    def test_openings(self):
        sites = self.data["infrastructure"]
        self.assertEqual(len({site["id"] for site in sites}), 261)
        for row in records("infrastructure-history/opening_years.csv"):
            year = int(row["year"])
            opened = Counter(s["category"] for s in sites if s["year"] <= year)
            self.assertEqual(sum(opened.values()), int(row["opened_by_year_end"]))
            for category in ("hospitals", "centres", "stations"):
                self.assertEqual(opened[category], int(row[category]))


if __name__ == "__main__":
    unittest.main()
