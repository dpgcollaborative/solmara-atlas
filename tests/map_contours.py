"""Cartographic contour checks against the national elevation grid."""

import json
from pathlib import Path
import sys
import unittest

import numpy as np
from osgeo import gdal, ogr
from pyproj import Transformer
from scipy import ndimage
import shapely as geo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import map_contours as contours  # noqa: E402

gdal.UseExceptions()
ogr.UseExceptions()


class Contours(unittest.TestCase):
    def test_saddle_and_point_summits(self):
        y, x = np.mgrid[-10:11, -18:19]
        # Two cones with a 160 m saddle and exact 400 m point summits.
        z = np.maximum(0, 400 - 40 * np.hypot(abs(x) - 6, y))
        lines, stats = contours.trace(z, (80, 0.00091, 0, -10, 0, -0.0009))
        self.assertEqual(sorted(h for h, _ in lines), [100, 200, 200, 300, 300])
        self.assertTrue(geo.is_simple(geo.multilinestrings([g for _, g in lines])))
        self.assertTrue(all(g.is_ring for _, g in lines))
        self.assertEqual(stats["index_contours"], 0)

    def test_open_boundary_is_an_error(self):
        z = np.tile(np.arange(20) * 20, (20, 1))
        with self.assertRaisesRegex(ValueError, "Open contour"):
            contours.trace(z, (80, 0.00091, 0, -10, 0, -0.0009))

    def test_national_display(self):
        package = ROOT / "data/current/solmara.gpkg"
        lines, stats = contours.refine(package)
        json.dumps(stats, allow_nan=False)
        levels, paths = zip(*lines)
        self.assertEqual(set(levels), set(range(100, 3000, 100)))
        self.assertEqual(stats["index_contours"], sum(h % 500 == 0 for h in levels))
        self.assertTrue(all(g.geom_type == "LineString" and g.is_ring for g in paths))
        self.assertTrue(geo.is_simple(geo.multilinestrings(paths)))
        self.assertGreater(min(geo.Polygon(g).area for g in paths), 9_000)
        vertices = int(sum(geo.get_num_coordinates(paths)))
        self.assertGreater(vertices, 60_000)
        self.assertLessEqual(vertices, 130_000)

        model = ogr.Open(str(package))
        wgs = Transformer.from_crs(32744, 4326, always_xy=True)
        lonlat = geo.transform(paths, wgs.transform, interleaved=False)

        def features(layer):
            return [
                geo.from_wkb(bytes(f.geometry().ExportToWkb()))
                for f in model.GetLayerByName(layer)
            ]

        dry = geo.union_all(features("islands")) - geo.union_all(features("lakes"))
        geo.prepare(dry)
        self.assertTrue(geo.contains(dry, lonlat).all())
        peaks = features("summits")
        for peak, level in zip(peaks, [2400, 2900, 2400], strict=True):
            self.assertTrue(
                any(
                    geo.Polygon(g).contains(peak)
                    for h, g in zip(levels, lonlat)
                    if h == level
                )
            )

        # Check whole segments against the original raster, including bends
        # and long chords between points retained by visual simplification.
        grid = gdal.Open(str(ROOT / "data/national/elevation_100m.tif"))
        west, dx, _, north, _, dy = grid.GetGeoTransform()
        samples, parent = geo.get_coordinates(
            geo.segmentize(lonlat, 0.0002), return_index=True
        )
        x, y = samples.T
        observed = ndimage.map_coordinates(
            grid.ReadAsArray(),
            [(y - north) / dy - 0.5, (x - west) / dx - 0.5],
            order=1,
        )
        error = abs(observed - np.asarray(levels)[parent])
        self.assertLess(error.max(), 4)
        self.assertLess(np.percentile(error, 99), 1)


if __name__ == "__main__":
    unittest.main()
