"""Illustrated links stay in occupied blocks, between existing centrelines."""

import sys
import unittest
from pathlib import Path

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from settlement_links import links


class TestLinks(unittest.TestCase):
    def setUp(self):
        self.lines = np.array([s.LineString([(x, -64), (x, 64)]) for x in (0, 60)])
        self.lots = [
            s.box(x, y, x + 12, y + 15) for x in (6, 22, 38) for y in (-40, -20, 5, 25)
        ]

    def plan(
        self, kinds=("road", "lane"), style="Market streets", people=5600, barriers=()
    ):
        return links(self.lines, kinds, self.lots, barriers, style, people)

    def test_infill_is_spaced_reproducible_and_connected(self):
        result = self.plan()
        self.assertEqual(result, self.plan())
        self.assertIn("lane", [kind for kind, _ in result])
        for i, (_, line) in enumerate(result):
            self.assertLess(line.length, 61)
            self.assertGreater(min(s.distance(line, self.lots)), 1.1)
            for x in (0, -1):
                self.assertAlmostEqual(
                    min(s.distance(s.get_point(line, x), self.lines)), 0
                )
            for _, other in result[:i]:
                self.assertGreater(line.distance(other), 24)

    def test_narrow_passages_and_small_or_steep_places_are_pedestrian(self):
        for result in (
            self.plan(style="Hillside paths"),
            self.plan(people=280),
            self.plan(kinds=["road", "path"]),
            self.plan(barriers=[s.box(25, -70, 30, -2), s.box(25, 2, 30, 70)]),
        ):
            self.assertTrue(result)
            self.assertEqual({k for k, _ in result}, {"path"})

    def test_neighbourhood_shortcuts_do_not_all_become_motor_streets(self):
        self.lines = [s.LineString([(x, -64), (x, 64)]) for x in range(0, 360, 60)]
        self.lots = [
            s.box(x + base, y, x + base + 12, y + 15)
            for base in range(0, 300, 60)
            for x in (6, 22, 38)
            for y in range(-60, 60, 20)
        ]
        result = self.plan(kinds=["lane"] * len(self.lines))
        self.assertEqual({k for k, _ in result}, {"path", "lane"})

    def test_no_extra_crossing_in_the_first_metres_from_a_junction(self):
        self.lines = [*self.lines, s.LineString([(1, -3), (1, 3)])]
        result = self.plan(
            kinds=["road", "lane", "jetty"],
            barriers=[s.box(25, -70, 30, -2), s.box(25, 2, 30, 70)],
        )
        for _, line in result:
            self.assertFalse(any(s.crosses(line, self.lines)))

    def test_no_crossing_or_duplicate_even_if_the_endpoints_are_clear(self):
        self.assertFalse(self.plan(barriers=[s.box(29, -70, 30, 70)]))
        self.assertFalse(self.plan(kinds=["road", "jetty"]))
        self.lots = []
        self.assertFalse(self.plan())
        self.lots = [s.box(230, i, 238, i + 10) for i in range(-50, 50, 12)]
        self.assertFalse(self.plan())
        self.lines = [
            s.LineString([(0, 0), (200, 0)]),
            s.LineString([(30, 0), (90, 0)]),
        ]
        self.assertFalse(self.plan())


if __name__ == "__main__":
    unittest.main()
