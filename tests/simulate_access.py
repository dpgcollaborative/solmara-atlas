"""Check simulations against a national GeoPackage supplied on the CLI."""

import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import simulate_access

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "simulate_access.py"


class RoutingTests(unittest.TestCase):
    def test_fastest_prefers_minutes_over_length(self):
        land = {"kind": "alignment"}
        graph = {
            "A": [("B", land, (5, 2000, 0)), ("C", land, (2, 1500, 0))],
            "C": [("B", land, (2, 1300, 0))],
        }
        cost, path = simulate_access.fastest(graph, "A", "B", False)
        self.assertEqual(cost, (4, 2800, 0))
        self.assertEqual([node for node, _ in path], ["C", "B"])

    def test_ferry_mode_walks_closed_roads_and_pays_wait_once(self):
        edge = {
            "kind": "alignment",
            "class": "local road",
            "length_m": 3000,
            "rainy_road": 0,
            "rainy_ferry": 1,
            "rainy_ferry_kmh": 3,
            "rainy_wait_min": 0,
        }
        cost = simulate_access.travel_cost
        self.assertIsNone(cost(edge, "rainy", "road"))
        self.assertEqual(cost(edge, "rainy", "ferry"), (60, 3000, 0))
        edge.update(rainy_road=1, rainy_ferry_kmh=18)
        self.assertEqual(cost(edge, "rainy", "ferry"), (10, 3000, 0))
        edge.update(
            kind="ferry", ferry_id="FR-01", rainy_wait_min=25, rainy_ferry_kmh=12
        )
        self.assertEqual(cost(edge, "rainy", "ferry"), (40, 3000, 25))

    def test_negative_costs_cannot_enter_dijkstra(self):
        edge = {
            "kind": "alignment",
            "class": "causeway",
            "length_m": -1,
            "dry_road": 1,
            "dry_road_kmh": 25,
            "dry_wait_min": 0,
        }
        with self.assertRaisesRegex(ValueError, "length"):
            simulate_access.travel_cost(edge, "dry", "road")
        edge.update(length_m=500, dry_wait_min=-1)
        with self.assertRaisesRegex(ValueError, "wait"):
            simulate_access.travel_cost(edge, "dry", "road")
        edge.update(dry_wait_min=0, dry_road_kmh=0)
        with self.assertRaisesRegex(ValueError, "speed"):
            simulate_access.travel_cost(edge, "dry", "road")


