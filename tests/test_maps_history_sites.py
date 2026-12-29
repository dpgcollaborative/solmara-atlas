"""Verify optional district tiles using only the compact Maps checkout."""

import base64
import gzip
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HistorySites(unittest.TestCase):
    def test_tiles(self):
        paths = sorted((ROOT / "maps/history").glob("sites-*.js"))
        self.assertEqual(len(paths), 12)
        places = set()
        total = 0
        for path in paths:
            text = path.read_text()
            self.assertLess(len(text), 200_000, path.name)
            key, encoded, edition = json.loads(
                "[" + text.removeprefix("solmaraTile(").removesuffix(");\n") + "]"
            )
            self.assertEqual(key, "history-" + path.stem)
            self.assertEqual(edition, "history-v1")
            data = json.loads(gzip.decompress(base64.b64decode(encoded, validate=True)))
            for place, rows in data.items():
                self.assertNotIn(place, places)
                places.add(place)
                self.assertEqual(len(rows) % 4, 0)
                x = y = 0
                for dx, dy, first, standing in zip(*[iter(rows)] * 4):
                    x += dx
                    y += dy
                    self.assertTrue(280000 <= x < 412000 and 8790000 <= y < 8910000)
                    self.assertTrue(0 <= first <= standing <= 5)
                    total += 1
        self.assertEqual(len(places), 415)
        self.assertEqual(total, 252261)


if __name__ == "__main__":
    unittest.main()
