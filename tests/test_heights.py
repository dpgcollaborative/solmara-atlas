"""Verify the offline miniature's elevation samples against the atlas."""

import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class HeightTests(unittest.TestCase):
    def test_cell_centres_and_elevations_in_feature_order(self):
        source = ROOT / "data/source/solmara-2026.4.gpkg"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
            heights = [
                height
                for (height,) in db.execute(
                    "SELECT elevation_m FROM elevation_cells ORDER BY fid"
                )
            ]
        script = (ROOT / "miniature/heights.js").read_text(encoding="utf-8")
        prefix = "globalThis.solmaraHeights = "
        self.assertTrue(script.startswith(prefix) and script.endswith(";\n"))
        samples = json.loads(script[len(prefix) : -2])
        self.assertEqual([height for lon, lat, height in samples], heights)
        self.assertEqual(len({(x, y) for x, y, _ in samples}), len(heights))
        for lon, lat, _ in samples:
            self.assertEqual(lon, round(lon, 6))
            self.assertEqual(lat, round(lat, 6))
        self.assertEqual(samples[0], [79.832801, -9.885834, 1])
        self.assertEqual(
            samples[heights.index(max(heights))], [79.824337, -10.370505, 3000]
        )
        self.assertEqual(samples[-1], [79.742613, -10.927552, 45])
