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

    def test_ticket_office_uses_the_foot_approach_to_the_ferry(self):
        edges = json.loads((DATA / "network.json").read_text())["edges"]
        for season in ("dry", "rainy"):
            trip = self.trips[f"ST-0739/TR-001/{season}/mixed"]
            parts = [edges[abs(key) - 1] for key in trip["path"]]
            vessel = next(i for i, edge in enumerate(parts) if edge["ferry"])
            landed = parts[vessel + 1 :]
            self.assertEqual(
                [edge["kind"] for edge in landed], ["terminal_link", "approach"]
            )
            self.assertLess(sum(edge["metres"] for edge in landed), 80)
            self.assertEqual(landed[-1]["name"], "TR-001")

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


class GeographyTrips(unittest.TestCase):
    def test_regional_outcomes_and_service_assignments(self):
        def rows(path):
            with path.open(encoding="utf-8", newline="") as stream:
                return {row["travelId"]: row for row in csv.DictReader(stream)}

        def features(name):
            document = json.loads((ROOT / "data/context" / name).read_text())
            return {f["properties"]["travelId"]: f for f in document["features"]}

        source = rows(ROOT / "data/source/services/travel-times.csv")
        table = rows(ROOT / "data/context/travel-times.csv")
        times = features("travel-times.geojson")
        routes = features("travel-routes.geojson")
        self.assertEqual(len(table), 396)
        self.assertEqual(table.keys(), source.keys())
        self.assertEqual(times.keys(), table.keys())
        self.assertEqual(
            set(routes), {k for k, r in table.items() if r["minutes"] not in ("", "0")}
        )
        for key, row in table.items():
            self.assertEqual(row["destinationId"], source[key]["destinationId"], key)
            for field in ("status", "ferryRouteId", "ferryWaitMinutes"):
                self.assertEqual(row[field], source[key][field], key)
            values = times[key]["properties"]
            for field, value in values.items():
                self.assertEqual(row[field], "" if value is None else str(value), key)
            if row["minutes"] in ("", "0"):
                self.assertNotIn(key, routes)
                continue
            route = routes[key]
            coords = route["geometry"]["coordinates"]
            self.assertEqual(coords[0], times[key]["geometry"]["coordinates"])
            properties = route["properties"]
            durations = properties["segmentMinutes"]
            self.assertEqual(len(durations), len(coords) - 1)
            self.assertTrue(all(value > 0 for value in durations), key)
            wait = values["ferryWaitMinutes"] or 0
            self.assertEqual(round(sum(durations) + wait), values["minutes"], key)
            if values["mode"] == "ferry":
                i, j = properties["sailing"]
                self.assertTrue(0 <= i < j <= len(durations), key)
                self.assertGreater(wait, 0)
            else:
                self.assertNotIn("sailing", properties)
            self.assertEqual({k: properties[k] for k in values}, values)

    def test_network_preserves_each_regional_edge_and_cost(self):
        import sqlite3
        from collections import defaultdict
        from contextlib import closing

        from scripts.simulate_access import SEASONS, travel_cost

        network = json.loads((DATA / "network.json").read_text())
        parts = defaultdict(list)
        for edge in network["edges"]:
            if edge["edgeId"]:
                parts[edge["edgeId"]].append(edge)
            elif edge["kind"] == "approach":
                self.assertLessEqual(
                    edge["metres"], 410 if edge["name"] == "AG-003" else 400
                )
                self.assertEqual(edge["foot"], edge["mixed"])
        package = ROOT / "data/geography/solmara.gpkg"
        with closing(sqlite3.connect(package.as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            regional = {
                e["edge_id"]: e for e in db.execute("SELECT * FROM transport_edges")
            }
        self.assertEqual(parts.keys(), regional.keys())
        for key, edges in parts.items():
            self.assertAlmostEqual(
                sum(e["metres"] for e in edges), regional[key]["length_m"], places=4
            )
            for i, season in enumerate(SEASONS):
                for mode, option in (("foot", "foot"), ("mixed", "ferry")):
                    cost = travel_cost(regional[key], season, option)
                    if cost is None:
                        self.assertTrue(all(e[mode][i] is None for e in edges))
                    else:
                        self.assertAlmostEqual(
                            sum(e[mode][i] for e in edges), cost[0], places=5
                        )
                        self.assertEqual(sum(e["wait"][i] for e in edges), cost[2])

    def test_vestrel_wet_season_office_choice(self):
        with (ROOT / "data/context/travel-times.csv").open() as stream:
            wet = next(
                r
                for r in csv.DictReader(stream)
                if r["travelId"] == "ST-0272/office/rainy/foot"
            )
        # The full directory adds Vestrel's own permanent civil counter.
        self.assertEqual(wet["destinationId"], "CR-005")
        self.assertEqual(wet["minutes"], "0")

    def test_all_facility_outcomes_and_waits_survive_the_rebuild(self):
        from scripts.build_travel import build

        source = json.loads((ROOT / "data/source/network-2026.4.json").read_text())
        country = json.loads((DATA / "map.json").read_text())
        expected = build(source, country)["trips"]
        actual = json.loads((DATA / "travel.json").read_text())["trips"]
        self.assertEqual(expected.keys(), actual.keys())
        for key, trip in expected.items():
            for field in ("status", "ferryWait"):
                self.assertEqual(actual[key][field], trip[field], key)
