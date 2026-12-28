"""Reconstruct administrative areas from the exported chart and check membership."""

from collections import Counter
from pathlib import Path
import sys
import unittest

import numpy as np
from osgeo import ogr
from pyproj import Transformer
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
UTM = Transformer.from_crs(4326, 32744, always_xy=True)
ogr.UseExceptions()


def read(db, name):
    layer = db.GetLayerByName(name)
    crs = layer.GetSpatialRef().GetAuthorityCode(None)
    shapes = sh.from_wkb([bytes(f.geometry().ExportToWkb()) for f in layer])
    if crs == "4326":
        return sh.transform(shapes, UTM.transform, interleaved=False)
    if crs != "32744":
        raise ValueError(f"Unexpected CRS {crs} in {name}")
    return shapes


class Faces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ogr.Open(str(FOLDER / "chart.gpkg"), 0) as chart:
            # Administrative units include inland water. A lake must never
            # become a separate commune or break the line between two units.
            cls.land = sh.MultiPolygon(
                [sh.Polygon(p.exterior) for p in read(chart, "islands")]
            )
            cls.lakes = read(chart, "lakes")
            cls.lines = read(chart, "boundaries")
            cls.levels = np.array(
                [f["level"] for f in chart.GetLayerByName("boundaries")]
            )
        with ogr.Open(str(ROOT / "data/current/solmara.gpkg"), 0) as db:
            cls.source = {i: read(db, f"adm{i}") for i in (1, 2, 3)}
            cls.centres = np.concatenate(
                [
                    read(db, name)
                    for name in (
                        "places",
                        "communities",
                        "services",
                        "addresses",
                        "residential_points",
                    )
                ]
            )
        with ogr.Open(str(ROOT / "data/addresses/addresses.gpkg"), 0) as db:
            cls.extension = {
                name: sh.STRtree(read(db, name))
                for name in ("doors", "structures", "lots")
            }

    def test_exact_coastal_joins_without_overhangs(self):
        ends = Counter(
            xy for line in self.lines for xy in (line.coords[0], line.coords[-1])
        )
        self.assertEqual(Counter(ends.values()), {1: 61, 3: 65})
        tips = sh.MultiPoint([xy for xy, n in ends.items() if n == 1])
        network = sh.multilinestrings(self.lines)
        coast = self.land.boundary
        self.assertTrue(network.is_simple)
        self.assertEqual(sh.distance(sh.get_parts(tips), coast).max(), 0)
        self.assertTrue(coast.intersection(network).equals(tips))
        self.assertTrue(self.land.covers(network))

    def test_one_continuous_shared_border_on_each_lake(self):
        network = sh.multilinestrings(self.lines)
        self.assertEqual(len(self.lakes), 2)
        for lake in self.lakes:
            # Each bank has two administrative strokes and a third arriving
            # from inland. No part of a stroke should lie in open water.
            self.assertTrue(network.relate_pattern(lake, "F**F*****"))
            touched = self.lines[sh.intersects(self.lines, lake)]
            self.assertEqual(len(touched), 3)
            self.assertEqual(sum(sh.length(sh.intersection(touched, lake)) > 0), 2)
            contact = network.intersection(lake.boundary)
            shared = sh.line_merge(contact)
            self.assertTrue(contact.equals(shared))
            self.assertEqual(shared.geom_type, "LineString")
            self.assertGreater(shared.length, 4000)

    def test_reconstruct_every_unit_and_compare_its_centres(self):
        self.assertEqual(len(self.centres), 33616)
        for level, count in enumerate((4, 12, 66), 1):
            with self.subTest(level=level):
                units = self.source[level]
                self.assertEqual(len(units), count)
                lines = self.lines[self.levels <= level]
                network = sh.union_all([self.land.boundary, *lines])
                faces, cuts, dangles, invalid = sh.polygonize_full(
                    sh.get_parts(network)
                )
                faces = sh.get_parts(faces)
                # Provinces and districts can have multiple disconnected parts.
                parts, parents = sh.get_parts(units, return_index=True)
                self.assertEqual(len(faces), len(parts))
                self.assertTrue(sh.is_empty([cuts, dangles, invalid]).all())
                tree = sh.STRtree(faces)
                src, dst = tree.query(sh.point_on_surface(parts), predicate="within")
                np.testing.assert_array_equal(src, np.arange(len(parts)))
                np.testing.assert_array_equal(np.sort(dst), np.arange(len(faces)))
                labels = np.empty_like(parents)
                labels[dst] = parents[src]
                old, before = sh.STRtree(units).query(self.centres, predicate="within")
                new, after = tree.query(self.centres, predicate="within")
                np.testing.assert_array_equal(old, np.arange(len(self.centres)))
                np.testing.assert_array_equal(new, old)
                np.testing.assert_array_equal(labels[after], before)

                # Check whole footprints as well as the entrance points.
                # Query the same A2 index twice. Administrative polygons can
                # then use prepared predicates even on a detailed coastline.
                for name, size in (
                    ("doors", 252263),
                    ("structures", 276936),
                    ("lots", 252261),
                ):
                    with self.subTest(layer=name):
                        features = self.extension[name]
                        self.assertEqual(len(features), size)
                        before, old = features.query(units, predicate="covers")
                        after, new = features.query(faces, predicate="covers")
                        np.testing.assert_array_equal(np.sort(old), np.arange(size))
                        np.testing.assert_array_equal(np.sort(new), np.arange(size))
                        np.testing.assert_array_equal(
                            labels[after[np.argsort(new)]], before[np.argsort(old)]
                        )


if __name__ == "__main__":
    FOLDER = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else ROOT / "data/cartography"
    unittest.main()
