"""Cross-check companion scenarios against the same parent without adding scenarios together."""

from collections import Counter
import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
P1 = Path(sys.argv.pop(1)).resolve()
DATA = ROOT / "data"


def rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class Alignment(unittest.TestCase):
    def test_geography_and_programme(self):
        ref = read(DATA / "atlas.json")
        incident = read(DATA / "emergency/incident.json")
        geography = read(DATA / "emergency/geography.json")
        self.assertEqual(geography["edition"], ref["current"])
        self.assertEqual(geography["manifest_sha256"], ref["manifest_sha256"])
        self.assertEqual(incident["as_of"], ref["as_of"])
        base = {r["place_id"]: r for r in rows(P1 / "places.csv")}
        seats = incident["communes"]
        self.assertEqual(set(seats), {p["id"] for p in geography["places"]})
        for place in geography["places"]:
            key = place["id"]
            self.assertEqual(seats[key], base[key]["commune_code"])
            self.assertEqual(place["name"], base[key]["name"])
            for col in ("households", "residents"):
                self.assertEqual(place[col], int(base[key][col]))
        sites = {r["site_id"]: r for r in rows(P1 / "inventory/sites.csv")}
        for site in geography["services"]:
            self.assertEqual(sites[site["id"]]["place_id"], site["place_id"])
            self.assertEqual(sites[site["id"]]["name"], site["name"])
        # Keep the deliberately selected teaching cases within their home counts.
        cases = Counter()
        for b in incident["batches"]:
            self.assertIn(b["home"], seats)
            self.assertIn(b["at"], seats)
            cases[b["home"]] += b["count"]
        for p, n in cases.items():
            self.assertLessEqual(n, int(base[p]["households"]))
        terms = next(
            r for r in rows(P1 / "operations/payments.csv") if r["code"] == "CRC"
        )
        runs = rows(DATA / "emergency/comparisons.csv")
        self.assertEqual(len({r["run"] for r in runs}), 32)
        for r in runs:
            self.assertEqual(int(r["households"]), sum(cases.values()))
            self.assertEqual(int(r["xsl"]), int(r["sent"]) * int(terms["amount_xsl"]))
            self.assertLessEqual(
                int(r["sent"]) + incident["already_committed"], int(terms["caseload"])
            )
        guide = (ROOT / "COUNTRY-PRIORITIES.md").read_text()
        self.assertIn("emergency/index.html", guide)
        self.assertIn("EMERGENCY.md", guide)
        self.assertIn("MOBILITY.md", guide)

    def test_offline_entrypoints(self):
        source = (ROOT / "README.md").read_text()
        for link in (
            "emergency/index.html",
            "MOBILITY.md",
            "data/population/Population.html",
            "data/reference/index.html",
        ):
            self.assertIn(f"]({link})", source)
            target = (
                P1 / "Population.html"
                if link.startswith("data/population/")
                else ROOT / link
            )
            self.assertTrue(target.is_file())


if __name__ == "__main__":
    unittest.main()
