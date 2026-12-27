"""Check the cartographic lines against the unmodified national network."""

from pathlib import Path
import json
import sys
import unittest

import numpy as np
from osgeo import ogr
from pyproj import Transformer
import shapely as geo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import map_network  # noqa: E402

PACKAGE = ROOT / "data/current/solmara.gpkg"
ogr.UseExceptions()


def features(name):
    db = ogr.Open(str(PACKAGE), 0)
    project = Transformer.from_crs(4326, 32744, always_xy=True)
    for f in db.GetLayerByName(name):
        shape = geo.from_wkb(bytes(f.geometry().ExportToWkb()))
        if name != "buildings":
            shape = geo.transform(shape, project.transform, interleaved=False)
        yield f.items(), shape


def intersections(lines, obstacles=None):
    """Actual contacts, including unlabelled touches at junctions."""
    pairs = {}
    tree = geo.STRtree(lines if obstacles is None else obstacles)
    left, right = tree.query(lines, predicate="intersects")
    for i, j in zip(left, right):
        if obstacles is not None or i < j:
            pairs[i, j] = lines[i].intersection(tree.geometries[j])
    return pairs


def turns(line):
    steps = np.diff(geo.get_coordinates(line), axis=0)
    azimuth = np.unwrap(np.arctan2(steps[:, 1], steps[:, 0]))
    return np.abs(np.degrees(np.diff(azimuth)))


class SweptArea(unittest.TestCase):
    def test_rounding_cannot_jump_over_a_short_path(self):
        # A full fillet would clear the path at both ends yet move it across
        # the river. The path must stay connected to the inside of the bend.
        river = geo.LineString([(-200, 0), (0, 0), (0, 200)])
        path = geo.LineString([(-7, 7), (-10, 7)])
        rows = [("R", {"kind": "river"}, river), ("T", {"kind": "street"}, path)]
        drawing, trail = map_network._draw(rows, [], [])
        self.assertNotEqual(drawing, river)
        self.assertEqual(trail, path)
        self.assertTrue(drawing.disjoint(geo.LineString([(-7, 7), (-100, 100)])))


