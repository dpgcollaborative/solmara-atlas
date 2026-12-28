"""Walking links for the illustrative Navaro plan, using synthetic metric plots."""

from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from navaro_paths import approaches  # noqa: E402


class Approaches(unittest.TestCase):
    def check(self, gates, lots, lanes, barriers=(), missing=()):
        source = np.asarray(gates, dtype=float).reshape(-1, 2)
        paths, unresolved = approaches(source.copy(), lots, lanes, barriers)
        self.assertEqual(len(paths), len(source))
        self.assertEqual(unresolved, list(missing))
        for i, path in enumerate(paths):
            if i in missing:
                self.assertEqual(path, [])
                continue
            line = s.LineString(path)
            np.testing.assert_array_equal(line.coords[0], source[i])
            self.assertTrue(line.is_simple)
            self.assertLess(s.distance(s.Point(line.coords[-1]), lanes).min(), 1e-7)
            self.assertLessEqual(line.intersection(lots[i]).length, 0.04)
            for k, shape in enumerate([*lots, *barriers]):
                if i != k:
                    self.assertTrue(line.disjoint(shape))
        return paths

    def test_project_to_nearest_frontage_without_crossing_own_yard(self):
        lanes = [
            s.LineString([(-5, 2), (0, 0), (12, 0)]),
            s.LineString([(-3, 10), (18, 10)]),
        ]
        lots = [s.box(0, 3, 6, 8), s.box(7, 2, 9, 3)]
        paths = self.check([(3, 3.009), (8, 3)], lots, lanes)
        np.testing.assert_allclose(paths[0], [[3, 3.009], [3, 0]])
        np.testing.assert_allclose(paths[1], [[8, 3], [8, 10]])

    def test_passage_around_block_reuses_the_street_end(self):
        lots = [s.box(1, 12, 3, 16), s.box(4, 12, 6, 16)]
        lanes = [s.LineString([(-10, 0), (30, 0)])]
        barriers = [s.box(0, 3, 17, 9)]
        paths = self.check([(2, 12), (5, 12)], lots, lanes, barriers)
        for path in paths:
            self.assertLessEqual(len(path), 5)
            self.assertLess(s.LineString(path).length, 18)
        np.testing.assert_allclose(paths[0][-2:], paths[1][-2:])

    def test_rounded_gate_can_turn_immediately_outside_its_own_wall(self):
        lots = [s.box(0, 0, 20, 6)]
        lanes = [s.LineString([(-7, 10), (27, 10)])]
        paths = self.check([(10, 0.008)], lots, lanes)
        self.assertLess(s.LineString(paths[0]).length, 22)

    def test_narrow_corner_when_the_usual_offset_would_cross_a_wall(self):
        lots = [s.box(-2, 2, 2, 6)]
        walls = [
            s.box(-4, -2, 2, 1.6),
            s.box(2.4, -2, 6, 6),
            s.box(-4, 1.6, -2, 6),
        ]
        lanes = [s.LineString([(-7, -3), (7, -3)])]
        paths = self.check([(0, 2)], lots, lanes, walls)
        self.assertLess(s.LineString(paths[0]).length, 8)

    def test_rounded_gate_cannot_pass_through_another_plot(self):
        lots = [s.box(-2, 2, 2, 4), s.box(-1, 1, 1, 2.003)]
        lanes = [s.LineString([(-5, 0), (5, 0)])]
        self.check([(0, 2), (0, 1)], lots, lanes, missing=[0])

    def test_surrounded_gate_stays_unresolved(self):
        self.check(
            [(4, 4)],
            [s.box(3, 4, 5, 5)],
            [s.LineString([(-4, 0), (6, 0)])],
            [s.box(0, 1, 8, 9).difference(s.box(2, 3, 6, 7))],
            missing=[0],
        )

    def test_no_street_or_no_gates(self):
        self.check([(0, 1)], [s.box(-1, 1, 1, 3)], [], missing=[0])
        self.check([], [], [])


if __name__ == "__main__":
    unittest.main()
