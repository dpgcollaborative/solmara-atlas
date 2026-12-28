"""Pedestrian pilot topology, access and routing regressions."""

import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mobility_graph as graph
from mobility_route import solve


class Routing(unittest.TestCase):
    def setUp(self):
        self.data = dict(
            nodes=[[0, 0, 0], [4, 0, 1], [2, 12, 0.5], [3, 12, 0.5]],
            edges=[
                [0, 1, "flight", "a", 5, 25, 1.3, 7, 1, 1, 0, 0, 0],
                [0, 2, "ramp", "b", 13, 4, 1.4, 0, 1, 1, 1, 0, 2],
                [2, 3, "landing", "c", 1, 0, 1.4, 0, 1, 1, 1, 0, 2],
                [3, 1, "ramp", "d", 13, 4, 1.4, 0, 1, 1, 1, 0, 2],
            ],
        )

    def test_detour_and_direction(self):
        def at(profile, upgrade=False, back=False):
            return solve(self.data, 1, profile, "dry", upgrade, back)

        self.assertEqual(at("chair").status[0], 3)
        self.assertEqual(at("chair", True).status[0], 0)
        self.assertEqual(at("rest", True).next_node[0], 2)
        self.assertEqual(at("walk", True).next_node[0], 1)
        self.assertGreater(at("walk").seconds[0], at("walk", False, True).seconds[0])

    def test_unknown_never_assumed_clear(self):
        self.data["edges"][1][6] = None
        route = solve(self.data, 1, "chair", "dry", True)
        self.assertEqual(route.status[0], 2)
        self.assertTrue(np.isfinite(route.seconds[0]))

    def test_no_phantom_costs(self):
        self.data["edges"][0][11] = 2
        route = solve(self.data, 1, "walk", "storm", False)
        self.assertEqual(route.status[0], 3)
        self.assertEqual(route.next_node[0], -1)
        self.assertTrue(np.isinf(route.seconds[0]))

    def test_geometric_dedup(self):
        import shapely as s

        lines = s.linestrings([[[0, 0], [2, 0]], [[1, 0], [2, 0]], [[1, -1], [1, 1]]])
        xy, pairs = graph.node_lines(lines)
        self.assertEqual(len(xy), 5)
        self.assertEqual(len(pairs), 4)
        self.assertEqual(len(set(tuple(sorted(i)) for i in pairs)), 4)

    def test_highland_breaks(self):
        xy = np.array([[0.0, 0.0], [8.0, 0.0], [12.0, 0.0]])
        points, pairs, _ = graph.subdivide(
            xy, np.array([[0, 1], [1, 2]]), np.array(["a", "b"], object), 2, (1, 2)
        )
        self.assertIn([1, 2], pairs.tolist())
        self.assertEqual(len(pairs), 5)
        self.assertEqual(len(points), 6)


if __name__ == "__main__":
    unittest.main()
