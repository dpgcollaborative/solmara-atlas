"""Test shoreline shape, displacement and constraints on the 2026.7 geography."""

from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import map_shores as shore  # noqa: E402


class Shores(unittest.TestCase):
    def test_rounding_keeps_control_points_and_area(self):
        polygon = sh.box(0, 0, 3500, 2300)
        fixed = np.array([[0, 430], [1700, 2300], [3500, 400], [1000, 0]])
        tree = cKDTree(fixed)

        def run():
            return shore.sculpt(
                polygon.exterior, tree, lambda xy: np.zeros(len(xy)), 32, False
            )

        ring = run()
        self.assertTrue(ring.is_ring)
        self.assertTrue(ring.equals_exact(run(), 1e-8))
        self.assertGreater(len(ring.coords), 400)
        self.assertLess(abs(sh.Polygon(ring).area - polygon.area), 1)
        self.assertLess(np.max(sh.distance(sh.points(fixed), ring)), 1e-6)
        self.assertGreater(sh.hausdorff_distance(ring, polygon.exterior), 50)
        self.assertLess(sh.hausdorff_distance(ring, polygon.exterior), 220)
        self.assertGreater(sh.Polygon(ring).symmetric_difference(polygon).area, 10000)

    def test_sheltered_reaches_quieter_than_exposed_cliffs(self):
        poly = sh.box(0, 0, 6000, 6000)
        control = cKDTree([[0, 0]])

        def roughness(relief):
            line = shore.sculpt(
                poly.exterior, control, lambda xy: np.full(len(xy), relief), 13, False
            )
            a = np.array(line.coords)
            y = a[(a[:, 0] > 800) & (a[:, 0] < 5200) & (a[:, 1] < 300), 1]
            return np.std(np.diff(y, n=2))

        self.assertGreater(roughness(325), roughness(0) * 1.5)

    def test_site_audit(self):
        if not Path("data/current/solmara.gpkg").exists():
            self.fail("Run this integration test in the atlas root")
        islands, lakes, stats = shore.refine(ROOT / "data/current/solmara.gpkg")
        self.assertEqual(set(islands), {"Solmara", "Pyr", "Nor"})
        self.assertEqual(set(lakes), {"Lake Indara", "Lake Brenna"})
        self.assertEqual(len(islands["Solmara"].interiors), 2)
        # At 20 m/pixel, coves should read as sheltered curves but rocky
        # sections must still carry visible detail below a 100 m length scale.
        for k in ("Nor", "Pyr"):
            ring = islands[k].exterior
            xy = sh.get_coordinates(
                sh.line_interpolate_point(ring, np.arange(0, ring.length, 20))
            )
            fine = np.linalg.norm(
                xy - gaussian_filter1d(xy, 4, axis=0, mode="wrap"), axis=1
            )
            self.assertGreater(np.percentile(fine, 90), 13)
            self.assertLess(np.percentile(fine, 25), 4)
        self.assertTrue(sh.is_valid(sh.MultiPolygon(list(islands.values()))))
        for lake in lakes.values():
            self.assertTrue(
                any(lake.equals(sh.Polygon(h)) for h in islands["Solmara"].interiors)
            )
        for label, metric in stats["rings"].items():
            self.assertLess(abs(metric["area_change_m2"]), 1, label)
            self.assertLessEqual(metric["maximum_shift_m"], 220, label)
            self.assertGreater(
                metric["new_vertices"], metric["original_vertices"] * 20, label
            )
        for layer, n in {
            "doors": 252263,
            "structures": 276936,
            "walks": 252263,
        }.items():
            self.assertEqual(stats["address_inventory"][layer], n)
            self.assertGreater(stats["checked"]["a2_" + layer], 0)
        self.assertEqual(stats["checked"]["places"], 415)
        self.assertEqual(stats["checked"]["addresses"], 16772)
        self.assertEqual(stats["checked"]["walk_paths"], 32633)
        self.assertEqual(stats["checked"]["net_crossings"], 173)
        self.assertEqual(stats["checked"]["water_reaches"], 341)
        self.assertEqual(stats["checked"]["net_edges"], 1272)
        self.assertEqual(stats["changed_relations"], 0)


if __name__ == "__main__":
    unittest.main()
