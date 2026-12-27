"""Garden court design in metres, including full canopy clearances."""

from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from navaro_gardens import backyards  # noqa: E402


def row(district="residential"):
    gates = np.array([[x, 5] for x in range(10, 970, 20)], float)
    p = SimpleNamespace(
        gates=gates,
        face=np.tile([0.0, 1.0], (len(gates), 1)),
        lots=np.array([s.box(x - 8, y, x + 8, y + 11) for x, y in gates]),
    )
    c = SimpleNamespace(
        district=np.full(len(gates), district),
        locked=np.zeros(len(gates), bool),
        types=np.array(["road"]),
        exclusions=[],
        land=s.box(0, -10, 960, 50),
    )
    roads = [s.LineString([(0, 0), (960, 0)])]
    return c, p, roads, [[] for _ in gates], [], [], []


class TestGardens(unittest.TestCase):
    def test_planted_courts_and_open_working_yards_follow_local_character(self):
        count = {}
        shade = {}
        for district in ["port", "civic", "residential", "courts", "hills"]:
            scene = row(district)
            trees, plots = backyards(*scene)
            self.assertEqual((trees, plots), backyards(*scene))
            count[district] = [kind for kind, _ in plots]
            shade[district] = len(trees)
            self.assertTrue(trees)
            self.assertGreater(max(radius for x, y, radius in trees), 2.5)
            self.assertGreater(len(plots), 12)
            self.assertGreater(len(set(round(g.area) for _, g in plots)), 8)
            self.assertTrue(all(g.bounds[1] > 16 for _, g in plots))
        self.assertGreater(count["port"].count("yard"), count["hills"].count("yard"))
        self.assertGreater(count["hills"].count("grove"), count["civic"].count("grove"))
        self.assertIn("beds", count["residential"])
        self.assertIn("garden", count["courts"])
        self.assertGreater(shade["courts"], shade["port"])
        self.assertGreater(shade["hills"], shade["residential"])

    def test_oblique_fronts_carry_their_gardens_with_them(self):
        c, p, roads, *rest = row()
        turn = np.array([[0.8, 0.6], [-0.6, 0.8]])
        p.lots = [s.Polygon(s.get_coordinates(lot) @ turn) for lot in p.lots]
        p.gates = p.gates @ turn
        p.face = p.face @ turn
        c.land = s.Polygon(s.get_coordinates(c.land) @ turn)
        roads = [s.LineString(s.get_coordinates(line) @ turn) for line in roads]
        trees, plots = backyards(c, p, roads, *rest)
        self.assertTrue(trees and plots)
        for _, poly in plots:
            edge = np.diff(s.get_coordinates(poly) @ turn.T, axis=0)
            self.assertTrue(np.all(np.min(np.abs(edge), axis=1) < 0.02))

    def test_shade_in_groups_with_clear_roads_doorways_and_courts(self):
        scene = row("courts")
        c, p, roads, paths, canopy, lawns, courts = scene
        c.land = c.land.difference(s.box(300, 20, 350, 50))
        c.exclusions = [s.box(0, 17, 100, 30)]
        roads[0] = s.LineString([(0, 30), (200, 30)])
        roads.append(s.LineString([(450, 15), (460, 45)]))
        paths[8] = [[170, 5], [165, 18], [620, 25]]
        canopy.append([670, 23, 3.6])
        lawns.append(s.box(720, 19, 800, 27))
        courts.append(s.box(840, 18, 880, 30))
        courts.append(s.LineString([(880, 24), (910, 32)]).buffer(0.65))
        trees, plots = backyards(*scene)
        self.assertTrue(trees and plots)
        reserved = [*p.lots, *c.exclusions, *lawns, *courts, c.land.boundary]
        shapes = []
        points = s.points(np.asarray(trees)[:, :2])
        for kind, g in plots:
            self.assertTrue(g.is_valid and not g.interiors)
            self.assertEqual(len(g.exterior.coords), 5)
            self.assertGreater(g.area, 35)
            self.assertTrue(c.land.contains(g))
            self.assertGreater(s.distance(g, reserved + shapes).min(), 0.15)
            self.assertGreater(g.distance(s.Point(670, 23)), 3.6)
            self.assertGreater(g.distance(roads[0]), 4.5)
            self.assertGreater(g.distance(roads[1]), 3)
            self.assertGreater(g.distance(s.LineString(paths[8])), 1)
            shapes.append(g)
            occupants = s.contains(g, points)
            if kind in ("garden", "grove"):
                self.assertGreaterEqual(occupants.sum(), 2)
            else:
                self.assertIn(kind, ("yard", "beds"))
        for i, (x, y, radius) in enumerate(trees):
            self.assertTrue(1.3 <= radius <= 3.6)
            self.assertTrue(
                any(
                    g.contains(points[i]) and g.boundary.distance(points[i]) > radius
                    for g in shapes
                )
            )
            for a, b, r in trees[:i]:
                self.assertGreater(points[i].distance(s.Point(a, b)), radius + r)

    def test_no_planting_behind_protected_sites_or_on_reserved_land(self):
        scene = row()
        c = scene[0]
        c.locked[:] = True
        self.assertEqual(backyards(*scene), ([], []))
        c.locked[:] = False
        c.exclusions = [c.land]
        self.assertEqual(backyards(*scene), ([], []))


if __name__ == "__main__":
    unittest.main()
