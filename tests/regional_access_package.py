"""Check a moved R1 study without the source tree on its module path."""

import csv
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import unittest
from osgeo import ogr

ogr.UseExceptions()


class Standalone(unittest.TestCase):
    def test_maps(self):
        for layer, count, geom in [
            ("lines", 12, ogr.wkbLineString),
            ("boarding", None, ogr.wkbPoint),
        ]:
            ds = ogr.Open(str(folder / (layer + ".geojson")), 0)
            self.assertIsNotNone(ds)
            table = ds.GetLayer()
            with (folder / "stops.csv").open() as f:
                ids = {r["node_id"] for r in csv.DictReader(f)}
            self.assertEqual(table.GetFeatureCount(), count or len(ids))
            for feature in table:
                shape = feature.GetGeometryRef()
                self.assertTrue(shape.IsValid())
                self.assertEqual(shape.GetGeometryType(), geom)
                x1, x2, y1, y2 = shape.GetEnvelope()
                self.assertTrue(75 < x1 <= x2 < 85 and -15 < y1 <= y2 < 0)

    def test_audit(self):
        with (folder / "calls.csv").open() as f:
            trips = defaultdict(list)
            calls = set()
            for row in csv.DictReader(f):
                trips[row["weather"], row["day"], row["trip"]].append(row)
                if row["departure_s"] and row["day"] == "Mon-Sat":
                    calls.add(
                        (
                            row["weather"],
                            row["line"],
                            row["node_id"],
                            int(row["departure_s"]),
                        )
                    )
        for (wx, day, trip), seq in trips.items():
            self.assertFalse(wx == "storm" and trip.startswith("FR"))
            self.assertFalse(wx != "dry" and trip.startswith("B09-"))
            self.assertEqual(list(range(len(seq))), [int(v["sequence"]) for v in seq])
            for a, b in zip(seq, seq[1:]):
                self.assertLess(int(a["departure_s"]), int(b["arrival_s"]))
                self.assertLess(int(a["cutoff_s"]), int(a["departure_s"]))
        with (folder / "access.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1245)
        self.assertEqual(len({(v["place_id"], v["weather"]) for v in rows}), 1245)
        for v in rows:
            if v["board_node"]:
                self.assertIn(
                    (
                        v["weather"],
                        v["line"],
                        v["board_node"],
                        round(float(v["departure_s"])),
                    ),
                    calls,
                )
                self.assertAlmostEqual(
                    19800 + float(v["walking_s"]) + float(v["wait_s"]),
                    float(v["departure_s"]),
                )
                self.assertGreaterEqual(
                    float(v["wait_s"]), 1800 if v["line"].startswith("FR") else 240
                )

    def test_manifest(self):
        names = set()
        for line in (folder / "SHA256SUMS").read_text().splitlines():
            p = folder / line[66:]
            names.add(line[66:])
            with p.open("rb") as f:
                self.assertEqual(
                    hashlib.file_digest(f, "sha256").hexdigest(), line[:64]
                )
        self.assertEqual(
            names,
            {
                str(p.relative_to(folder))
                for p in folder.rglob("*")
                if p.is_file() and p.name != "SHA256SUMS" and not p.name.startswith(".")
            },
        )

    def test_batch(self):
        q = dict(place="ST-0739", door="D-0739-16145", site="HF-013")

        def query(a):
            return subprocess.run(
                ["node", "query.cjs"],
                cwd=folder,
                input=json.dumps(a),
                text=True,
                capture_output=True,
            )

        result = query([q, dict(q, closed=["FR-02"])])
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, 0)
        a, b = json.loads(result.stdout)
        self.assertEqual(a["home"]["status"], "no_service")
        self.assertEqual(b["status"], "disconnected")
        invalid = query(dict(q, closed=["unlisted"]))
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(invalid.stderr.strip(), "Unknown closure")
        self.assertEqual(invalid.stdout, "")


if __name__ == "__main__":
    folder = Path(sys.argv.pop(1)).resolve()
    unittest.main()
