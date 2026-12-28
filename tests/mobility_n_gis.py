"""Check indexed M2 exports and the actual positions of ascending and descending steps."""

from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from address_build import geom  # noqa: E402
from mobility_n_gis import Writer  # noqa: E402


def sample(key):
    door = key + "-D"
    return dict(
        key=key,
        name="Hillside",
        nodes=[
            [380000, 8800000, 15.0],
            [380006.1, 8800000, 12.62],
            [380006.1, 8800001.2, 13.22],
            [380006.1, 8800002, None],
        ],
        edges=[
            [0, 1, "gate", door, 8.48, -39.02, 1, 14, 1, 0, 0, 0, 0],
            [2, 1, "stairs", "L-1", 1.8, -50, 1.4, 4, 1, 0, 1, 0, 0],
            [2, 3, "lane", "L-2", 0.8, None, None, -1, 0, None, -1, -1, 0],
        ],
        doors=[[0, door, "Étoile", 4, 2, key + "-B"]],
        targets=[[2, "Upper gate"], [3, "Clinic"]],
        flights=[
            [0, 1, door, 14, 1, 2.38, 0.3, 0.5, 0.9],
            [1, 2, "L-1", 4, 1.4, 0.6, 0.3, 0],
        ],
    )


class Export(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("AGENT_SCRATCH"))
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "mobility.gpkg"

    def test_roundtrip(self):
        with Writer(self.root) as out:
            for i in range(415):
                out.add(sample(f"P{i}"))
        with closing(sqlite3.connect(self.file.as_uri() + "?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("pragma integrity_check").fetchone(), ("ok",))
            for layer, n in {
                "links": 3,
                "doors": 1,
                "destinations": 2,
                "step_edges": 18,
                "landings": 3,
            }.items():
                for table in (layer, f"rtree_{layer}_geom"):
                    self.assertEqual(
                        db.execute(f"select count(*) from {table}").fetchone()[0],
                        n * 415,
                    )
            self.assertEqual(
                db.execute(
                    "select steps,grade_pct,to_m from links where place_id='P2' and edge_index=2"
                ).fetchone(),
                (-1, None, None),
            )
            self.assertEqual(
                db.execute(
                    "select label, households from doors where id='P2-D'"
                ).fetchone(),
                ("Étoile", 2),
            )
            steps = list(
                db.execute(
                    "select geom,base_m,top_m,edge_index from step_edges where place_id='P0' order by flight_index,step_no"
                )
            )
            for i, (g, z, top, edge) in enumerate(steps[:14]):
                self.assertEqual(edge, 0)
                # The first riser is 0.5 m from the *door*, not the low gate.
                self.assertAlmostEqual(
                    geom(g).centroid.x,
                    380000.5 + (13 - i) * 0.3 + (0.9 if i < 7 else 0),
                )
                self.assertAlmostEqual(z, 12.62 + i * 0.17)
                self.assertAlmostEqual(top, z + 0.17)
            for i, (g, z, top, edge) in enumerate(steps[14:]):
                self.assertEqual(edge, 1)
                self.assertAlmostEqual(geom(g).centroid.y, 8800000 + i * 0.3)
                self.assertAlmostEqual(geom(g).length, 1.4)
                self.assertAlmostEqual(z, 12.62 + i * 0.15)
                self.assertAlmostEqual(top, z + 0.15)
            pads = {
                side: (node, z, geom(blob))
                for side, node, z, blob in db.execute(
                    "select side,node,elevation_m,geom from landings where place_id='P0'"
                )
            }
            self.assertEqual(pads["lower"][:2], (1, 12.62))
            self.assertEqual(pads["upper"][:2], (0, 15))
            # A half-metre landing tapering to the gate over its last 40 cm.
            self.assertAlmostEqual(pads["lower"][2].area, 0.3)
            self.assertAlmostEqual(pads["upper"][2].area, 0.5)
            node, z, pad = pads["middle"]
            self.assertIsNone(node)
            self.assertAlmostEqual(z, 13.81)
            self.assertLess(
                pad.hausdorff_distance(
                    sh.box(380002.6, 8799999.5, 380003.5, 8800000.5)
                ),
                1e-7,
            )

    def test_bad_flights(self):
        for i, value, reason in [
            (7, -1, "dimensions"),
            (6, 0.2, "run"),
            (5, 0.2, "rise"),
            (3, 13, "matching"),
        ]:
            data = sample("P0")
            data["flights"][0][i] = value
            with (
                self.subTest(reason=reason),
                self.assertRaisesRegex(ValueError, reason),
                Writer(self.root / reason) as out,
            ):
                out.add(data)
            self.assertFalse((self.root / reason / "mobility.gpkg").exists())

    def test_existing_stage_untouched(self):
        stage = self.root / "mobility.incomplete.gpkg"
        stage.write_bytes(b"existing")
        with self.assertRaises(FileExistsError), Writer(self.root):
            self.fail("overwrote a file")
        self.assertEqual(stage.read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()
