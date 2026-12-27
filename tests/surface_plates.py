"""Verify the offline comparison against the archived severe pulse grids."""

import base64
import io
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from osgeo import gdal
from PIL import Image
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import surface_plates as surface  # noqa: E402

RUNOFF = ROOT / "data/studies/runoff"


def decode(url):
    header, data = url.split(",")
    assert header in ("data:image/png;base64", "data:image/webp;base64")
    with Image.open(io.BytesIO(base64.b64decode(data, validate=True))) as image:
        return np.asarray(image.convert("RGBA"))


class Plates(unittest.TestCase):
    def test_depth_ramp_and_rank_bands(self):
        light = np.zeros((1, 6))
        depth = np.array([[0, 0.005, 0.015, 0.03, 0.10, 0.33]])
        ranks = np.array([[0, 50, 75, 90, 95, 99]])
        np.testing.assert_array_equal(
            surface.depth_rgb(depth, light)[0],
            [
                [250, 245, 223],
                [204, 230, 223],
                [119, 201, 196],
                [51, 159, 174],
                [20, 127, 173],
                [33, 52, 104],
            ],
        )
        np.testing.assert_array_equal(
            surface.simwe_rgb(ranks, light)[0],
            [
                [244, 237, 221],
                [250, 214, 157],
                [243, 165, 103],
                [220, 99, 60],
                [166, 53, 65],
                [89, 36, 75],
            ],
        )

    def test_mismatched_masks_rejected(self):
        with self.assertRaisesRegex(ValueError, "mask"):
            surface.overlap_rgb(
                np.array([[1.0, -9999]]), np.array([[30, 50]]), np.zeros((1, 2))
            )

    def test_shifted_grid_is_rejected_before_rendering(self):
        source = ROOT / "data/national/orvan_25m.tif"
        with gdal.Open(str(RUNOFF / "orvan_severe_depth.tif")) as src:
            gt = src.GetGeoTransform()
            shifted = (gt[0] + gt[1], *gt[1:])
            ref = (src.ReadAsArray(), shifted, src.GetProjection())
        with self.assertRaisesRegex(ValueError, "alignment"):
            surface.hillshade(source, ref)

    def test_maps_match_projected_sources_and_audit(self):
        maps = json.loads(
            json.dumps(surface.plates(ROOT / "data/current"), allow_nan=False)
        )
        audit = json.loads((RUNOFF / "audit.json").read_text())["pulse"]
        self.assertEqual(set(maps), set(audit))
        project = Transformer.from_crs(4326, 32744, always_xy=True).transform
        centres = {"marindi": (79.191008, -10.332713), "orvan": (79.946209, -10.532030)}
        for site, tile in maps.items():
            with self.subTest(site=site):
                with gdal.Open(str(RUNOFF / f"{site}_severe_depth.tif")) as src:
                    depth = src.ReadAsArray()
                    gt = src.GetGeoTransform()
                    active = src.GetRasterBand(1).GetMaskBand().ReadAsArray() != 0
                with gdal.Open(str(RUNOFF / f"{site}_severe_simwe_pct.tif")) as src:
                    ranks = src.ReadAsArray()
                self.assertEqual(tile["cell_m"], gt[1])
                self.assertEqual((tile["height"], tile["width"]), depth.shape)
                self.assertEqual(active.sum(), audit[site]["cells"])
                x, y = project(*centres[site])
                np.testing.assert_allclose(
                    tile["anchor"],
                    [(x - gt[0]) / gt[1], (y - gt[3]) / gt[5]],
                    atol=0.01,
                )
                pixels = {
                    mode: decode(tile[mode]) for mode in ("depth", "simwe", "overlap")
                }
                for image in pixels.values():
                    np.testing.assert_array_equal(image[:, :, 3], active * 255)
                # Shading shifts channels equally, so these colour differences
                # detect swapped layers or spatial shifts even in the shadows.
                simwe = pixels["simwe"].astype(int)
                purple = simwe[:, :, 2] - simwe[:, :, 1] > 25
                np.testing.assert_array_equal(purple & active, ranks >= 99)
                water = pixels["depth"]
                deep = water[:, :, 2] > water[:, :, 1]
                self.assertTrue(deep[depth >= 0.1].all())
                self.assertFalse(deep[active & (depth <= 0.015)].any())
                rgb = pixels["overlap"][:, :, :3]
                # The published grids have no ties at the 99th percentile.
                a = depth > np.percentile(depth[active], 99)
                b = ranks > 99
                for region, colour in (
                    (a & ~b, [0, 110, 176]),
                    (b & ~a, [223, 83, 30]),
                    (a & b, [80, 19, 78]),
                ):
                    np.testing.assert_array_equal(np.all(rgb == colour, axis=2), region)
                score = (a & b).sum() / (a | b).sum()
                self.assertAlmostEqual(
                    score, audit[site]["method_top_jaccard"], places=5
                )
                self.assertGreater(rgb[active & ~(a | b), 0].std(), 4)


if __name__ == "__main__":
    unittest.main()