class AccessTests(unittest.TestCase):
    def run_trip(
        self, start, end, mode, season="dry", close=None, error=None, directions=False
    ):
        args = [
            sys.executable,
            SCRIPT,
            PACKAGE,
            start,
            end,
            "--mode",
            mode,
            "--season",
            season,
        ]
        if close:
            args.extend(["--close", close])
        if directions:
            args.append("--directions")
        command = subprocess.run(args, text=True, capture_output=True)
        if error:
            self.assertEqual(command.returncode, 2, command.stderr)
            self.assertIn(error, command.stderr)
            self.assertEqual(command.stdout, "")
            return
        self.assertEqual(command.returncode, 0, command.stderr)
        self.assertEqual(command.stderr, "")
        return json.loads(command.stdout)

    def test_west_coast(self):
        pair = ("ST-0325", "ST-0238")  # Osnor to Lydessa
        road = self.run_trip(*pair, "road")
        self.assertAlmostEqual(road["minutes"], 60 * road["km"] / 30, delta=0.01)
        wet = self.run_trip(*pair, "road", "rainy")
        self.assertEqual(wet["status"], "unreachable")
        self.assertIsNone(wet["minutes"])
        walk = self.run_trip(*pair, "foot", "rainy")
        self.assertEqual(walk["edge_ids"], road["edge_ids"])
        self.assertAlmostEqual(walk["minutes"], 60 * road["km"] / 3, delta=0.02)

    def test_marindi_to_navaro_detour(self):
        pair = ("ST-0516", "ST-0649")
        route = self.run_trip(*pair, "road")
        crossing = route["crossing_ids"][0]
        detour = self.run_trip(*pair, "road", close=crossing)
        self.assertGreater(detour["minutes"], route["minutes"])
        self.assertNotIn(crossing, detour["crossing_ids"])
        self.assertEqual(detour["node_ids"][0], route["node_ids"][0])
        self.assertEqual(detour["node_ids"][-1], route["node_ids"][-1])

    def test_orvan_footbridge_outage(self):
        pair = ("ST-0904", "ST-0271")
        with closing(sqlite3.connect(PACKAGE.as_uri() + "?mode=ro", uri=True)) as db:
            crossing, node = db.execute(
                "SELECT crossing_id, node_id FROM crossings WHERE name='Orvan trail'"
            ).fetchone()
        route = self.run_trip(*pair, "foot")
        self.assertIn(node, route["node_ids"])
        self.assertIn(crossing, route["crossing_ids"])
        outage = self.run_trip(*pair, "foot", close=crossing)
        self.assertEqual(outage["status"], "unreachable")
        self.assertEqual(outage["edge_ids"], [])
        self.assertEqual(self.run_trip(*pair, "foot"), route)
        self.assertEqual(self.run_trip(*pair, "road")["status"], "off-network")
        self.assertEqual(self.run_trip(*pair, "ferry")["status"], "unreachable")

    def test_pyr_one_crossing(self):
        pair = ("ST-0739", "ST-0271")
        for season, wait, boat, walking in [("dry", 25, 27, 3), ("rainy", 65, 20, 2)]:
            result = self.run_trip(*pair, "ferry", season)
            self.assertEqual(result["ferry_id"], "FR-02")
            self.assertEqual(result["wait_minutes"], wait)
            self.assertEqual(
                result["node_ids"],
                ["TN-ST-0739", "TN-PT-0739", "TN-PT-0271", "TN-ST-0271"],
            )
            self.assertAlmostEqual(result["km"], 51.17, delta=0.02)
            expected = wait + 60 * (45.548 / boat + 5.622 / walking)
            self.assertAlmostEqual(result["minutes"], expected, delta=0.05)
            reverse = self.run_trip(*reversed(pair), "ferry", season)
            self.assertEqual(reverse["edge_ids"], result["edge_ids"][::-1])
            self.assertEqual(reverse["minutes"], result["minutes"])
        self.assertEqual(self.run_trip(*pair, "foot")["status"], "unreachable")
        self.assertEqual(
            self.run_trip("ST-0739", "ST-0187", "ferry")["status"], "unreachable"
        )

    def test_directions_orient_roads_and_keep_waiting_at_the_departure_port(self):
        for season, wait in (("dry", 25), ("rainy", 65)):
            forward = self.run_trip(
                "ST-0739", "ST-0271", "ferry", season, directions=True
            )
            reverse = self.run_trip(
                "ST-0271", "ST-0739", "ferry", season, directions=True
            )
            self.assertEqual(
                [s["mode"] for s in forward["steps"]], ["foot", "ferry", "foot"]
            )
            crossing = forward["steps"][1]
            self.assertEqual(crossing["name"], "Pyr Ferry")
            self.assertEqual(crossing["from_name"], "Pyr Landing")
            self.assertEqual(crossing["to_name"], "Carrowen Harbour")
            self.assertEqual(crossing["wait_minutes"], wait)
            self.assertEqual(crossing["direction"], "reverse")
            for a, b in zip(forward["steps"], reversed(reverse["steps"]), strict=True):
                self.assertEqual(a["from_node"], b["to_node"])
                self.assertEqual(a["to_node"], b["from_node"])
                self.assertNotEqual(a["direction"], b["direction"])
            self.assertAlmostEqual(
                sum(s["minutes"] for s in forward["steps"]),
                forward["minutes"],
                delta=0.0051,
            )
            self.assertEqual(
                forward["steps"][-1]["elapsed_minutes"], forward["minutes"]
            )
        walk = self.run_trip("ST-0904", "ST-0271", "foot", directions=True)
        self.assertEqual(walk["steps"][0]["name"], "Orvan trail")
        self.assertEqual(
            [s["crossing_id"] for s in walk["steps"] if s["crossing_id"]],
            walk["crossing_ids"],
        )
        lost = self.run_trip("ST-0904", "ST-0271", "road", directions=True)
        self.assertEqual(lost["steps"], [])

    def test_invalid_requests(self):
        self.run_trip("ST-9999", "ST-0271", "foot", error="Unknown settlement")
        self.run_trip(
            "ST-0904", "ST-0271", "foot", close="TC-missing", error="Unknown crossing"
        )


if __name__ == "__main__":
    PACKAGE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
