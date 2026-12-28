"""Check the six local pedestrian DEMs against their sealed sources."""

import hashlib
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from osgeo import gdal, ogr
from pyproj import Transformer
from scipy.ndimage import map_coordinates

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mobility_terrain as mt  # noqa: E402

FOLDER = ROOT / "data/mobility"
PILOTS = {"ST-0904", "ST-0905", "LC-040305-05", "ST-0739", "ST-0516", "ST-0649"}


def original(path, x, y):
    """Independent projected bilinear sample, with a strict four-point stencil."""
    u, v = Transformer.from_crs(32744, 4326, always_xy=True).transform(x, y)
    with gdal.ExceptionMgr(), gdal.Open(str(path)) as src:
        a, dx, _, b, _, dy = src.GetGeoTransform()
        z = src.ReadAsArray().astype(float)
        z[z == src.GetRasterBand(1).GetNoDataValue()] = np.nan
    return map_coordinates(
        z, [(v - b) / dy - 0.5, (u - a) / dx - 0.5], order=1, cval=np.nan
    )


class Patches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = json.loads((FOLDER / "terrain/terrain.json").read_text())
        cls.patches = cls.meta["patches"]

    def test_inventory(self):
        self.assertEqual(set(self.patches), PILOTS)
        self.assertEqual(self.meta["edition"], "2026.8-G2")
        self.assertEqual(self.meta["resolution_m"], 2)
        for key, patch in self.patches.items():
            path = FOLDER / "terrain" / f"{key}.tif"
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(), patch["sha256"]
            )
            self.assertLess(abs(patch["mean_delta_m"]), 0.05)
            self.assertGreater(patch["rms_delta_m"], 0.002)
            self.assertLess(patch["max_abs_delta_m"], 0.85)
            self.assertLess(patch["max_slope_pct"], 65)
            self.assertEqual(patch["protected_max_delta_m"], 0)

    def test_sampler_and_edges(self):
        for key, patch in self.patches.items():
            with self.subTest(key=key):
                model = mt.Terrain(FOLDER, key)
                with (
                    gdal.ExceptionMgr(),
                    gdal.Open(str(FOLDER / "terrain" / f"{key}.tif")) as src,
                ):
                    self.assertEqual(
                        src.GetSpatialRef().GetAuthorityCode(None), "32744"
                    )
                    a, dx, _, b, _, dy = src.GetGeoTransform()
                    self.assertEqual((dx, dy), (2, -2))
                    arr = src.ReadAsArray().astype(float)
                    arr[arr == src.GetRasterBand(1).GetNoDataValue()] = np.nan
                rows, cols = np.indices(arr.shape)
                x, y = a + (cols + 0.5) * dx, b + (rows + 0.5) * dy
                np.testing.assert_allclose(
                    model.at(x[::5, ::5], y[::5, ::5]),
                    arr[::5, ::5],
                    atol=0.0002,
                    rtol=0,
                )
                edge = np.minimum.reduce([rows, cols, rows[::-1], cols[:, ::-1]]) < 2
                parent = original(ROOT / patch["source"], x[edge], y[edge])
                known = np.isfinite(parent) & np.isfinite(arr[edge])
                self.assertGreater(known.sum(), 100)
                np.testing.assert_allclose(
                    arr[edge][known], parent[known], atol=0.0002, rtol=0
                )
                xout = x[edge] + np.where(cols[edge] < 2, -10.0, 10.0)
                yout = y[edge] + np.where(rows[edge] < 2, 10.0, -10.0)
                expected = original(ROOT / patch["source"], xout, yout)
                actual = model.at(xout, yout)
                np.testing.assert_allclose(
                    actual[known & np.isfinite(expected)],
                    expected[known & np.isfinite(expected)],
                    atol=0.0002,
                    rtol=0,
                )
                self.assertTrue(np.isnan(model.at(0.0, 0.0)))

    def test_outer_tile_transition(self):
        project = Transformer.from_crs(4326, 32744, always_xy=True)
        with (
            gdal.ExceptionMgr(),
            gdal.Open(str(ROOT / "data/national/orvan_25m.tif")) as src,
        ):
            a, dx, _, b, _, dy = src.GetGeoTransform()
            lat = b + dy * (np.arange(src.RasterYSize) + 0.5)
        # A walker crossing the outermost 25 m column should join the
        # national surface continuously even between coarse grid centres.
        x, y = project.transform(np.full_like(lat, a + 0.501 * dx), lat)
        terrain = mt.Terrain(FOLDER, "ST-0904")
        expected = original(ROOT / "data/reference/basemaps/elevation_100m.tif", x, y)
        np.testing.assert_allclose(terrain.at(x, y), expected, atol=0.0002, rtol=0)

    def test_built_footprints_and_square(self):
        # Rasterise directly from the two G2 sources, independently of the
        # Shapely buffers and selectors used when building the surface.
        with (
            gdal.ExceptionMgr(),
            ogr.ExceptionMgr(),
            gdal.OpenEx(
                str(ROOT / "data/reference/addresses/addresses.gpkg"), gdal.OF_VECTOR
            ) as addr,
            gdal.OpenEx(
                str(ROOT / "data/reference/solmara.gpkg"), gdal.OF_VECTOR
            ) as national,
        ):
            for key, patch in self.patches.items():
                if key == "ST-0739":
                    self.assertEqual(patch["roofs"], 0)
                    continue
                with gdal.Open(str(FOLDER / "terrain" / f"{key}.tif")) as src:
                    test = gdal.GetDriverByName("MEM").Create(
                        "", src.RasterXSize, src.RasterYSize, 1, gdal.GDT_Byte
                    )
                    test.SetSpatialRef(src.GetSpatialRef())
                    test.SetGeoTransform(src.GetGeoTransform())
                    a, dx, _, b, _, dy = src.GetGeoTransform()
                    arr = src.ReadAsArray()
                for owner, name in [
                    (addr, "structures"),
                    (national, "market_perimeter"),
                ]:
                    layer = owner.GetLayerByName(name)
                    layer.SetSpatialFilterRect(*patch["extent"])
                    gdal.RasterizeLayer(test, [1], layer, burn_values=[1])
                rows, cols = np.nonzero(test.ReadAsArray())
                self.assertGreater(len(rows), 0, key)
                expected = original(
                    ROOT / patch["source"], a + (cols + 0.5) * dx, b + (rows + 0.5) * dy
                )
                np.testing.assert_allclose(
                    arr[rows, cols], expected, atol=0.0002, rtol=0
                )

    def test_garden_flights(self):
        for key, x, y, ux, uy, rise in [
            ("ST-0904", 384750.214, 8835680.014, 0.102957, 0.994686, 0.80),
            ("ST-0905", 376016.447, 8880674.179, 0.772061, -0.635549, 0.95),
            ("LC-040305-05", 379145.587, 8867032.725, -0.789879, 0.613263, 0.60),
        ]:
            model = mt.Terrain(FOLDER, key)
            along = np.linspace(-2, 2, 17)
            z = model.at(x + along * ux, y + along * uy)
            self.assertTrue(np.all(np.diff(z) > 0), key)
            self.assertAlmostEqual(z[-1] - z[0], rise, delta=0.06, msg=key)
            self.assertAlmostEqual(model.at(x, y), z[8], places=7)
            self.assertGreater(self.patches[key]["stair"]["roof_distance_m"], 8)

    def test_jetty_is_not_land(self):
        model = mt.Terrain(FOLDER, "ST-0739")
        x, y = 407441.65858346294, 8803489.865707634
        self.assertAlmostEqual(model.at(x, y), 1.60, delta=0.01)
        self.assertTrue(np.isnan(model.at(x + 14.54, y - 6.68)))
        self.assertTrue(np.isfinite(model.at(x - 15, y + 6.68)))


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        FOLDER = Path(sys.argv.pop(1))
    unittest.main()
