"""Build and check walking terrain in scratch. Pass --all for the full atlas."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

import numpy as np
from osgeo import gdal
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from map_districts import shapes  # noqa: E402
import mobility_terrain as mt  # noqa: E402
import mobility_n_terrain as terrain  # noqa: E402

S1 = mt.G2 / "terraces/terraces.gpkg"
M1 = ROOT / "data/mobility/terrain"
FULL = "--all" in sys.argv


def query(path, sql):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute(sql).fetchall()


class NationalTerrain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilots = json.loads((M1 / "terrain.json").read_text())["patches"]
        cls.sites = query(S1, "SELECT place_id,door_id,geom,steps FROM approaches")
        sample = (
            set(cls.pilots) | {r[0] for r in cls.sites} | {"LC-010304-05", "ST-0012"}
        )
        rows = query(mt.ADDRESS, "SELECT id,geom,name,zone FROM localities")
        cls.places = {
            k: dict(x=p.x, y=p.y, name=name, zone=zone)
            for (k, _, name, zone), p in zip(rows, shapes(r[1] for r in rows))
            if FULL or k in sample
        }
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        cls.report = terrain.build(cls.folder, cls.places)
        cls.patches = cls.report["patches"]

    def test_inventory_and_rebuild_guard(self):
        directory = self.folder / "terrain"
        self.assertEqual(
            self.report, json.loads((directory / "terrain.json").read_text())
        )
        self.assertEqual(self.report["seal"], mt.SEAL)
        self.assertEqual(self.report["resolution_m"], 2)
        self.assertEqual(
            self.report["sources"]["data/reference/terraces/terraces.gpkg"],
            mt.digest(S1),
        )
        self.assertEqual(set(self.patches), set(self.places))
        if FULL:
            self.assertEqual(len(self.patches), 415)
        self.assertEqual(
            {p.name for p in directory.iterdir()},
            {"terrain.json"} | {key + ".tif" for key in self.places},
        )
        with self.assertRaises(FileExistsError):
            terrain.build(self.folder, self.places)
        for key, patch in self.patches.items():
            path = directory / (key + ".tif")
            self.assertEqual(mt.digest(path), patch["sha256"])
            if key in self.pilots:
                self.assertEqual(path.read_bytes(), (M1 / path.name).read_bytes())
                self.assertEqual(patch, self.pilots[key])
                continue
            self.assertIsNone(patch["stair"])
            self.assertEqual(patch["centre"], [self.places[key][v] for v in ("x", "y")])
            self.assertGreater(patch["valid_cells"], 0)
            with gdal.ExceptionMgr(), gdal.Open(str(path)) as src:
                self.assertEqual(src.GetSpatialRef().GetAuthorityCode(None), "32744")
                a, dx, rx, b, ry, dy = src.GetGeoTransform()
                self.assertEqual((dx, rx, ry, dy), (2, 0, 0, -2))
                self.assertEqual(
                    patch["extent"],
                    [a, b - 2 * src.RasterYSize, a + 2 * src.RasterXSize, b],
                )
                self.assertEqual(src.GetRasterBand(1).GetNoDataValue(), -9999)

    def test_sites_keep_gates_levels_and_split_roofs(self):
        models = {
            k: terrain.Terrain(self.folder, k) for k in {r[0] for r in self.sites}
        }
        self.assertEqual(len(self.sites), 26)
        self.assertEqual(sum(r[3] for r in self.sites), 97)
        for (key, door, _, _), approach in zip(
            self.sites, shapes(r[2] for r in self.sites)
        ):
            self.assertIn(door, self.patches[key]["terrace_doors"])
            self.assertTrue(sh.box(*self.patches[key]["extent"]).contains(approach))
            xyz = sh.get_coordinates(approach, include_z=True)[[0, -1]]
            np.testing.assert_allclose(
                models[key].at(*xyz[:, :2].T), xyz[:, 2], atol=0.00006, rtol=0
            )
        rows = query(
            S1,
            "SELECT t.place_id,p.geom,p.level_m FROM platforms p JOIN terraces t USING(building_id)",
        )
        self.assertEqual(len(rows), 39)
        for (key, _, height), geom in zip(rows, shapes(r[1] for r in rows)):
            model = models[key]
            point = geom.representative_point()
            self.assertAlmostEqual(model.at(point.x, point.y), height, delta=0.00006)
            tile = model.local
            left, bottom, right, top = geom.bounds
            x = tile.x + 1 + np.arange(tile.z.shape[1]) * 2
            y = tile.y - 1 - np.arange(tile.z.shape[0]) * 2
            x, y = np.meshgrid(
                x[(x >= left) & (x <= right)], y[(y >= bottom) & (y <= top)]
            )
            inside = sh.contains_xy(geom, x, y)
            self.assertTrue(inside.any())
            np.testing.assert_allclose(
                tile.sample(x[inside], y[inside]), height, atol=0.00006, rtol=0
            )
            np.testing.assert_allclose(
                model.at(x[inside], y[inside]), height, atol=0.00006, rtol=0
            )

    def test_coarse_parent_at_seams_buildings_and_beyond(self):
        key = "ST-0012"
        model = terrain.Terrain(self.folder, key)
        grid = model.local
        self.assertEqual(grid.z.shape, (501, 501))
        rows, cols = np.indices(grid.z.shape)
        x, y = grid.x + 1 + 2 * cols, grid.y - 1 - 2 * rows
        base = mt.parent(key, x, y)
        np.testing.assert_array_equal(grid.valid, np.isfinite(base))
        buildings = mt.nearby("structures", sh.box(*self.patches[key]["extent"]))
        self.assertTrue(len(buildings))
        protected = sh.intersects_xy(sh.union_all(buildings), x, y)
        edge = np.minimum.reduce([rows, cols, 500 - rows, 500 - cols]) <= 2
        fixed = (edge | protected) & np.isfinite(base)
        np.testing.assert_allclose(grid.z[fixed], base[fixed], atol=0.0002, rtol=0)
        self.assertGreater(np.nanmax(abs(grid.z - base)), 0.002)
        self.assertLess(np.nanmax(abs(grid.z - base)), 0.09)
        outer = (x[0] + 800, y[0] + 800)
        np.testing.assert_allclose(
            model.at(*outer), mt.parent(key, *outer), atol=0.0002
        )
        self.assertTrue(np.isnan(model.at(0, 0)))


if __name__ == "__main__":
    if FULL:
        sys.argv.remove("--all")
    unittest.main()
