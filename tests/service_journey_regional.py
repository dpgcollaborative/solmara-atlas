"""Compare the public interchange graph with G2, including the two ferry routes."""

import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data/reference"
sys.path[:0] = [str(ROOT / "scripts"), str(REFERENCE)]
import service_journey_regional as regional  # noqa: E402
import mobility_n_data  # noqa: E402
from g2_transport import Router  # noqa: E402


class Regional(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.router = Router(REFERENCE / "solmara.gpkg")
        raw = regional.build(REFERENCE)
        cls.network = json.loads(json.dumps(raw, allow_nan=False))
        cls.edges = cls.network["edges"]
        cls.places = cls.network["places"]

    def test_public_graph_matches_local_stops(self):
        public = {
            key
            for key, edge in self.router.edges.items()
            if edge["kind"] != "approach" and not edge.get("parent_id")
        }
        self.assertEqual(len(self.edges), len(public))
        self.assertEqual({edge["id"] for edge in self.edges}, public)
        locations = {}
        for edge in self.edges:
            self.assertIsInstance(edge["name"], str)
            self.assertIsInstance(edge["ferry"], str)
            self.assertTrue(all(isinstance(v, bool) for v in edge["vehicle"]))
            for k, point in (("a", edge["xy"][0]), ("b", edge["xy"][-1])):
                other = locations.setdefault(edge[k], point)
                self.assertLess(math.dist(point, other), 0.001)
        places = mobility_n_data.catalogue(ROOT / "data/mobility-national")
        self.assertEqual(self.places.keys(), places.keys())
        for place, node in self.places.items():
            xy = places[place]["x"], places[place]["y"]
            self.assertLess(math.dist(locations[node], xy), 0.001, place)

    def test_all_place_pairs(self):
        for mode in ("walk", "mixed"):
            for weather, season in (("dry", "dry"), ("rain", "rainy")):
                for origin in self.places:
                    oracle = self.router.targets([origin], mode, season)
                    routes = regional.paths(self.network, origin, mode, weather)
                    self.assertEqual(routes.keys(), self.places.keys() & oracle.keys())
                    for destination, trip in routes.items():
                        minutes, metres, wait, _ = oracle[destination]
                        expected = (minutes * 60, metres, wait * 60)
                        actual = trip["seconds"], trip["metres"], trip["wait"]
                        self.assertLess(math.dist(actual, expected), 1e-6)

    def test_two_sailings_and_signed_return(self):
        origin, destination = "ST-0187", "LC-030310-01"
        there = regional.paths(self.network, origin, "mixed", "rain")[destination]
        back = regional.paths(self.network, destination, "mixed", "rain")[origin]
        self.assertEqual(there["edges"], [-i for i in reversed(back["edges"])])
        self.assertEqual(there["wait"], (25 + 65) * 60)
        node = self.places[origin]
        seconds = 0
        for signed in there["edges"]:
            self.assertNotEqual(signed, 0)
            edge = self.edges[abs(signed) - 1]
            a, b = (edge["a"], edge["b"]) if signed > 0 else (edge["b"], edge["a"])
            self.assertEqual(node, a)
            node = b
            seconds += edge["mixed"][1]
        self.assertEqual(node, self.places[destination])
        self.assertEqual(there["seconds"], seconds)

    def test_storm_and_explicit_closures(self):
        origin = "ST-0271"
        for weather, closed in (
            ("storm", ()),
            ("rain", ("FR-01",)),
            ("rain", ("FR-02",)),
        ):
            blocked = ("FR-01", "FR-02") if weather == "storm" else closed
            oracle = self.router.targets([origin], "mixed", "rainy", blocked)
            trips = regional.paths(self.network, origin, "mixed", weather, closed)
            self.assertEqual(trips.keys(), self.places.keys() & oracle.keys())
            self.assertAlmostEqual(
                trips["ST-0904"]["seconds"], oracle["ST-0904"][0] * 60
            )
        trip = regional.paths(self.network, origin, "walk", "dry")["ST-0904"]
        last = self.edges[abs(trip["edges"][-1]) - 1]
        for a, b in [(origin, "ST-0904"), ("ST-0904", origin)]:
            routes = regional.paths(self.network, a, "walk", "dry", [last["id"]])
            self.assertNotIn(b, routes)

    def test_shared_stop_and_unknown_inputs(self):
        origin = "ST-0516"
        shared = self.network | {"places": self.places | {"alias": self.places[origin]}}
        trip = regional.paths(shared, origin, "walk", "dry")["alias"]
        self.assertEqual(trip, dict(seconds=0, metres=0, wait=0, edges=[]))
        for args in [
            ("MK-001", "walk", "dry"),
            (origin, "drive", "rain"),
            (origin, "mixed", "rainy"),
            (origin, "mixed", "rain", ["FR-00"]),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                regional.paths(self.network, *args)


if __name__ == "__main__":
    unittest.main()
