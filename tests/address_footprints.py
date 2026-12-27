"""Regression tests for bent walls and repeated plans on curving streets."""

from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from address_model import PILOTS, frontage, layout  # noqa: E402
from address_footprints import refine  # noqa: E402


class Footprints(unittest.TestCase):
    def test_curved_streets(self):
        for key in (*PILOTS, "ST-0907"):
            with self.subTest(key=key):
                urban = key in ("ST-0516", "ST-0649")
                area = s.box(400000, 8500000, 400600, 8500600)
                lots, _ = layout(
                    key, area, area, 37, 300, urban, key == "ST-0904", key == "ST-0739"
                )
                stock = [
                    dict(
                        shape=b,
                        lot=lot,
                        existing=None,
                        target=t,
                        side=side,
                        slot=slot,
                        hh=2,
                    )
                    for b, lot, t, _, side, _, slot in lots
                ]
                stock[0]["existing"] = {"id": "inherited"}
                before = [r.copy() for r in stock]
                refine(stock, key, urban)
                self.assertIs(stock[0]["shape"], before[0]["shape"])
                sides, offsets, setbacks, ratios = set(), [], [], []
                for item, original in zip(stock[1:], before[1:], strict=True):
                    shape = item["shape"]
                    self.assertEqual(item, {**original, "shape": shape})
                    self.assertTrue(
                        shape.is_valid and item["lot"].contains_properly(shape)
                    )
                    self.assertTrue(shape.exterior.is_ccw)
                    self.assertAlmostEqual(shape.area, original["shape"].area, places=6)
                    wall = np.diff(s.get_coordinates(shape), axis=0)
                    self.assertIn(len(wall), (4, 6))
                    self.assertTrue(
                        np.allclose(
                            (wall * np.roll(wall, 1, axis=0)).sum(axis=1), 0, atol=1e-6
                        )
                    )
                    pad = s.get_coordinates(item["lot"])
                    i = 0 if item["side"] == 1 else 2
                    along = pad[i + 1] - pad[i]
                    along /= np.linalg.norm(along)
                    inward = np.array([-along[1], along[0]])
                    xy = (s.get_coordinates(shape)[:-1] - pad[i]) @ np.stack(
                        (along, inward)
                    ).T
                    self.assertEqual(len(np.unique(xy[:, 1].round(4))), len(wall) // 2)
                    centres = s.get_coordinates([item["lot"].centroid, shape.centroid])
                    offsets.append((centres[1] - centres[0]) @ along)
                    setbacks.append(xy[:, 1].min())
                    ratios.append(np.ptp(xy[:, 0]) / np.ptp(xy[:, 1]))
                    if len(wall) == 6:
                        x, y = xy.min(axis=0)
                        a, b = xy.max(axis=0)
                        for j, corner in enumerate(((x, y), (a, y), (a, b), (x, b))):
                            if np.linalg.norm(xy - corner, axis=1).min() > 0.1:
                                sides.add(j)
                    door, gate = frontage(shape, item["lot"], item["target"])
                    self.assertLess(
                        shape.intersection(s.LineString([door, gate])).length, 1e-6
                    )
                self.assertEqual(sides, set(range(4)))
                self.assertGreater(np.std(offsets), 0.55)
                self.assertGreater(np.std(setbacks), 0.75)
                self.assertGreater(np.std(ratios), 0.15)
                refine(before, key, urban)
                self.assertEqual(before, stock)

    def test_no_infill(self):
        refine([], "ST-0907", False)


if __name__ == "__main__":
    unittest.main()
