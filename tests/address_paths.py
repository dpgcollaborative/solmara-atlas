"""Check inferred gate-to-network access against independent geometry predicates."""

import argparse
import sys
import unittest
from pathlib import Path

import numpy as np
import shapely as geo
from osgeo import ogr
from pyproj import Transformer
from shapely import LineString, Point, affinity, box

sys.path[0] = str(Path(__file__).resolve().parents[1] / "scripts")
from address_paths import route  # noqa: E402


class Access(unittest.TestCase):
    def setUp(self):
        self.land = box(-25, -25, 300, 180)
        self.road = ("road", LineString([(0, -25), (0, 180)]))
        self.house = box(55, 25, 65, 35)
        self.door = Point(55, 30), Point(50, 30)

    def verify(self, paths, doors, buildings, edges, land, barriers):
        self.assertEqual(len(paths), len(doors))
        for (edge_id, path), (door, gate) in zip(paths, doors, strict=True):
            self.assertEqual(list(path.coords[:2]), [door.coords[0], gate.coords[0]])
            self.assertTrue(path.is_simple, path)
            self.assertTrue(land.covers(path))
            self.assertLess(Point(path.coords[-1]).distance(dict(edges)[edge_id]), 1e-7)
            for block in buildings:
                self.assertTrue((path & block).is_empty or (path & block).equals(door))
            self.assertFalse(any(path.intersects(water) for water in barriers))

    def test_avoid_backtracking_through_a_gate(self):
        # The nearest entry requires backtracking along the private spur.
        # A visible bend around it is possible.
        door = (Point(50, 30), Point(40, 30))
        road = ("north", LineString([(46, 30), (46, 70)]))
        args = [door], [box(50, 25, 60, 35)], [road], self.land, []
        paths = route(*args, [])
        self.assertIsNotNone(paths[0])
        self.assertTrue(paths[0][1].is_simple)

    def test_direct_and_already_at_road(self):
        doors = [self.door, (Point(55, 29), Point(0, 29))]
        args = doors, [self.house, self.house], [self.road], self.land, []
        paths = route(*args, [])
        self.verify(paths, *args)
        self.assertEqual([p.length for _, p in paths], [55, 55])

    def test_reject_blocked_approach_even_if_gate_would_connect(self):
        for wall in [box(51, 29, 52, 31), box(48, 29, 50, 31)]:
            paths = route(
                [self.door], [self.house, wall], [self.road], self.land, [], []
            )
            self.assertEqual(paths, [None])
        inside_out = [(Point(65, 30), self.door[1])]
        self.assertEqual(
            route(inside_out, [self.house], [self.road], self.land, [], []), [None]
        )

    def test_around_roof_hole_and_stream(self):
        land = self.land - box(8, 24, 16, 36)
        stream = LineString([(20, -25), (20, 45)])
        args = (
            [self.door],
            [self.house, box(30, 18, 40, 43)],
            [self.road],
            land,
            [stream],
        )
        paths = route(*args, [LineString([(0, 30), (55, 30)])])
        self.verify(paths, *args)
        self.assertGreater(paths[0][1].length, 55)
        self.assertLess(paths[0][1].length, 95)

    def test_water_disconnects_near_road(self):
        stream = LineString([(40, -25), (40, 180)])
        far = ("far", LineString([(175, -25), (175, 180)]))
        args = [self.door], [self.house], [self.road, far], self.land, [stream]
        paths = route(*args, [])
        self.verify(paths, *args)
        self.assertEqual(paths[0][0], "far")
        for edges in ([], [self.road]):
            self.assertEqual(
                route([self.door], [self.house], edges, self.land, [stream], []),
                [None],
            )

    def test_neighbours_share_lane_and_terminate_at_first_road(self):
        xs = (80, 110, 140)
        buildings = [box(x - 5, 65, x + 5, 75) for x in xs]
        doors = [(Point(x, 65), Point(x, 60)) for x in xs]
        lane = LineString([(145, 55), (50, 55), (-10, 55)])
        near = ("near", LineString([(20, 10), (20, 100)]))
        args = doors, buildings, [self.road, near], self.land, []
        paths = route(*args, [lane])
        self.verify(paths, *args)
        for key, path in paths:
            self.assertEqual(key, "near")
            self.assertAlmostEqual(path.bounds[0], 20)
            self.assertEqual(path.coords[2], (path.coords[0][0], 55))
        overlap = geo.intersection_all([lane, *[p for _, p in paths]])
        self.assertGreater(overlap.length, 45)

    def test_corner_door_does_not_double_back_from_gate(self):
        # A corner gate may be exactly in line with a mesh vertex near the wall.
        house = affinity.rotate(box(-10, 20, 10, 50), 15, origin=(10, 20))
        gate = affinity.rotate(Point(11, 19), 15, origin=(10, 20))
        road = ("west", LineString([(-40, 40), (-40, 60)]))
        args = [(Point(10, 20), gate)], [house], [road], box(-200, -40, 180, 180), []
        self.verify(route(*args, []), *args)

    def test_lane_meets_oblique_road(self):
        road = "diagonal", LineString([(0, 0), (50, 100)])
        lane = LineString([(2, 30), (52, 30)])
        args = [self.door], [self.house], [road], self.land, []
        paths = route(*args, [lane])
        self.verify(paths, *args)
        self.assertAlmostEqual(paths[0][1].coords[-1][1], 30)

    def test_empty(self):
        self.assertEqual(route([], [], [self.road], self.land, [], []), [])


