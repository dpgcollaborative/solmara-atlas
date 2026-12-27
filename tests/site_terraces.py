"""Independent checks for the metre-scale terrace designs."""

from collections import defaultdict
from contextlib import closing
import csv
import json
import os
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
from map_districts import register, shapes  # noqa: E402
import site_terraces as sites  # noqa: E402


class Profiles(unittest.TestCase):
    def test_tight_lot_meets_gate_and_reserves_threshold(self):
        profile = sites.profile(0.65, 92, 94)
        self.assertEqual(profile, [(0, 94), (0.65, 94)])

    def test_long_approach_has_landing_and_real_vertical_risers(self):
        p = sites.profile(11.75, 120, 125)
        self.assertEqual(p[-1], (11.75, 125))
        delta = np.diff(p, axis=0)
        self.assertTrue(np.all(delta[:, 0] >= 0))
        self.assertTrue(np.all(delta[:, 1] >= 0))
        self.assertTrue(np.all(delta[:, 1] <= 0.17001))
        self.assertGreaterEqual(sum(delta[:, 0] == 0), 12)
        self.assertGreaterEqual(max(delta[1:-1, 0]), 0.9)

    def test_short_ramp_does_not_need_steps(self):
        p = sites.profile(3, 5.1, 5)
        self.assertEqual(p[0], (0, 5.1))
        self.assertEqual(p[-1], (3, 5))
        delta = np.diff(p, axis=0)
        self.assertTrue(np.all(np.abs(delta[:, 1] / delta[:, 0]) <= 0.08))


