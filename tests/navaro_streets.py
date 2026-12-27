"""The Navaro street study must never take a shortcut through a yard."""

import sys
import unittest
from pathlib import Path
import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import navaro_streets as streets


class TestStreets(unittest.TestCase):
    def test_planned_cross_streets_snap_to_the_network_and_one_another(self):
        lanes = [
            s.LineString([[0, -50], [0, 50]]),
            s.LineString([[160, -50], [160, 50]]),
        ]
        links = [[(0, -35), (160, -35)], [(0, 35), (160, 35)], [(81, -35), (81, 35)]]
        land = s.box(-5, -55, 165, 55)
        parts = streets.boulevards(lanes, links, [], land)
        self.assertEqual(len(parts), 3)
        blocks = s.get_parts(s.polygonize(s.get_parts(s.union_all(lanes + parts))))
        self.assertEqual(len(blocks), 2)
        self.assertAlmostEqual(sum(s.area(blocks)), 160 * 70)
        for bad in ([[(80, 1), (161, 2)]], [[(0, 70), (160, 70)]]):
            with self.assertRaisesRegex(ValueError, "connect"):
                streets.boulevards(lanes, bad, [], land)
        with self.assertRaisesRegex(ValueError, "protected"):
            streets.boulevards(lanes, links, [s.box(79, 20, 90, 25)], land)
        with self.assertRaisesRegex(ValueError, "protected"):
            streets.boulevards(lanes, links, [], s.box(-5, -20, 165, 40))

    def test_links_keep_the_same_junctions_around_a_protected_courtyard(self):
        lots = [s.box(18, -8, 40, 9), s.box(15, 14, 47, 19)]
        route = streets.thread_lane(
            np.array([0.0, 0.0]), np.array([60.0, 0.0]), s.STRtree(lots)
        )
        self.assertTrue(route.is_simple)
        self.assertEqual(list(route.coords)[0], (0, 0))
        self.assertEqual(list(route.coords)[-1], (60, 0))
        self.assertLess(route.length, 80)
        for lot in lots:
            self.assertGreater(route.distance(lot), 0.55)
        self.assertTrue(
            s.equals_exact(
                route,
                streets.thread_lane(
                    np.array([0.0, 0.0]), np.array([60.0, 0.0]), s.STRtree(lots)
                ),
                0,
            )
        )

    def test_open_lanes_are_straight_and_blocked_routes_are_rejected(self):
        start = np.array([4.0, 7.0])
        end = np.array([54.0, 27.0])
        self.assertEqual(len(streets.thread_lane(start, end, s.STRtree([])).coords), 2)
        self.assertIsNone(
            streets.thread_lane(start, end, s.STRtree([s.box(24, -80, 33, 105)]))
        )

    def test_a_link_ends_on_a_street_and_cannot_pave_an_existing_walk(self):
        lanes = [s.LineString([[0, 0], [10, 0]]), s.LineString([[75, -30], [75, 30]])]
        proposed = streets.connect(lanes, [(10.0, 0.0), (74.0, 7.0)], s.STRtree([]))
        self.assertLess(proposed.distance(lanes[0]), 0.001)
        self.assertLess(proposed.distance(lanes[1]), 0.001)
        self.assertIsNone(
            streets.connect(lanes, [(0.0, 0.0), (10.0, 0.0)], s.STRtree([]))
        )
        self.assertIsNone(
            streets.connect(lanes, [(35.0, 8.0), (75.0, 0.0)], s.STRtree([]))
        )
        self.assertIsNone(
            streets.connect(
                lanes, [(10.0, 0.0), (75.0, 0.0)], s.STRtree([s.box(41, -80, 54, 112)])
            )
        )


if __name__ == "__main__":
    unittest.main()