def shapes(db, name, srid=32744):
    """Read with OGR independently of the builder's GeoPackage encoding."""
    layer = db.GetLayerByName(name)
    if layer is None or layer.GetSpatialRef().GetAuthorityCode(None) != str(srid):
        raise ValueError(f"Expected {name} in EPSG:{srid}")
    for row in layer:
        yield row, geo.from_wkb(bytes(row.geometry().ExportToWkb()))


def audit(package):
    """Check all published walks against the national network and all structures."""
    ogr.UseExceptions()
    current = Path(__file__).resolve().parents[1] / "data/current/solmara.gpkg"
    atlas = ogr.Open(str(current))
    project = Transformer.from_crs(4326, 32744, always_xy=True)

    def projected(name):
        for r, g in shapes(atlas, name, 4326):
            yield r, geo.transform(g, project.transform, interleaved=False)

    roads = {
        r["id"]: g
        for r, g in projected("net_edges")
        if r["kind"] not in ("ferry", "approach")
        and r["class"] not in ("ferry", "causeway")
        and r["name"] != "Edor visiting office path"
        and r["dry_walk_min"] is not None
    }
    land = geo.union_all([g for _, g in projected("islands")])
    geo.prepare(land)
    water = geo.STRtree(
        [g for name in ("lakes", "water_reaches") for _, g in projected(name)]
    )
    db = ogr.Open(str(package))
    doors = {r["id"]: g for r, g in shapes(db, "doors")}
    gates = {r["door_id"]: g for r, g in shapes(db, "gates")}
    roofs = geo.STRtree([g for _, g in shapes(db, "structures")])
    visited = set()
    places = set()
    batch = []

    def screen():
        ids, paths, starts, yards, targets, distances = map(np.asarray, zip(*batch))

        def check(valid, label):
            failed = np.flatnonzero(~valid)
            if len(failed):
                raise AssertionError(
                    f"{label} at {ids[failed[0]]} ({len(failed)} in batch)"
                )

        check(geo.is_simple(paths) & geo.is_valid(paths), "Invalid walk")
        check(geo.distance(geo.get_point(paths, 0), starts) < 1e-6, "Wrong door")
        check(geo.distance(geo.get_point(paths, 1), yards) < 1e-6, "Wrong gate")
        check(geo.distance(geo.get_point(paths, -1), targets) < 0.01, "Wrong road join")
        check(np.abs(geo.length(paths) - distances) < 0.01, "Wrong length")
        check(geo.covers(land, paths), "Offshore path")
        i, _ = water.query(paths, predicate="intersects")
        if len(i):
            raise AssertionError(f"Water crossing at {ids[i[0]]}")
        i, j = roofs.query(paths, predicate="intersects")
        if len(i):
            # Only the start may touch a footprint. Allow floating point
            # error where interpolation puts a door just inside its wall.
            contacts = geo.intersection(paths[i], roofs.geometries[j])
            xy, ix = geo.get_coordinates(contacts, return_index=True)
            bad = np.flatnonzero(geo.distance(geo.points(xy), starts[i[ix]]) > 1e-6)
            if len(bad):
                raise AssertionError(f"Building crossing at {ids[i[ix[bad[0]]]]}")
        batch.clear()

    for r, walk in shapes(db, "walks"):
        key, fraction = r["door_id"], r["fraction"]
        if key in visited or not 0 <= fraction <= 1 or r["edge_id"] not in roads:
            raise AssertionError(f"Duplicate walk or invalid network entry at {key}")
        visited.add(key)
        places.add(r["place_id"])
        target = roads[r["edge_id"]].interpolate(fraction, normalized=True)
        batch.append((key, walk, doors[key], gates[key], target, r["distance_m"]))
        if len(batch) == 4096:
            screen()
    if batch:
        screen()
    if not visited:
        raise AssertionError("Package has no walks")
    print(
        f"{len(visited)} walks in {len(places)} places, {len(doors) - len(visited)} unresolved"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--package", type=Path, help="Also audit a built address GeoPackage"
    )
    args, remaining = parser.parse_known_args()
    suite = unittest.main(argv=[sys.argv[0], *remaining], exit=False)
    if not suite.result.wasSuccessful():
        sys.exit(1)
    if args.package:
        audit(args.package)
