"""Regression checks for a chronological, constrained allocation of existing homes."""

import sys
import unittest
from pathlib import Path
import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from growth_model import grow, cohort, place_geometry, protect  # noqa: E402


class Growth(unittest.TestCase):
    def test_round_a_neighbours_garden(self):
        from growth_model import join_visible

        starts = [(s.Point(-2, 0), s.Point(0, 0)), (s.Point(6, 1), s.Point(5, 1))]
        paths = [None, ("r", s.LineString([(6, 1), (5, 1), (5, 4)]))]
        yard = s.box(1, -3, 4, 2)
        join_visible(starts, paths, s.box(-3, -5, 9, 6), [], [yard])
        self.assertIsNotNone(paths[0])
        self.assertFalse(paths[0][1].intersects(yard))
        self.assertEqual(list(paths[0][1].coords)[:2], [(-2, 0), (0, 0)])
        paths[0] = None
        join_visible(starts, paths, s.box(-3, -5, 9, 6), [yard], [s.box(7, 3, 8, 4)])
        self.assertIsNotNone(paths[0])
        self.assertFalse(paths[0][1].intersects(yard))

    def test_stranded_gate(self):
        from growth_model import join_visible

        starts = [(s.Point(-2, 0), s.Point(0, 0)), (s.Point(3, 1), s.Point(4, 1))]
        paths = [None, ("r", s.LineString([(3, 1), (4, 1), (7, 1)]))]
        land = s.box(-5, -5, 20, 20)
        join_visible(starts, paths, land, [s.box(1, -2, 2, 2)])
        self.assertIsNone(paths[0])
        join_visible(starts, paths, land, [])
        self.assertEqual(list(paths[0][1].coords), [(-2, 0), (0, 0), (4, 1), (7, 1)])

    def test_supply_routes(self):
        from growth_model import opening_dates

        streets = [s.LineString([(0, j), (0, j + 1)]) for j in range(5)]
        roads = [s.LineString([(-1, 0), (1, 0)])]
        self.assertEqual(
            opening_dates(streets, roads, [1980, 1967, 1942, 2024, 2000], [0] * 5),
            [1942, 1942, 1942, 2000, 2000],
        )
        self.assertEqual(
            opening_dates(
                streets, roads, [1980, 1967, 1942, 2024, 2000], [0, 0, 2007, 0, 0]
            ),
            [1967, 1967, 2007, 2007, 2007],
        )

    def test_subdivision(self):
        from growth_model import trim

        roof = s.box(-5, -4, 4, 5)
        store = s.box(-4, 6, -2, 8)
        gate = s.Point(0, -8)
        lot = s.box(-8, -8, 8, 12)
        small = trim([lot], [gate], [[roof, store]], 0.4)[0]
        self.assertTrue(small.covers(roof) and small.covers(store))
        self.assertLess(small.area, lot.area)
        self.assertLess(small.boundary.distance(gate), 0.0001)

    def test_calendar(self):
        self.assertEqual(
            [cohort(y) for y in (1949, 1950, 1979, 1980, 1999, 2000, 2014, 2015, 2025)],
            [0, 1, 1, 2, 2, 3, 3, 4, 4],
        )
        self.assertTrue(protect("ST-0012", "New gardens", "P-test", None, set()))
        self.assertTrue(
            protect(
                "ST-0516", "Orchard quarter", "P-0516-134805", None, {"P-0516-134805"}
            )
        )
        self.assertFalse(protect("ST-0907", "Centre", "P-a", None, set()))

    def test_growth(self):
        area = s.box(0, 0, 500, 500) - s.box(300, 0, 365, 250)
        roads = [s.LineString([(0, 180), (250, 180), (300, 270), (500, 290)])]
        n = 100
        lots = [s.box(-6, -8, 6, 8)] * n
        gates = [s.Point(0, -8)] * n
        years = np.linspace(1930, 2024, n).astype(int)

        def run():
            return grow("ST-0907", area, roads, [s.Point(130, 180)], lots, gates, years)

        result = run()
        new = [place_geometry(g, r) for g, r in zip(lots, result, strict=True)]
        self.assertEqual(len(result), n)
        self.assertTrue(s.covers(area, new).all())
        self.assertTrue((s.distance(new, roads[0]) > 1.99).all())
        self.assertEqual(len(s.STRtree(new).query(new, predicate="intersects")[0]), n)
        self.assertTrue(np.allclose(s.area(new), 192))
        self.assertGreater(sum(r.parent is not None for r in result), 10)
        self.assertTrue(
            all(
                r.parent is None or years[r.parent] < years[i]
                for i, r in enumerate(result)
            )
        )
        self.assertEqual(
            [tuple(r.offset) for r in result], [tuple(r.offset) for r in run()]
        )
        self.assertGreater(len(set(round(r.angle, 1) for r in result)), 8)
        self.assertLess(
            np.median(s.distance(new[:15], s.Point(130, 180))),
            np.median(s.distance(new[-25:], s.Point(130, 180))),
        )

    def test_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "ST-0907"):
            grow(
                "ST-0907",
                s.box(0, 0, 2, 2),
                [s.LineString([(0, 0), (2, 0)])],
                [s.Point(0, 0)],
                [s.box(0, 0, 5, 5)],
                [s.Point(0, 1)],
                np.array([1980]),
            )


if __name__ == "__main__":
    unittest.main()
