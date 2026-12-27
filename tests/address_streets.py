"""Street continuity tests, including the two Marovel views."""

from pathlib import Path
import sqlite3
import sys
import unittest

import numpy as np
import shapely as s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from address_build import geom, rows  # noqa: E402


class StreetTest(unittest.TestCase):
    def test_room_to_bend(self):
        from address_streets import align

        road = s.LineString([(-50, 0), (50, 0)])
        wall = s.box(-5, -6, 4, 3)
        lot = s.box(-13, -12, 13, 12)
        stock = [dict(shape=wall, lot=lot, existing=True)]
        [(lane, _, _)] = align(
            [(road, "lane", "Bay Street")], stock, s.box(-60, -30, 60, 30)
        )
        self.assertEqual(list(lane.boundary.geoms), list(road.boundary.geoms))
        self.assertTrue(stock[0]["lot"].covers(wall))
        self.assertGreater(lane.distance(stock[0]["lot"]), 2)
        self.assertGreater(lane.distance(wall), 3)
        self.assertLess(lane.length, 110)
        self.assertTrue(lane.is_simple)

    def test_entry_clear_of_wall_corner(self):
        from address_model import frontage

        lot = s.box(0, 0, 20, 20)
        home = s.box(1, 3, 17, 18) - s.box(0, 0, 11, 8)
        door, gate = frontage(home, lot, s.Point(10, -2))
        assert s.distance(door, s.points(s.get_coordinates(home))).min() >= 1
        self.assertAlmostEqual(home.intersection(s.LineString([door, gate])).length, 0)

    def test_full_width_by_new_front_wall(self):
        from address_streets import align

        road = s.LineString([(-50, 0), (50, 0)])
        wall = s.box(-7, 1.9, 7, 18)
        stock = [dict(shape=wall, lot=s.box(-8, 1.6, 8, 19), existing=None)]
        [(lane, _, _)] = align(
            [(road, "lane", "Ember Lane")], stock, s.box(-60, -30, 60, 30)
        )
        self.assertGreater(lane.distance(wall), 2.2)

    def test_approach_to_main_road_respects_ground(self):
        from address_streets import align

        axis = s.LineString([(-32, 0), (0, 0)])
        main = s.LineString([(14, -40), (14, 40)])
        zone = s.box(-35, -15, 2, 15)
        ground = s.box(-50, -45, 50, 45)

        def run(available):
            [(result, _, _)] = align(
                [(axis, "lane", "End Lane")], [], zone, [main], available
            )
            return result

        self.assertTrue(run(ground).intersects(main))
        self.assertEqual(run(ground - s.box(7, -2, 10, 2)), axis)

    def test_no_shortcut(self):
        from address_streets import align

        road = s.LineString([(-50, 0), (50, 0)])
        water = s.box(-2, -30, 2, 30)
        lanes = align(
            [(road, "lane", "Bay Street")], [], s.box(-60, -30, 60, 30) - water
        )
        self.assertEqual(len(lanes), 2)
        self.assertFalse(any(g.crosses(water) for g, _, _ in lanes))


def check(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    key = "ST-0907"
    lines = [
        (r["name"], geom(r["geom"]))
        for r in rows(db, "lanes", key)
        if r["kind"] == "lane"
    ]
    for name, x, y in [
        ("Cotton", 374783, 8907527),
        ("East", 374646, 8907425),
        ("Fern", 374790, 8907369),
        ("Fern", 374193, 8907299),
    ]:
        window = s.box(x - 38, y - 17, x + 38, y + 17)
        spans = [
            g.intersection(window)
            for n, g in lines
            if n == name + " Terrace" and g.intersects(window)
        ]
        assert any(
            g.bounds[0] <= x - 37
            and g.bounds[2] >= x + 37
            and g.geom_type == "LineString"
            for g in spans
        ), (name, x, spans)
    for x, y in [(374791, 8907527), (374659, 8907425)]:
        crossing = s.box(x - 15, y - 15, x + 15, y + 15)
        assert any(
            g.intersection(h).intersects(crossing)
            for n, g in lines
            if n
            for m, h in lines
            if not m
        ), x
    for x, y in [(374747.6, 8907305), (374812.4, 8907337)]:
        assert min(s.Point(x, y).distance(g) for _, g in lines) < 2, ("Island Road", x)
    for r in rows(db, "landmarks", key):
        assert min(geom(r["geom"]).distance(g) for _, g in lines) > 2, r["name"]
    count = 0
    for r in rows(db, "structures", key):
        if r["source_id"] or r["use"] == "store":
            continue
        sides = np.diff(s.get_coordinates(geom(r["geom"])), axis=0)
        assert np.all(np.abs((sides * np.roll(sides, 1, axis=0)).sum(axis=1)) < 1e-6), (
            r["id"]
        )
        count += 1
    print(
        "Marovel street spans, junctions and verge landmarks passed,",
        count,
        "orthogonal homes",
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        check(Path(sys.argv[1]))
    else:
        unittest.main()
