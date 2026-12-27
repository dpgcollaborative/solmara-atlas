"""National settlement patterns and integration with the field edition."""

from contextlib import closing
from pathlib import Path
import sys
import unittest

import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from growth_national import REGISTER, FIELD, profile, field_inputs, pilot_edges
from growth_build import read
from growth_model import opening_dates, trim
from address_build import rows


class Rollout(unittest.TestCase):
    def test_isolated_unsupplied_component(self):
        from growth_model import served_network

        streets = [s.LineString([(x, 0), (x + 100, 0)]) for x in (0, 100, 300)]
        self.assertEqual(served_network(streets, [s.Point(5, 2)]), streets[:2])
        self.assertEqual(served_network([], [s.Point(5, 2)]), [])

    def test_slope_screen_uses_transformed_roof(self):
        import numpy as np
        from growth_model import grow, place_geometry

        roof = s.Point(4, 3)
        p = grow(
            "ST-0511",
            s.box(0, 0, 500, 500),
            [],
            [s.Point(50, 50)],
            [s.box(-11, -9, 11, 9)],
            [s.Point(0, -9)],
            np.array([1950]),
            scale=np.array([0.81]),
            roof_centres=np.array([[4.0, 3.0]]),
            suitable=lambda xy: xy[:, 0] > 280,
        )[0]
        self.assertGreater(place_geometry(roof, p).x, 280)

    def test_compact_yard(self):
        from growth_model import scales, place_geometry, grow
        import numpy as np

        plots = [s.box(-11, -9, 11, 9)] * 3
        size = scales(plots, 3000, [96, 180, 210], [200, 200, 200])
        self.assertTrue(0.7 < size[0] < size[1] <= size[2] == 1)
        self.assertGreaterEqual(200 * size[1] ** 2, 180 - 1e-6)
        domain = s.box(0, 0, 500, 500)
        gate = s.Point(0, -9)
        result = grow(
            "ST-0511",
            domain,
            [],
            [s.Point(200, 100)],
            plots,
            [gate] * 3,
            np.array([1950, 1970, 2010]),
            scale=size,
        )
        for i, p in enumerate(result):
            moved = place_geometry(plots[i], p)
            self.assertAlmostEqual(moved.area, plots[i].area * size[i] ** 2)
            self.assertLess(moved.boundary.distance(place_geometry(gate, p)), 1e-6)
        self.assertTrue(all(scales(plots, 8000, [48] * 3, [140] * 3) == 1))

    def test_inland(self):
        p = {"zone": "coastal-fishing", "households": 60}
        self.assertNotEqual(profile(p, 200, 8).style, profile(p, 5000, 350).style)
        self.assertFalse(profile(p, 200, 8).foot)
        self.assertEqual(profile(p, 5000, 350).style, "Inland gardens")
        self.assertTrue(profile(dict(p, zone="outer-island"), 200, 8).foot)
        self.assertTrue(profile(dict(p, zone="remote-highland"), 2300, 450).foot)

    def test_tiny(self):
        self.assertEqual(opening_dates([], [], [], []), [])
        self.assertEqual(len(trim([], [], [], 0.5)), 0)

    def test_inputs(self):
        with closing(read(REGISTER)) as db:
            places = list(rows(db, "localities"))
            self.assertEqual(len(places), 415)
            self.assertEqual(sum(r["residents"] for r in places), 1318200)
            self.assertEqual(sum(profile(r, 100, 10).foot for r in places), 59)
        self.assertTrue((FIELD / "solmara.gpkg").exists())
        self.assertTrue(
            {"2026.8", "2026.8-A3", "2026.8-H2", "2026.7-G1"} <= set(field_inputs())
        )

    def test_missing_edge(self):
        roads = {"north": s.LineString([(0, 0), (0, 10)])}
        self.assertEqual(pilot_edges(roads, [("retired", s.Point(0, 4))]), ["north"])
        with self.assertRaisesRegex(ValueError, "endpoint"):
            pilot_edges(roads, [("retired", s.Point(5, 4))])


if __name__ == "__main__":
    unittest.main()
