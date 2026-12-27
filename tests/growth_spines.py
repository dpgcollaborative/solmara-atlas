"""Spatial checks for proposed local streets, in projected metres."""

from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as s
from shapely.prepared import prep

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from growth_spines import spines  # noqa: E402


def hill(x, y):
    return y * 0.24 + 0.00009 * (x - 500) ** 2


def flat(x, y):
    return np.zeros_like(x)


class TestSpines(unittest.TestCase):
    def setUp(self):
        self.land = s.box(0, 0, 1000, 1000)
        self.road = s.LineString([(-50, 390), (450, 480), (1010, 495)])
        self.roots = [s.Point(530, 420), s.Point(660, 300)]

    def test_pilots(self):
        for key in ["ST-0516", "ST-0907", "ST-0739", "ST-0904", "ST-0649", "ST-0012"]:
            with self.subTest(key=key):
                urban = key in ("ST-0649", "ST-0012")
                roads = [] if key == "ST-0904" else [self.road]
                lines = spines(key, self.land, roads, self.roots, hill, 614)
                length = sum(g.length for g in lines)
                density = length * 1000 / self.land.area
                self.assertGreaterEqual(density, 23 if urban else 16)
                self.assertLessEqual(density, 33 if urban else 24)
                self.assertTrue(all(g.length > 10 and g.is_simple for g in lines))
                self.assertGreater(max(g.length for g in lines), 325)
                self.assertLess(s.distance(lines, self.roots[0]).min(), 22)
                union = s.union_all(lines)
                self.assertAlmostEqual(union.length, length)
                self.assertTrue(self.land.covers(union))
                self.assertEqual(len(s.get_parts(union.buffer(0.5))), 1)
                if roads:
                    self.assertTrue(union.intersects(self.road))
                if urban:
                    self.assertGreater(
                        len(s.get_parts(s.polygonize(s.get_parts(union)))), 80
                    )
                if key == "ST-0904":
                    changes = sum(
                        abs(np.diff(hill(*s.get_coordinates(g).T))).sum() for g in lines
                    )
                    self.assertLess(changes / length, 0.105)

    def test_preserve_islands_and_exclusions(self):
        green = s.box(180, 400, 460, 750)
        water = s.box(580, -1, 630, 1100)
        reserve = self.land - green - water - self.roots[0].buffer(30)
        roots = [*self.roots, s.Point(2000, -800)]
        roads = [self.road]
        lines = spines("ST-0516", prep(reserve), roads, roots, flat, 391)
        self.assertTrue(s.covers(reserve, lines).all())
        self.assertTrue(all(s.intersects(p, lines).any() for p in reserve.geoms))
        self.assertEqual(lines, spines("ST-0516", reserve, roads, roots, flat, 391))
        self.assertNotEqual(lines, spines("ST-0516", reserve, roads, roots, flat, 392))

    def test_missing_elevations_and_centres(self):
        def unknown(x, y):
            return np.full_like(x, np.nan)

        self.assertEqual(spines("ST-0739", s.Polygon(), [], [], unknown, 17), [])
        land = s.box(120, 310, 340, 480)
        lines = spines("ST-0739", land, [], [], unknown, 17)
        self.assertTrue(lines)
        self.assertTrue(s.covers(land, lines).all())

    def test_existing_houses_need_bends(self):
        x, y = np.meshgrid(np.arange(20, 1000, 40), np.arange(20, 1000, 40))
        walls = s.box(x - 9, y - 10, x + 9, y + 10)
        land = self.land - s.union_all(walls)
        lines = spines("ST-0516", land, [self.road], self.roots, flat, 204)
        self.assertTrue(s.covers(land, lines).all())
        self.assertTrue(s.is_simple(lines).all())
        self.assertGreater(sum(g.length for g in lines) * 1000 / land.area, 16)
        self.assertGreater(max(g.length for g in lines), 325)

    def test_isolated_fragments_cannot_share_a_path(self):
        land = s.union_all([s.box(0, 0, 25, 25), s.box(800, 900, 825, 925)])
        self.assertEqual(
            spines("ST-0904", land, [], [s.Point(12, 12), s.Point(812, 912)], flat, 47),
            [],
        )


if __name__ == "__main__":
    unittest.main()
