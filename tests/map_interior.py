"""Verify the display strokes independently against every administrative level."""

import json
import sys
import unittest
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as geo
from osgeo import ogr
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import map_districts  # noqa: E402
import map_interior as borders  # noqa: E402

PACKAGE = ROOT / "data/current/solmara.gpkg"
UTM = Transformer.from_crs(4326, 32744, always_xy=True)
ogr.UseExceptions()


def shape(feature):
    wkb = bytes(feature.geometry().ExportToWkb())
    return geo.transform(geo.from_wkb(wkb), UTM.transform, interleaved=False)


class Corners(unittest.TestCase):
    def test_bank_segments_run_in_both_directions_including_ring_closure(self):
        source = geo.Polygon([(0, 0), (6, 0), (6, 8)])
        # Perimeter 24 m. The 12 m sample is on the second segment.
        bank = geo.Polygon([(1, 0), (7, 0), (8, 6), (7, 8)])
        vertices = [(0.01, 0), (6, 0), (6, 8)]
        paths = borders.bank_paths(source, bank, geo.STRtree(geo.points(vertices)))
        a, b, c = vertices
        self.assertEqual(paths[a, c], [(1, 0), (7, 8)])
        self.assertEqual(paths[b, c], [(7, 0), (8, 6), (7, 8)])
        self.assertEqual(paths[c, b], paths[b, c][::-1])
        with self.assertRaisesRegex(ValueError, "station"):
            borders.bank_paths(source, source, geo.STRtree(geo.points(vertices)))

    def test_round_inside_the_bend_and_keep_straight_lines(self):
        empty = geo.STRtree([])
        line = geo.LineString([(0, 0), (1000, 0), (1000, 1000)])
        curve = borders.round_line(line, empty)
        self.assertTrue(line.convex_hull.covers(curve))
        self.assertLess(curve.length, line.length)
        self.assertEqual(line.boundary, curve.boundary)
        straight = geo.LineString([(0, 0), (0, 1), (0, 1000)])
        self.assertTrue(straight.equals(borders.round_line(straight, empty)))

    def test_nearby_centres_and_nonincident_edges_limit_cutback(self):
        line = geo.LineString([(-1000, 0), (0, 0), (0, 1000)])
        for obstacle in (geo.Point(-2, 2), geo.LineString([(-10, 2), (-2, 2)])):
            curve = borders.round_line(line, geo.STRtree([obstacle]))
            self.assertLess(line.hausdorff_distance(curve), 2)
            self.assertTrue(geo.Polygon(curve.coords).covers(obstacle))


class Atlas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lines, cls.stats = borders.refine(PACKAGE)
        with ogr.Open(str(PACKAGE), 0) as db:
            cls.coast = shape(next(iter(db.GetLayerByName("adm0")))).boundary
            cls.places = [
                (
                    shape(f),
                    [f[k + "_code"] for k in ("province", "district", "commune")],
                )
                for f in db.GetLayerByName("places")
            ]
            cls.units = {
                level: {
                    f["admin_code"]: shape(f) for f in db.GetLayerByName(f"adm{level}")
                }
                for level in range(1, 4)
            }
            cls.sites = [
                shape(f)
                for name in ("communities", "services")
                for f in db.GetLayerByName(name)
            ] + [
                geo.from_wkb(bytes(f.geometry().ExportToWkb()))
                for name in ("addresses", "residential_points")
                for f in db.GetLayerByName(name)
            ]

    def test_draw_shared_segments_once_at_the_highest_level(self):
        for level, units in self.units.items():
            exact = geo.union_all(geo.boundary(list(units.values()))).difference(
                self.coast
            )
            lines = [a for n, a, _ in self.lines if n <= level]
            collected = geo.MultiLineString(lines)
            self.assertTrue(collected.equals(exact))
            self.assertAlmostEqual(collected.length, exact.length, places=5)

    def test_junctions_displacement_and_no_new_intersections(self):
        json.dumps(self.stats, allow_nan=False)
        ends = Counter(
            xy for _, _, b in self.lines for xy in (b.coords[0], b.coords[-1])
        )
        self.assertEqual(Counter(ends.values()), {1: 61, 3: 65})
        for xy, degree in ends.items():
            self.assertEqual(self.coast.covers(geo.Point(xy)), degree == 1)
        self.assertTrue(geo.MultiLineString([b for _, _, b in self.lines]).is_simple)
        for _, a, b in self.lines:
            self.assertEqual(a.coords[0], b.coords[0])
            self.assertEqual(a.coords[-1], b.coords[-1])
            self.assertTrue(
                a.intersection(self.coast).equals(b.intersection(self.coast))
            )
            self.assertLessEqual(a.hausdorff_distance(b), 200.001)
            self.assertLessEqual(b.length, a.length + 1e-6)
        self.assertGreater(sum(a.length - b.length for _, a, b in self.lines), 1000)

    def faces(self, level):
        lines = [b for n, _, b in self.lines if n <= level]
        network = geo.union_all([self.coast, *lines])
        faces = geo.get_parts(geo.polygonize(geo.get_parts(network)))
        units = self.units[level]
        self.assertEqual(len(faces), len(geo.get_parts(list(units.values()))))
        # Label the reconstructed faces using a point inside each original part.
        index = geo.STRtree(faces)
        codes = {}
        for code, unit in units.items():
            for part in unit.geoms:
                (face,) = index.query(part.representative_point(), predicate="within")
                self.assertNotIn(face, codes)
                codes[face] = code
        return index, codes

    def test_polygonize_display_strokes_and_check_all_place_codes(self):
        self.assertEqual(len(self.places), 415)
        for level in self.units:
            index, labels = self.faces(level)
            for point, codes in self.places:
                (face,) = index.query(point, predicate="within")
                self.assertEqual(labels[face], codes[level - 1])

    def test_no_service_community_address_or_home_switches_commune(self):
        def memberships(index, labels):
            points, areas = index.query(self.sites, predicate="within")
            return {(p, labels[i]) for p, i in zip(points, areas)}

        units = self.units[3]
        exact = memberships(geo.STRtree(list(units.values())), list(units))
        display = memberships(*self.faces(3))
        self.assertEqual(len(exact), len(self.sites))
        self.assertSetEqual(exact, display)

    def test_address_extension_stays_in_commune_before_coastal_joins(self):
        # Isolate the interior rounding from later lake and shore adjustments.
        index, labels = self.faces(3)
        originals = np.array([self.units[3][labels[i]] for i in range(len(labels))])
        for name, count in (
            ("doors", 252263),
            ("structures", 276936),
            ("lots", 252261),
        ):
            with self.subTest(layer=name):
                tree = geo.STRtree(map_districts.geometries(name))
                self.assertEqual(len(tree), count)
                before, source = tree.query(originals, predicate="covers")
                after, display = tree.query(index.geometries, predicate="covers")
                np.testing.assert_array_equal(np.sort(source), np.arange(count))
                np.testing.assert_array_equal(np.sort(display), np.arange(count))
                np.testing.assert_array_equal(
                    before[np.argsort(source)], after[np.argsort(display)]
                )


if __name__ == "__main__":
    unittest.main()
