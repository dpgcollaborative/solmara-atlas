"""Run the fixture checks and, with two paths, verify a live Marindi build."""

import argparse
from contextlib import closing
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import shapely as sh
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world"))
import bake_reference as bake  # noqa: E402


class Checks(unittest.TestCase):
    def test_retired_private_lines_are_absent_and_public_edge_ids_stay_intact(self):
        routes = {
            "approach": {"kind": "approach", "name": "HH-0000008"},
            "main": {"kind": "street", "name": "Market Street"},
            "main/part/0": {
                "kind": "street",
                "name": "Market Street",
                "parent_id": "main",
            },
            "replacement": {
                "kind": "approach",
                "name": "HH-0000008",
                "door_id": "door",
                "class": "footpath",
            },
            "hall": {"kind": "approach", "name": "MK-001"},
        }
        rendered = bake.mapped_edges(routes)
        self.assertEqual(set(rendered), {"hall", "main", "replacement"})
        self.assertEqual(rendered["replacement"]["class"], "trail")
        self.assertEqual(routes["replacement"]["class"], "footpath")

    def test_reverse_winding_keeps_the_issued_start_vertex(self):
        source = [[1, 1], [3, 1], [3, 3], [1, 3]]
        result = bake.clockwise(source)
        self.assertEqual(result, [[1, 1], [1, 3], [3, 3], [3, 1]])
        self.assertEqual(result, bake.clockwise(result))
        self.assertEqual(source, [[1, 1], [3, 1], [3, 3], [1, 3]])

    def test_field_is_not_the_reference(self):
        field = ROOT / "data/field"
        with self.assertRaisesRegex(ValueError, "2026.8-G2"):
            bake.district(field / "solmara.gpkg", field / "addresses/addresses.gpkg")

    def test_version_labels_do_not_substitute_for_parent_digests(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
            folder = Path(work)
            atlas = folder / "solmara.gpkg"
            addresses = folder / "addresses.gpkg"
            with closing(sqlite3.connect(atlas)) as db, db:
                db.execute("CREATE TABLE model_releases(fid,id,parent)")
                db.execute("INSERT INTO model_releases VALUES(1,'2026.8-G2','2026.8')")
            with closing(sqlite3.connect(addresses)) as db, db:
                db.execute("CREATE TABLE edition(version,parent,sha256)")
                db.execute("INSERT INTO edition VALUES('2026.8-A4','2026.8-G2','old')")
            with self.assertRaisesRegex(ValueError, "2026.8-A4"):
                bake.district(atlas, addresses)
            with closing(sqlite3.connect(addresses)) as db, db, atlas.open("rb") as f:
                db.execute(
                    "UPDATE edition SET sha256=?",
                    (file_digest(f, "sha256").hexdigest(),),
                )
            with closing(sqlite3.connect(folder / "housing.gpkg")) as db, db:
                db.execute("CREATE TABLE housing_edition(version,parent,sha256)")
                db.execute(
                    "INSERT INTO housing_edition VALUES('2026.8-H3','2026.8-A4','old')"
                )
            with self.assertRaisesRegex(ValueError, "2026.8-H3"):
                bake.district(atlas, addresses)


class Release(unittest.TestCase):
    national = ROOT / "data/reference/solmara.gpkg"
    addresses = ROOT / "data/reference/addresses/addresses.gpkg"

    @classmethod
    def setUpClass(cls):
        cls.data = bake.district(cls.national, cls.addresses)
        cls.blocks = cls.data["buildings"] + cls.data["additionalBuildings"]

    def test_every_roof_and_door_uses_the_projected_g2_layout(self):
        convert = Transformer.from_crs(32744, 4326, always_xy=True).transform
        x, z = self.data["center"]

        def point(p):
            lon, lat = convert(*p)
            return [round((lon - x) * 109450, 2), round((z - lat) * 110610, 2)]

        with closing(bake.field.read(ROOT / "data/growth/national/growth.gpkg")) as db:

            def geometry(table, key):
                rows = db.execute(
                    f"SELECT {key},geom FROM {table} WHERE place_id='ST-0516'"
                ).fetchall()
                return dict(
                    zip(
                        (r[0] for r in rows),
                        bake.shapes(r[1] for r in rows),
                        strict=True,
                    )
                )

            roofs = geometry("structures", "id")
            doors = geometry("doors", "id")
            gates = geometry("gates", "door_id")
            walks = geometry("walks", "door_id")
            lanes = geometry("lanes", "id")
            owners = dict(
                db.execute("SELECT id,building_id FROM doors WHERE place_id='ST-0516'")
            )
        window = sh.box(-600, -600, 600, 600)
        expected = {}
        for key, roof in roofs.items():
            polygon = sh.Polygon([point(p) for p in roof.exterior.coords])
            if window.intersects(polygon):
                expected[key] = polygon
        self.assertEqual(len(expected), 1578)
        self.assertEqual(len(expected), len(self.blocks))
        expected_doors = {d for d, owner in owners.items() if owner in expected}
        for b in self.blocks:
            key = b["structureId"]
            polygon = sh.Polygon(b["ring"])
            self.assertTrue(expected.pop(key).equals(polygon), key)
            self.assertFalse(polygon.exterior.is_ccw, key)
            for a in b["addresses"]:
                door = a["doorId"]
                self.assertEqual(owners[door], key)
                expected_doors.remove(door)
                self.assertEqual(a["entrance"], point(doors[door].coords[0]))
                self.assertEqual(a["gate"], point(gates[door].coords[0]))
                self.assertEqual(a["path"][:2], [a["entrance"], a["gate"]])
                self.assertEqual(
                    a["path"], [point(p) for p in walks[door].coords][: len(a["path"])]
                )
        self.assertFalse(expected)
        self.assertFalse(expected_doors)
        self.assertEqual(
            sum(
                max(map(abs, a["entrance"])) <= 500
                for b in self.blocks
                for a in b["addresses"]
            ),
            1050,
        )
        tree = sh.STRtree([sh.Polygon(b["ring"]).buffer(-0.02) for b in self.blocks])
        for r in self.data["roads"] + self.data["lanes"]:
            self.assertFalse(
                len(tree.query(sh.LineString(r["points"]), predicate="intersects")),
                r["id"],
            )
        actual = {r["id"].split("/")[0] for r in self.data["lanes"]}
        self.assertEqual(
            actual,
            {
                k
                for k, g in lanes.items()
                if sh.LineString([point(p) for p in g.coords])
                .intersection(window)
                .length
                > 0.01
            },
        )
        for r in self.data["lanes"]:
            original = lanes[r["id"].split("/")[0]]
            line = sh.LineString([point(p) for p in original.coords])
            self.assertTrue(
                line.buffer(0.01).covers(sh.LineString(r["points"])), r["id"]
            )

    def test_edition_journeys_and_market_access(self):
        self.assertEqual(
            [self.data[k] for k in ("version", "addressVersion", "housingVersion")],
            ["2026.8-G2", "2026.8-A4", "2026.8-H3"],
        )
        hall = next(b for b in self.blocks if b["siteId"] == "MK-001")
        self.assertEqual(len(self.data["journeys"]), 6)
        for trip in self.data["journeys"].values():
            self.assertEqual(trip["points"][-1], hall["entrance"])
        ring = [
            r
            for r in self.data["roads"]
            if r["name"] == "Market Square" and r["kind"] == "street"
        ]
        self.assertEqual(len(ring), 9)
        for a in hall["addresses"]:
            approach = next(r for r in self.data["roads"] if r["name"] == a["siteId"])
            self.assertEqual(approach["points"][0], a["entrance"])
            self.assertEqual(approach["points"][-1], a["path"][-1])
        for key in ["walk", "wetWalk"]:
            walk = self.data["journeys"][key]["points"]
            self.assertGreater(walk[-3][0], 40)
            self.assertGreater(walk[-1][1], 17)
        self.assertFalse(
            {"HH-0000004", "HH-0000008"}.intersection(
                r["name"] for r in self.data["roads"]
            )
        )

    def test_viewer_is_self_contained_and_does_not_replace_an_existing_build(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
            out = Path(work)
            page = bake.field.write(out, self.data)
            for asset in re.findall(
                r'(?:href|src)="(?!data:)([^"]+)"', page.read_text()
            ):
                self.assertTrue((page.parent / asset).is_file(), asset)
            script = (page.parent / "district.js").read_text()
            self.assertTrue(script.startswith("globalThis.marindiDistrict = "))
            self.assertEqual(
                json.loads(script.split("=", 1)[1].strip().removesuffix(";")), self.data
            )
            self.assertNotIn('"residents":', script)
            self.assertIn("const passage=", (page.parent / "navigation.js").read_text())
            # Run the delivered classic scripts and the actual playable adapter
            # together. No server, WebGL context or browser driver is needed.
            subprocess.run(
                [
                    "node",
                    "-e",
                    r"""
                  const assert=require('node:assert/strict');
                  const fs=require('node:fs'),vm=require('node:vm');
                  const viewer=process.argv[1];
                  for(const [,path] of fs.readFileSync(viewer+'/index.html','utf8').matchAll(/<script defer src="([^"]+)"><\/script>/g)){
                    if(path!=='app.js')vm.runInThisContext(fs.readFileSync(viewer+'/'+path,'utf8'),{filename:path});
                  }
                  require('./world/plan.js');
                  require('./world/architecture.js');
                  require('./orchard/route.js');
                  const plan=worldPlan(marindiDistrict);
                  assert.ok(Math.abs(orchardRoute(plan.orchard).route.length-200)<.01);
                  const terrain=explorerSurface(THREE,plan.data);
                  const w=worldArchitecture(THREE,MarindiKit(THREE),plan.data,terrain,plan.tiles);
                  assert.equal(w.stats.buildings,1574);
                  const aerial=w.stats.triangles;
                  assert.ok(aerial<240000);
                  w.update(-444,-167,1.65);
                  assert.ok(w.stats.nearBuildings>0&&w.stats.triangles>aerial);
                  w.update(0,0,320);
                  assert.equal(w.stats.triangles,aerial);
                  w.dispose();
                """,
                    str(page.parent),
                ],
                check=True,
                cwd=ROOT,
            )
            with self.assertRaises(FileExistsError):
                bake.field.write(out, self.data)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--national", type=Path)
    cli.add_argument("--addresses", type=Path)
    args = cli.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    if args.national or args.addresses:
        if not (args.national and args.addresses):
            cli.error("Supply both source paths")
        Release.national, Release.addresses = args.national, args.addresses
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Release))
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
