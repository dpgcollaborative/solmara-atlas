"""Check seasonal trips against the actual points and connected geometry."""

import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/country"


class FacilityTrips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.country = json.loads((DATA / "map.json").read_text())
        cls.travel = json.loads((DATA / "travel.json").read_text())
        cls.trips = cls.travel["trips"]

    def test_matrix_has_routes_or_explains_missing_trips(self):
        def point(item):
            return item["longitude"], item["latitude"]

        origins = {r["place_id"]: point(r) for r in self.country["places"]}
        origins.update({r["id"]: point(r) for r in self.country["homes"]})
        sites = {r["id"]: point(r) for r in self.country["sites"]}
        self.assertEqual(len(origins), 75)
        self.assertEqual(len(self.trips), 75 * 70 * 2 * 2)
        for origin, start in origins.items():
            for site, end in sites.items():
                for mode in ("mixed", "foot"):
                    for season in ("dry", "rainy"):
                        key = f"{origin}/{site}/{season}/{mode}"
                        trip = self.trips[key]
                        if trip["status"] != "reachable":
                            self.assertIn(
                                trip["status"], ("unreachable", "off-network")
                            )
                            self.assertIsNone(trip["minutes"])
                            self.assertIsNone(trip["metres"])
                            self.assertEqual(trip["path"], [])
                            continue
                        current = start
                        for index in trip["path"]:
                            self.assertNotEqual(index, 0)
                            edge = self.travel["edges"][abs(index) - 1]
                            first, last = (
                                (edge[0], edge[-1])
                                if index > 0
                                else (edge[-1], edge[0])
                            )
                            self.assertAlmostEqual(
                                first[0], current[0], places=5, msg=key
                            )
                            self.assertAlmostEqual(
                                first[1], current[1], places=5, msg=key
                            )
                            current = last
                        self.assertAlmostEqual(current[0], end[0], places=5, msg=key)
                        self.assertAlmostEqual(current[1], end[1], places=5, msg=key)
                        if mode == "foot":
                            self.assertEqual(trip["ferryWait"], 0)
                        if not trip["minutes"]:
                            self.assertEqual((origin, site), ("ST-0516", "MK-001"))
                        else:
                            self.assertGreater(trip["metres"], 0)
        for s in self.country["sites"]:
            key = f"{s['settlementId']}/{s['id']}/dry/foot"
            self.assertEqual(self.trips[key]["status"], "reachable", key)

    def test_family_walks_use_local_streets(self):
        for season in ("dry", "rainy"):
            walk = self.trips[f"HH-0000009/HF-006/{season}/foot"]
            self.assertEqual(walk["status"], "reachable")
            self.assertTrue(500 < walk["metres"] < 800)

        home = "HH-0000001"
        for site in ("SC-001", "HF-002"):
            dry, rain = (
                self.trips[f"{home}/{site}/{season}/foot"]
                for season in ("dry", "rainy")
            )
            self.assertGreater(rain["minutes"], dry["minutes"])
            self.assertGreater(len(dry["path"]), 1)
            if site == "SC-001":
                self.assertTrue(160 < dry["metres"] < 500)
            else:
                self.assertTrue(1200 < dry["metres"] < 2200)

    def test_mixed_network_and_costs(self):
        network = json.loads((DATA / "network.json").read_text())
        self.assertEqual(set(network["offNetwork"]), {"ST-0542", "ST-0737"})
        for key, trip in self.trips.items():
            origin, site, season, mode = key.split("/")
            if trip["status"] != "reachable":
                if mode == "mixed":
                    self.assertEqual(trip["status"], "off-network")
                    self.assertTrue(
                        origin in network["offNetwork"] or site == "PS-009", key
                    )
                continue
            edges = [network["edges"][abs(ref) - 1] for ref in trip["path"]]
            column = ("dry", "rainy").index(season)
            minutes = sum(edge[mode][column] for edge in edges)
            self.assertEqual(
                trip["minutes"], max(1, round(minutes)) if edges else 0, key
            )
            # Sequential and compensated sums can round half metres differently.
            self.assertAlmostEqual(
                trip["metres"],
                sum(edge["metres"] for edge in edges),
                delta=0.500001,
                msg=key,
            )
            self.assertEqual(
                trip["ferryWait"], sum(edge["wait"][column] for edge in edges), key
            )

    def test_islands_local_outreach_and_rain(self):
        for season, wait in (("dry", 25), ("rainy", 65)):
            for origin, site in (("HH-0000003", "BK-006"), ("HH-0000001", "HF-012")):
                key = f"{origin}/{site}/{season}/"
                self.assertEqual(self.trips[key + "mixed"]["ferryWait"], wait)
                self.assertEqual(self.trips[key + "foot"]["status"], "unreachable")
            self.assertEqual(
                self.trips[f"ST-0542/PS-009/{season}/foot"]["status"], "reachable"
            )
            self.assertEqual(
                self.trips[f"ST-0542/HF-002/{season}/mixed"]["status"], "off-network"
            )
            self.assertEqual(
                self.trips[f"ST-0737/SC-001/{season}/foot"]["status"], "off-network"
            )

    def test_export(self):
        with (DATA / "facility-travel.csv").open(
            encoding="utf-8", newline=""
        ) as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), len(self.trips))
        for row in rows:
            key = "/".join(row[k] for k in ("originId", "siteId", "season", "mode"))
            record = self.trips[key]
            for field in ("status", "minutes", "metres", "ferryWait"):
                self.assertEqual(
                    row[field], "" if record[field] is None else str(record[field])
                )
