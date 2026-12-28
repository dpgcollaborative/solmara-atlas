"""Audit the standalone atlas against the scenario totals and the source geometry."""

from pathlib import Path
import base64
import sys
import re
import json
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from population_households import read_csv  # noqa: E402

STAGE = Path(sys.argv.pop(1)).resolve()


class Export(unittest.TestCase):
    def test_self_contained(self):
        page = (STAGE / "Population.html").read_text()
        self.assertNotRegex(page, r'(?i)\s(?:src|href)=[\'"](?:https?:|file:|/[^/])')
        self.assertNotIn("@DATA@", page)
        self.assertNotRegex(page, r"(?:/Users/|/Volumes/|D-0516-1)")
        blob = json.loads(
            re.search(
                r'<script type="application/json" id="data">(.*?)</script>', page, re.S
            )[1]
        )
        self.assertEqual(blob["edition"], "2026.8-P1")
        self.assertEqual(
            set(blob["places"]), {r["place_id"] for r in read_csv(STAGE / "places.csv")}
        )
        self.assertEqual(len(blob["inventory"]), 132)
        self.assertEqual(len(blob["events"]), 48)
        self.assertEqual(len(blob["districts"]), 12)
        self.assertEqual(len(blob["schedules"]), 128)
        self.assertEqual(blob["people"]["XS"]["age6_11"], 143108)
        self.assertEqual(blob["people"]["ST-0904"]["age6_11"], 167)
        self.assertEqual(blob["people"]["ST-0649"]["age6_11_weak_min"], 21000)
        raw = base64.b64decode(blob["map"]["relief"], validate=True)
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", raw[16:24]), (1496, 1336))
        self.assertGreater(len(raw), 50000)
        for k, r in blob["places"].items():
            self.assertTrue(0 < r["x"] < 748 and 0 < r["y"] < 668)
            self.assertEqual(sum(r["ages"]), r["residents"])
            self.assertEqual(sum(row[2] for row in r["cells"]), r["residents"])
            self.assertGreaterEqual(r["residents"], r["reg"]["births"])
            self.assertGreaterEqual(r["school"]["primary_demand"], 0)
        self.assertEqual(
            sum(len(x["ages"]) for x in blob["places"].values()), 101 * 415
        )


if __name__ == "__main__":
    unittest.main()
