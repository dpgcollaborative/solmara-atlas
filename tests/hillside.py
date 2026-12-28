"""Check the S1 ground model against the sealed field atlas, before any packaging."""

import argparse
import csv
from contextlib import closing
import json
from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import national_catalog as nc  # noqa: E402
from map_districts import shapes  # noqa: E402

FIELD = ROOT / "data/field"


def records(folder):
    with (folder / "terraces/terraces.csv").open() as fp:
        return {r["building_id"]: r for r in csv.DictReader(fp)}


class Sites(unittest.TestCase):
    def test_population_and_route_contract(self):
        before, after = records(FIELD), records(folder)
        self.assertEqual(before.keys(), after.keys())
        doc = json.loads((folder / "terraces/terraces.json").read_text())
        self.assertEqual(len(before), 26)
        changed = {k for k in before if before[k] != after[k]}
        revised = {k for k in before if float(before[k]["max_wall_m"]) > 3}
        self.assertEqual(revised, changed)
        self.assertEqual(sum(int(after[k]["residents"]) for k in revised), 64)
        self.assertEqual(doc["residents"], 129)
        for key in after:
            row = after[key]
            self.assertEqual(row, {k: str(v) for k, v in doc["sites"][key].items()})
            self.assertLess(float(row["max_wall_m"]), 3)
            for k, v in before[key].items():
                if k not in ("cut_m3", "fill_m3", "max_wall_m"):
                    self.assertEqual(v, row[k], (key, k))
            if key in revised:
                for r in ["cut_m3", "fill_m3"]:
                    self.assertGreaterEqual(float(row[r]), 0)
                self.assertLess(
                    sum(float(row[k]) for k in ["cut_m3", "fill_m3"]),
                    sum(float(before[key][k]) for k in ["cut_m3", "fill_m3"]),
                )
        self.assertLessEqual(doc["max_wall_m"], 3)
        self.assertEqual(
            doc["max_wall_m"], max(float(r["max_wall_m"]) for r in after.values())
        )

    def test_geometry_and_connections(self):
        with (
            closing(nc.read(folder / "terraces/terraces.gpkg")) as geo,
            closing(nc.read(FIELD / "terraces/terraces.gpkg")) as base,
        ):
            tables = {r[0] for r in geo.execute("SELECT table_name FROM gpkg_contents")}
            self.assertTrue({"platforms", "breaks", "connections"} <= tables, tables)
            for name in ("terraces", "approaches"):
                qry = f"SELECT building_id,geom FROM {name} ORDER BY building_id"
                self.assertEqual(list(geo.execute(qry)), list(base.execute(qry)))
            self.assertEqual(
                geo.execute("SELECT count(*) FROM platforms").fetchone()[0], 39
            )
            rows = geo.execute("""SELECT b.building_id,b.geom,b.wall_m,c.geom,c.risers,
                          e.geom, r.geom, e.level_m, r.level_m FROM breaks b
                          JOIN connections c USING(building_id)
                          JOIN platforms e ON e.building_id=b.building_id AND e.role='entry'
                          JOIN platforms r ON r.building_id=b.building_id AND r.role='rear'""").fetchall()
            self.assertEqual(len({r[0] for r in rows}), 13)
            for key, edge, h, link, n, entry, rear, z0, z1 in rows:
                edge, link, entry, rear = shapes([edge, link, entry, rear])
                self.assertAlmostEqual(abs(z1 - z0), h)
                self.assertLessEqual(h, 2.4 + 1e-8)
                self.assertGreater(min(entry.area, rear.area), 15)
                self.assertGreater(edge.length, 2)
                self.assertLessEqual(n, 15)
                xyz = np.array(link.coords)
                np.testing.assert_allclose(xyz[[0, -1], 2], [z0, z1], rtol=0, atol=1e-6)
                self.assertTrue(
                    entry.covers(sh.Point(xyz[0, :2]))
                    and rear.covers(sh.Point(xyz[-1, :2]))
                )
                delta = np.diff(xyz, axis=0)
                run = np.linalg.norm(delta[:, :2], axis=1)
                self.assertEqual((run < 1e-6).sum(), n)
                self.assertLessEqual(abs(delta[:, 2]).max(), 0.17 + 1e-6)
                self.assertGreaterEqual(run[run > 1e-6].min(), 0.28 - 1e-6)
                self.assertLess(abs(delta[run > 1e-6, 2]).max(), 1e-6)
                self.assertTrue(edge.intersects(link))
                box = sh.force_2d(link).buffer(0.5, cap_style="flat")
                self.assertTrue(
                    entry.union(rear).buffer(-0.599, join_style="mitre").covers(box),
                    key,
                )
                door = shapes(
                    geo.execute(
                        "SELECT geom FROM approaches WHERE building_id=?", (key,)
                    ).fetchone()
                )[0].coords[0]
                self.assertGreaterEqual(
                    box.distance(sh.Point(door[:2])), 0.9 - 1e-6, key
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder.resolve()
    unittest.main(argv=[sys.argv[0]])