class DrawingNetwork(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rivers, cls.roads, cls.stats = map_network.refine(PACKAGE)
        cls.water = {r["reach_id"]: (r, g) for r, g in features("water_reaches")}
        cls.land = {r["id"]: (r, g) for r, g in features("net_edges")}
        cls.records = cls.water | cls.land
        cls.before = [g for _, g in cls.records.values()]
        drawings = cls.rivers | cls.roads
        cls.after = [drawings[i] for i in cls.records]

    def test_complete_ordered_geometry_and_metric_limits(self):
        self.assertEqual(self.rivers.keys(), self.water.keys())
        self.assertEqual(self.roads.keys(), self.land.keys())
        json.dumps(self.stats, allow_nan=False)
        for key, (r, line), drawing in zip(
            self.records, self.records.values(), self.after
        ):
            self.assertIsInstance(drawing, geo.LineString)
            self.assertEqual(drawing.coords[0], line.coords[0], key)
            self.assertEqual(drawing.coords[-1], line.coords[-1], key)
            self.assertEqual(drawing.is_simple, line.is_simple, key)
            if (
                r["kind"] not in ("river", "alignment", "access_path")
                or r.get("class") == "causeway"
            ):
                self.assertEqual(line, drawing, key)
            bound = (
                65 if r["kind"] == "river" else 25 if r.get("class") == "trail" else 18
            )
            self.assertLessEqual(
                geo.hausdorff_distance(line, drawing, densify=0.1), bound, key
            )

    def test_all_network_and_structure_contacts_stay_put(self):
        structures = [b for _, b in features("buildings")]
        for obstacles in (None, structures):
            original = intersections(self.before, obstacles)
            drawing = intersections(self.after, obstacles)
            self.assertEqual(original.keys(), drawing.keys())
            for key, geom in original.items():
                self.assertLess(geom.hausdorff_distance(drawing[key]), 1e-5, key)
        for row, point in features("net_crossings"):
            key = row["reach_id"]
            if key:
                self.assertAlmostEqual(
                    self.rivers[key].distance(point),
                    self.water[key][1].distance(point),
                    delta=1e-6,
                    msg=row["id"],
                )

    def test_address_register_preserves_only_existing_market_contacts(self):
        # Check the physical footprints independently of the drawing inputs.
        with ogr.Open(str(ROOT / "data/addresses/addresses.gpkg"), 0) as db:
            layer = db.GetLayerByName("structures")
            self.assertEqual(layer.GetSpatialRef().GetAuthorityCode(None), "32744")
            footprints = geo.from_wkb(
                [bytes(f.geometry().ExportToWkb()) for f in layer]
            )
            self.assertEqual(len(footprints), 276_936)
            original = intersections(self.before, footprints)
            self.assertEqual(len(original), 6)
            layer.SetAttributeFilter("id = 'B-0516-10948'")
            (market,) = layer
            hall = geo.from_wkb(bytes(market.geometry().ExportToWkb()))
            for _, j in original:
                self.assertEqual(footprints[j], hall)
        drawn = intersections(self.after, footprints)
        self.assertEqual(len(drawn), len(original))
        self.assertEqual(drawn.keys(), original.keys())
        for key, contact in original.items():
            self.assertLess(contact.hausdorff_distance(drawn[key]), 1e-5, key)

    def test_shoreline_approaches_unchanged(self):
        coast = geo.union_all(
            [g.boundary for name in ("islands", "lakes") for _, g in features(name)]
        )
        band = coast.buffer(120)
        for key, original, drawing in zip(self.records, self.before, self.after):
            if original == drawing:
                continue
            before, after = original.intersection(band), drawing.intersection(band)
            self.assertEqual(before.is_empty, after.is_empty, key)
            if not before.is_empty:
                self.assertLess(before.hausdorff_distance(after), 1e-5, key)

    def test_most_mesh_kinks_resolved_without_changing_the_route(self):
        for kind in ("river", "alignment", "access_path"):
            section = [
                (g, d)
                for (r, g), d in zip(self.records.values(), self.after)
                if r["kind"] == kind
            ]
            sharp = [
                sum(np.count_nonzero(turns(line) > 25) for line in lines)
                for lines in zip(*section)
            ]
            self.assertLess(sharp[1], sharp[0] * 0.3, (kind, sharp))
            lengths = [sum(line.length for line in lines) for lines in zip(*section)]
            self.assertAlmostEqual(lengths[1] / lengths[0], 1, delta=0.04, msg=kind)

    def test_long_rural_alignments_follow_the_terrain(self):
        def straight_km(lines):
            total = 0
            for line in lines:
                xy = geo.get_coordinates(line.simplify(4))
                metres = np.linalg.norm(np.diff(xy, axis=0), axis=1)
                total += metres[metres > 1000].sum()
            return total / 1000

        for category, maximum in [
            ("river", 40),
            ("main road", 90),
            ("local road", 130),
        ]:
            drawn = [
                g
                for (r, _), g in zip(self.records.values(), self.after)
                if r.get("class", r["kind"]) == category
            ]
            with self.subTest(category=category):
                self.assertLess(straight_km(drawn), maximum)

    def test_long_straight_trails_break_up_on_pyr_and_across_the_country(self):
        def stretches(line):
            # Ignore tiny deviations invisible at island scale.
            xy = geo.get_coordinates(line.simplify(4))
            metres = np.linalg.norm(np.diff(xy, axis=0), axis=1)
            return metres[metres > 1000].sum()

        pyr = next(poly for row, poly in features("islands") if row["name"] == "Pyr")
        for island in (pyr, None):
            paths = [
                (line, self.roads[key])
                for key, (r, line) in self.land.items()
                if r["class"] == "trail" and (island is None or island.covers(line))
            ]
            before, after = [sum(map(stretches, lines)) for lines in zip(*paths)]
            self.assertLess(after, before * 0.15, (before, after))
            if island is not None:
                self.assertEqual(after, 0)


if __name__ == "__main__":
    unittest.main()
