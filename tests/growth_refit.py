"""An angled yard may contain a full building, never a clipped sliver."""

from pathlib import Path
import sys
import unittest
import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from growth_refit import clipped, fit


class Refit(unittest.TestCase):
    def test_island_road(self):
        old = s.Polygon([(24.7, -7.5), (9.7, 23.3), (0, 0), (23.7, -9.9)])
        gate = s.Point(-1.3, -0.5)
        self.assertTrue(clipped(old))
        yard = old.buffer(2, join_style="bevel")
        house, door = fit(old, yard, gate, 0)
        self.assertGreater(house.area, old.area * 0.75)
        self.assertLessEqual(len(house.exterior.coords), 9)
        self.assertTrue(yard.contains(house))
        self.assertFalse(clipped(house))
        self.assertLess(house.boundary.distance(door), 1e-6)
        self.assertFalse(s.LineString([gate, door]).intersects(house.buffer(-0.001)))
        self.assertGreater(
            door.distance(s.MultiPoint(list(house.exterior.coords))), 0.7
        )

    def test_capacity(self):
        old = s.Polygon([(0, 0), (24, 0), (9, 14)])
        yard = old.buffer(2, join_style="bevel")
        g, door = fit(old, yard, s.Point(-1, 0), 144)
        self.assertGreaterEqual(g.area, 144)
        self.assertTrue(yard.covers(g))
        self.assertFalse(clipped(g))
        self.assertTrue(
            np.allclose(
                door.coords[0], fit(old, yard, s.Point(-1, 0), 144)[1].coords[0]
            )
        )
        with self.assertRaises(ValueError):
            fit(old, yard, s.Point(-1, 0), 1000)

    def test_inset_wing(self):
        self.assertFalse(clipped(s.box(0, 0, 10, 9) - s.box(6, 5, 12, 10)))
        self.assertFalse(clipped(s.Polygon([(0, 0), (10, 0.03), (10, 9), (0, 9)])))


if __name__ == "__main__":
    unittest.main()
