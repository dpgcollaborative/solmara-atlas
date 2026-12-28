"""Street trees and courtyard lawns in an illustrative plan."""

from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from navaro_planting import planting  # noqa: E402


def avenue(district="civic"):
    gates = np.array([[x, y] for x in range(10, 300, 20) for y in (-20, 20)])
    lots = [s.box(x - 5, y - 2, x + 5, y + 2) for x, y in gates]
    lanes = [s.LineString([(x, 0), (x + 100, 0)]) for x in (0, 100, 200)]
    city = SimpleNamespace(
        land=s.box(0, -25, 300, 25),
        exclusions=[],
        district=np.full(len(gates), district),
        types=np.array(["lane"] * 3),
    )
    return city, lots, gates, lanes, [[] for _ in gates]


class TestPlanting(unittest.TestCase):
    def test_shared_landing_has_three_clear_approaches_and_a_small_footprint(self):
        from navaro_planting import shared_courts

        lots = np.array(
            [s.box(-6, 7, 6, 16), s.box(-17, -6, -8, 6), s.box(8, -6, 17, 6)]
        )
        gates = np.array([[0, 7], [-8, 0], [8, 0]], float)
        face = np.array([[0, 1], [-1, 0], [1, 0]], float)
        paths = [
            [[0, 7], [0, -22]],
            [[-8, 0], [0, 0], [0, -22]],
            [[8, 0], [0, 0], [0, -22]],
        ]
        street = [s.LineString([[-30, -22], [30, -22]])]
        land = s.box(-30, -25, 30, 30)

        def run(avoid=(), direction=face):
            spaces, paths_to_gates = shared_courts(
                lots,
                gates,
                direction,
                np.array(["courts"] * 3),
                paths,
                street,
                land,
                avoid,
            )

            if spaces:
                self.assertEqual(len(paths_to_gates), 3)
                for leg in paths_to_gates:
                    self.assertTrue(spaces[0].contains(s.Point(leg.coords[0])))
                    self.assertTrue(all(s.disjoint(leg, lots)))
                    self.assertLess(float(s.distance(leg, s.points(gates)).min()), 0.2)
            else:
                self.assertEqual(paths_to_gates, [])
            return spaces

        spaces = run()
        self.assertEqual(len(spaces), 1)
        self.assertLess(float(spaces[0].area), 140)
        self.assertTrue(all(s.disjoint(spaces[0], lots)))
        self.assertLess(spaces[0].distance(s.Point(0, 0)), 0.01)
        self.assertEqual(len(run([s.box(-8, -8, 8, 7)])), 0)
        self.assertEqual(len(run(direction=-face)), 0)

    def test_rhythms_vary_by_character_and_repeat_without_random_state(self):
        counts = {}
        for district in ["port", "civic", "residential", "courts", "hills"]:
            scene = avenue(district)
            trees, greens = planting(*scene)
            self.assertEqual((trees, greens), planting(*scene))
            counts[district] = len(trees)
            self.assertGreater(len(trees), 5)
            if district == "civic":
                self.assertGreater(len(greens), 0)
                self.assertGreater(sum(y > 0 for x, y, r in trees), 5)
                self.assertGreater(sum(y < 0 for x, y, r in trees), 5)
        self.assertGreater(counts["civic"], counts["port"])
        self.assertGreaterEqual(len(set(counts.values())), 4)

    def test_hills_keep_small_groups_on_one_verge(self):
        trees, _ = planting(*avenue("hills"))
        centres = {(x, y) for x, y, radius in trees if radius == 2.1}
        self.assertTrue(
            any((x + 5, y) in centres and (x + 10, y) in centres for x, y in centres)
        )

    def test_whole_crowns_and_simple_lawns_clear_every_reserved_space(self):
        city, lots, gates, lanes, paths = avenue()
        city.exclusions = [
            s.box(0, -25, 52, 25),
            s.LineString([(114, -25), (153, 25)]).buffer(1.3),
        ]
        city.land = city.land.difference(s.box(235, -15, 258, -5))
        lanes.append(s.LineString([(199, -25), (197, 25)]))
        paths[6] = [[70, -20], [75, -10], [70, 0]]
        trees, greens = planting(city, lots, gates, lanes, paths)
        self.assertTrue(trees and greens)
        blocked = [*city.exclusions, *lots]
        for i, (x, y, radius) in enumerate(trees):
            self.assertTrue(1.3 <= radius <= 2.8)
            centre = s.Point(x, y)
            self.assertTrue(city.land.contains(centre))
            self.assertGreater(centre.distance(city.land.boundary), radius)
            self.assertGreater(s.distance(centre, blocked).min(), radius)
            self.assertGreater(s.distance(centre, lanes).min(), radius + 2.6)
            self.assertGreater(centre.distance(s.LineString(paths[6])), radius + 0.8)
            for a, b, r in trees[:i]:
                self.assertGreater(centre.distance(s.Point(a, b)), radius + r)
        for i, lawn in enumerate(greens):
            self.assertTrue(lawn.is_valid and not lawn.interiors)
            self.assertTrue(40 < lawn.area < 200)
            self.assertTrue(city.land.contains(lawn))
            self.assertTrue(s.disjoint(lawn, blocked + greens[:i]).all())
            self.assertGreater(s.distance(lawn, lanes).min(), 2.6)
            self.assertGreater(lawn.distance(s.LineString(paths[6])), 0.8)
            self.assertTrue(any(lawn.contains(s.Point(x, y)) for x, y, r in trees))

    def test_no_planting_in_a_protected_or_unsettled_corridor(self):
        city, lots, gates, lanes, paths = avenue()
        city.exclusions = [city.land]
        self.assertEqual(planting(city, lots, gates, lanes, paths), ([], []))
        city.exclusions = []
        self.assertEqual(planting(city, lots, gates + [600, 0], lanes, paths), ([], []))
        self.assertEqual(planting(city, lots, gates, [], paths), ([], []))


if __name__ == "__main__":
    unittest.main()
