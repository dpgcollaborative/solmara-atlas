"""Cross-edition check when the separate J1 journey exercise is installed."""

from collections import Counter
from contextlib import closing
import csv
from hashlib import sha256
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
J = ROOT / "data/service-journeys"


def records(p):
    with p.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


class Journeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites = {r["site_id"]: r for r in records(OUT / "sites.csv")}
        cls.trips = records(J / "destinations.csv")

    def test_journey_directory(self):
        self.assertEqual(
            sha256((J / "SHA256SUMS").read_bytes()).hexdigest(),
            "89a57c7d1ea4d761b23f85bb7c0ebc3f36b5b731c97fcdbb3b7c3b9da3511ba9",
        )
        self.assertEqual(
            (J / "inventory.csv").read_bytes(), (OUT / "sites.csv").read_bytes()
        )
        self.assertEqual(
            Counter(r["source"] for r in self.trips),
            {"authored": 14, "I1": 1274, "H3": 9},
        )
        selected = {r["site_id"] for r in self.trips if r["source"] == "authored"}
        national = records(J / "national.csv")
        self.assertEqual(
            Counter(r["site_id"] for r in national), {site: 96 for site in selected}
        )

    def test_matching_hours_and_roles(self):
        for d in self.trips:
            if d["source"] == "H3":
                self.assertNotIn(d["site_id"], self.sites)
                continue
            s = self.sites[d["site_id"]]
            with self.subTest(site=d["site_id"]):
                for k in ("position", "place_id"):
                    self.assertEqual(d[k], s[k], k)
                if d["category"] == "shelter":
                    self.assertEqual(s["site_id"], "SC-006")
                    self.assertNotEqual(s["door_id"], d["door_id"])
                    self.assertFalse(any(d[k] for k in ("days", "opens", "closes")))
                    continue
                for k in ("days", "opens", "closes", "special_hours", "door_id"):
                    self.assertEqual(d[k], s[k], k)
                if d["category"] == "payment":
                    self.assertEqual(s["cash_out"], "1")

    def test_shelter_door(self):
        branch = self.sites["SC-006"]
        doors = ROOT / "data/reference/addresses/addresses.gpkg"
        with closing(sqlite3.connect(doors.as_uri() + "?mode=ro", uri=True)) as db:
            found = db.execute(
                "SELECT id FROM doors WHERE site_id=? AND source_id=? AND access_point='shelter'",
                ("SC-006", branch["shelter_address_id"]),
            ).fetchall()
        self.assertEqual(
            found, [(r["door_id"],) for r in self.trips if r["site_id"] == "SC-006"]
        )
        self.assertEqual(len(found), 1)


if __name__ == "__main__":
    OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data/infrastructure"
    unittest.main(argv=sys.argv[:1])