class Terraces(unittest.TestCase):
    def test_sites_and_surface(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
            folder = Path(directory) / "sites"
            report = sites.build(folder)
            self.assertEqual(report, json.loads((folder / "terraces.json").read_text()))
            with (folder / "terraces.csv").open(newline="", encoding="utf-8") as file:
                rows = {r["building_id"]: r for r in csv.DictReader(file)}
            self.assertEqual(rows.keys(), report["sites"].keys())
            self.assertEqual(len(rows), 26)
            self.assertEqual(sum(int(row["residents"]) for row in rows.values()), 129)
            self.assertEqual(sum(int(row["stores"]) for row in rows.values()), 4)
            self.assertEqual(report["steps_sites"], 12)
            self.assertEqual(
                sum(float(row["max_wall_m"]) > 4 for row in rows.values()), 6
            )
            with self.assertRaises(FileExistsError):
                sites.build(folder)
            with (
                register() as db,
                closing(sqlite3.connect(folder / "terraces.gpkg")) as geo,
            ):
                layers = dict(
                    geo.execute("SELECT table_name,srs_id FROM gpkg_geometry_columns")
                )
                self.assertEqual(
                    layers,
                    dict.fromkeys(
                        ("terraces", "retaining", "surface", "approaches"), 32744
                    ),
                )
                self.assertEqual(
                    geo.execute("PRAGMA integrity_check").fetchone()[0], "ok"
                )
                self.check_sites(db, geo, report["sites"])

    def check_sites(self, db, geo, records):
        with (
            gdal.ExceptionMgr(),
            gdal.Open(str(ROOT / "data/national/elevation_100m.tif")) as src,
        ):
            gt, grid = src.GetGeoTransform(), src.ReadAsArray()
        occupied = []
        surfaces = defaultdict(list)
        for key, blob in geo.execute("SELECT building_id, geom FROM surface"):
            surfaces[key].append(blob)
        for key, record in records.items():
            raw = db.execute(
                """
                SELECT d.id,d.residents,s.geom,l.geom,d.geom,g.geom,w.geom,w.id
                FROM structures s JOIN lots l ON l.id=s.parcel_id
                JOIN doors d ON d.building_id=s.id JOIN gates g ON g.door_id=d.id
                JOIN walks w ON w.door_id=d.id WHERE s.id=?
            """,
                (key,),
            ).fetchone()
            self.assertEqual(
                (raw[0], raw[1], raw[7]),
                (record["door_id"], record["residents"], record["walk_id"]),
            )
            roof, lot, door, gate, walk = shapes(raw[2:7])
            self.assertEqual(tuple(walk.coords[1]), tuple(gate.coords[0]))
            pad = shapes(
                [
                    geo.execute(
                        "SELECT geom FROM terraces WHERE building_id=?", (key,)
                    ).fetchone()[0]
                ]
            )[0]
            self.assertTrue(pad.covers(roof))
            self.assertTrue(lot.buffer(1e-6).covers(pad))
            self.assertGreater(record["clearance_m"], 0)
            self.assertGreater(record["before_pct"], 25)
            self.assertGreater(record["footprint_pct"], 20)
            self.assertGreater(record["footprint_relief_m"], 1)
            self.assertLessEqual(record["max_incline_pct"], 8)
            neighbours = shapes(
                r[0]
                for r in db.execute(
                    "SELECT geom FROM structures WHERE place_id=? AND id<>?",
                    (record["place_id"], key),
                )
            )
            self.assertTrue(sh.disjoint(pad, neighbours).all())
            self.assertAlmostEqual(
                min(sh.distance(pad, neighbours)), record["clearance_m"], places=3
            )
            self.assertEqual(record["after_pct"], 0)
            self.assertGreater(record["cut_m3"] + record["fill_m3"], 0)
            self.assertGreater(record["max_wall_m"], 0)
            self.assertGreater(
                geo.execute(
                    "SELECT count(*) FROM retaining WHERE building_id=?", (key,)
                ).fetchone()[0],
                0,
            )
            patch = shapes(surfaces[key])
            self.assertTrue(sh.is_valid(patch).all())
            self.assertTrue(sh.has_z(patch).all())
            volumes = np.array(
                [
                    v[0]
                    for v in geo.execute(
                        "SELECT net_m3 FROM surface WHERE building_id=?", (key,)
                    )
                ]
            )
            self.assertAlmostEqual(volumes.clip(0).sum(), record["fill_m3"], places=3)
            self.assertAlmostEqual(
                -volumes.clip(max=0).sum(), record["cut_m3"], places=3
            )
            self.assertLessEqual(max(sh.area(patch)), 1.00001)
            self.assertLess(abs(sh.area(patch).sum() - pad.area), 1e-5)
            self.assertLess(
                sh.union_all(sh.force_2d(patch)).symmetric_difference(pad).area, 1e-5
            )
            under = patch[sh.area(sh.intersection(sh.force_2d(patch), roof)) > 1e-6]
            self.assertTrue(
                np.allclose(
                    sh.get_coordinates(under, include_z=True)[:, 2],
                    record["pad_m"],
                    rtol=0,
                    atol=0.0001,
                )
            )
            path = shapes(
                [
                    geo.execute(
                        "SELECT geom FROM approaches WHERE building_id=?", (key,)
                    ).fetchone()[0]
                ]
            )[0]
            xyz = sh.get_coordinates(path, include_z=True)
            np.testing.assert_allclose(
                xyz[[0, -1], :2], sh.get_coordinates([door, gate]), rtol=0, atol=1e-6
            )
            self.assertAlmostEqual(xyz[0, 2], record["pad_m"], places=3)
            self.assertLessEqual(record["riser_m"], 0.17)
            planar = np.linalg.norm(np.diff(xyz[:, :2], axis=0), axis=1)
            rise = np.abs(np.diff(xyz[:, 2]))
            self.assertTrue(
                np.all(rise[planar > 0] <= 0.08 * planar[planar > 0] + 1e-8)
            )
            lon, lat = sites.WGS(gate.x, gate.y)
            x, y = (lon - gt[0]) / gt[1] - 0.5, (lat - gt[3]) / gt[5] - 0.5
            i, j = int(x), int(y)
            z = (
                np.array([j + 1 - y, y - j])
                @ grid[j : j + 2, i : i + 2]
                @ np.array([i + 1 - x, x - i])
            )
            self.assertAlmostEqual(xyz[-1, 2], z, places=4)
            self.assertAlmostEqual(path.length, record["run_m"], places=3)
            self.assertAlmostEqual(
                np.linalg.norm(np.diff(xyz, axis=0), axis=1).sum(),
                record["length_m"],
                places=3,
            )
            self.assertEqual(
                np.count_nonzero(
                    np.linalg.norm(np.diff(xyz[:, :2], axis=0), axis=1) < 1e-6
                ),
                record["steps"],
            )
            occupied.append(pad)
        self.assertAlmostEqual(
            sh.union_all(occupied).area, sum(sh.area(occupied)), places=5
        )


if __name__ == "__main__":
    unittest.main()
