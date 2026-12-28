"""Exercise street fronts in metres, including a real G2 coastal village."""

import base64
import gzip
import json
from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import navaro_layout as layout
from settlement_fronts import fit


def village(place):
    path = (
        Path(__file__).resolve().parents[1]
        / "data/reference/addresses/places"
        / (place + ".js")
    )
    raw = json.loads(gzip.decompress(base64.b64decode(path.read_text().split('"')[3])))
    streets = [
        (k, s.LineString(np.reshape(r, (-1, 2))))
        for k, _, r in raw["lines"]
        if k in {"road", "lane", "link", "jetty", "path", "trail"}
    ]
    kinds, lines = zip(*streets)
    doors = {d["b"]: d for d in raw["doors"]}
    buildings = raw["buildings"]
    blocks = [buildings[i] for i in doors]
    lots = np.array([s.Polygon(np.reshape(b[2], (-1, 2))) for b in blocks])
    stores = {b[7] for b in buildings if b[3] == "store"}
    locked = np.array(
        [
            b[7] in stores or b[3] != "housing" or d["basis"] != "generated"
            for b, d in zip(blocks, doors.values())
        ]
    )
    gates = np.array([[d["gx"], d["gy"]] for d in doors.values()])
    points = np.array([[d["x"], d["y"]] for d in doors.values()])
    face = layout.fronts(
        [np.reshape(b[1], (-1, 2)) for b in blocks], points, gates, lots
    )
    barriers = [
        s.LineString(np.reshape(r, (-1, 2))).buffer(14)
        for k, _, r in raw["lines"]
        if k == "river"
    ]
    return np.array(lines), kinds, lots, barriers, gates, face, locked


class Fronts(unittest.TestCase):
    def test_chart_road_allows_walk_but_reserves_ground_under_home(self):
        road = s.LineString([[-90, 0], [90, 0]])
        args = (
            [road],
            ["road"],
            [s.box(-4, 19, 4, 30)],
            [],
            np.array([[0, 19]], float),
            np.array([[0, 1.0]]),
            np.array([False]),
            "Market streets",
            3000,
        )
        g, _ = fit(*args, regional=[road.buffer(3)])
        self.assertLess(g[0, 1], 10)
        g, _ = fit(*args, regional=[s.box(-90, 4, 90, 17)])
        self.assertEqual(g[0, 1], 19)

    def test_existing_front_retains_its_setback_and_bearing(self):
        lanes = [s.LineString([[-30, 0], [30, 0]])]
        gates = np.array([[0, 7]], float)
        face = np.array([[np.sin(np.radians(9)), np.cos(np.radians(9))]])
        lots = [s.box(-4, 7, 4, 16)]
        g, f = fit(
            lanes,
            ["lane"],
            lots,
            [],
            gates,
            face,
            np.array([False]),
            "Farm tracks",
            250,
        )
        np.testing.assert_array_equal(g, gates)
        np.testing.assert_array_equal(f, face)

    def test_two_sides_locked_and_already_aligned(self):
        lanes = [s.LineString([[-100, 0], [100, 0]])]
        gates = np.array([[-30, 16], [0, 6], [20, -20], [40, 30]], float)
        face = np.array([[1, 0], [0, 1], [0, -1], [0, 1]], float)
        lots = [
            s.box(-30, 11, -19, 21),
            s.box(-5, 6, 5, 16),
            s.box(15, -31, 25, -20),
            s.box(35, 30, 45, 41),
        ]
        args = (
            lanes,
            ["road"],
            lots,
            [],
            gates,
            face,
            np.array([False, False, False, True]),
        )
        g, f = fit(*args, "Urban infill", 40000)
        np.testing.assert_array_equal(g[[1, 3]], gates[[1, 3]])
        np.testing.assert_array_equal(f[[1, 3]], face[[1, 3]])
        self.assertTrue(np.all(layout.frontage(g[:3], f[:3], lanes)))
        self.assertLess(g[2, 1], -4.65)
        self.assertGreater(g[0, 1], 4.65)
        farms, _ = fit(*args, "Farm tracks", 400)
        self.assertGreater(abs(farms[2, 1]), abs(g[2, 1]) + 1)

    def test_no_move_through_park_or_past_street_end(self):
        args = (
            [s.LineString([[-15, 0], [15, 0]])],
            ["lane"],
            [s.box(-5, 14, 5, 24)],
            [s.box(-20, 1, -1, 4), s.box(-1, 1, 20, 4)],
            np.array([[0, 14]]),
            np.array([[0, 1]]),
            np.array([False]),
            "Market streets",
            8000,
        )
        np.testing.assert_array_equal(fit(*args)[0], args[4])

    def test_falem_reserved_plots_and_final_walks(self):
        args = village("LC-010101-01")
        lines, _, lots, barriers, gates, face, locked = args
        before = gates.copy()
        g, f = fit(*args, "Shoreline lanes", 961)
        np.testing.assert_array_equal(before, gates)
        np.testing.assert_array_equal(g, fit(*args, "Shoreline lanes", 961)[0])
        np.testing.assert_array_equal(g[locked], gates[locked])
        np.testing.assert_array_equal(f[locked], face[locked])
        np.testing.assert_allclose(np.linalg.norm(f, axis=1), 1)
        moved = np.flatnonzero(np.any(g != gates, axis=1) | np.any(f != face, axis=1))
        self.assertGreater(len(moved), 20)
        self.assertGreater(
            sum(layout.frontage(g, f, lines)),
            sum(layout.frontage(gates, face, lines)) + 10,
        )
        new = lots.copy()
        for i in moved:
            new[i] = s.Polygon(
                layout.reorient(lots[i].exterior.coords, gates[i], face[i], g[i], f[i])
            )
        np.testing.assert_allclose(s.area(lots), s.area(new))
        points = s.points(g[moved])
        walks = s.shortest_line(points, lines[s.STRtree(lines).nearest(points)])
        for shapes in (new[moved], walks):
            a, b = s.STRtree(new).query(shapes, predicate="intersects")
            np.testing.assert_array_equal(moved[a], b)
            self.assertFalse(
                s.STRtree(barriers).query(shapes, predicate="intersects").size
            )
        self.assertFalse(
            s.STRtree(lines).query(new[moved], predicate="intersects").size
        )
        self.assertTrue(np.all(s.length(s.intersection(walks, new[moved])) < 0.05))


if __name__ == "__main__":
    unittest.main()
