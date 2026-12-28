"""Small independent OGR readback of walking graph and physical stairs."""

from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

from osgeo import gdal, ogr
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from mobility_gis import Writer  # noqa: E402


def sample(key):
    # Downhill directed edge, but the physical stair is numbered uphill.
    return {
        "key": key,
        "name": "Hillside",
        "nodes": [
            [380000, 8800000, 15.0],
            [380001.8, 8800002.4, 15.6],
            [380002, 8800003, None],
        ],
        "edges": [
            [1, 0, "stairs", "L-1", 3.06, -20, 1.4, 4, 1, 0, 1, 0, 1],
            [0, 2, "ramp", "R-1", 3.606, None, None, -1, 0, None, -1, -1, 2],
            [1, 2, "lane", "G-1", 0.632, None, 1.25, 0, 2, 1.5, -1, 0, 0],
        ],
        "doors": [[2, key + "-D", "Maison étoilée", 4, 2, key + "-B"]],
        "targets": [[0, "Lower gate"]],
        "flights": [[0, 1, "L-1", 4, 1.4, 0.60, 0.3, 0.9]],
    }


class Export(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("AGENT_SCRATCH"))
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "mobility.gpkg"

    def test_roundtrip(self):
        with Writer(self.root) as out:
            for i in range(6):
                out.add(sample(f"P{i}"))
        with closing(sqlite3.connect(self.file.as_uri() + "?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("pragma integrity_check").fetchone(), ("ok",))
            for layer, count in {
                "links": 18,
                "doors": 6,
                "destinations": 6,
                "landings": 12,
                "step_edges": 24,
            }.items():
                self.assertEqual(
                    db.execute(f"select count(*) from {layer}").fetchone()[0], count
                )
                self.assertEqual(
                    db.execute(f"select count(*) from rtree_{layer}_geom").fetchone()[
                        0
                    ],
                    count,
                )
            self.assertEqual(
                db.execute("""select from_node,to_node,source_id,grade_pct,steps,phase,from_m,to_m
              from links where place_id='P2' order by edge_index""").fetchall(),
                [
                    (1, 0, "L-1", -20.0, 4, 1, 15.6, 15.0),
                    (0, 2, "R-1", None, -1, 2, 15.0, None),
                    (1, 2, "G-1", None, 0, 0, 15.6, None),
                ],
            )
            self.assertEqual(
                db.execute(
                    "select id,building_id,label,elevation_m,node,residents,households from doors where place_id='P3'"
                ).fetchone(),
                ("P3-D", "P3-B", "Maison étoilée", None, 2, 4, 2),
            )
            self.assertEqual(
                db.execute(
                    "select label,node,elevation_m from destinations where place_id='P5'"
                ).fetchone(),
                ("Lower gate", 0, 15.0),
            )
        with (
            gdal.ExceptionMgr(),
            ogr.ExceptionMgr(),
            gdal.OpenEx(str(self.file), gdal.OF_VECTOR) as dataset,
        ):
            for layer in dataset:
                self.assertEqual(layer.GetSpatialRef().GetAuthorityCode(None), "32744")

            def read(name):
                layer = dataset.GetLayerByName(name)
                layer.SetAttributeFilter("place_id='P0'")
                return [
                    (f.items(), sh.from_wkb(bytes(f.geometry().ExportToWkb())))
                    for f in layer
                ]

            links = read("links")
            self.assertEqual(tuple(links[0][1].coords[0]), (380001.8, 8800002.4))
            steps = read("step_edges")
            self.assertEqual(len(steps), 4)
            for i, (r, g) in enumerate(steps):
                self.assertEqual(
                    (r["lane_id"], r["edge_index"], r["phase"], r["step_no"]),
                    ("L-1", 0, 1, i + 1),
                )
                self.assertAlmostEqual(r["base_m"], 15 + i * 0.15)
                self.assertAlmostEqual(r["top_m"], 15 + (i + 1) * 0.15)
                self.assertAlmostEqual(g.length, 1.4)
                self.assertAlmostEqual(
                    g.centroid.distance(sh.Point(380000, 8800000)), 0.9 + i * 0.3
                )
            pads = read("landings")
            self.assertEqual([r["elevation_m"] for r, g in pads], [15.0, 15.6])
            for _, g in pads:
                self.assertTrue(g.is_valid)
                self.assertAlmostEqual(g.area, 1.4 * 0.9)
            self.assertAlmostEqual(pads[0][1].distance(pads[1][1]), 1.2)
            self.assertLess(pads[0][1].distance(steps[0][1]), 1e-7)

    def test_existing_file_untouched(self):
        self.file.write_bytes(b"existing")
        with self.assertRaises(FileExistsError), Writer(self.root):
            self.fail("overwrote a file")
        self.assertEqual(self.file.read_bytes(), b"existing")

    def test_fail_inconsistent_run(self):
        data = sample("P0")
        data["flights"][0][-1] = 1.20
        with self.assertRaisesRegex(ValueError, "run"), Writer(self.root) as out:
            out.add(data)
        self.assertFalse(self.file.exists())

    def test_duplicate_pilot(self):
        with self.assertRaisesRegex(ValueError, "P0"), Writer(self.root) as out:
            out.add(sample("P0"))
            out.add(sample("P0"))
        self.assertFalse(self.file.exists())


if __name__ == "__main__":
    unittest.main()
