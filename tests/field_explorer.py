"""Verify the Marindi district. Supply a field directory for live release checks."""

from contextlib import closing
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_explorer as field  # noqa: E402
from national_transport import Router  # noqa: E402


class Checks(unittest.TestCase):
    def test_existing_atlas_is_not_the_field_edition(self):
        with self.assertRaisesRegex(ValueError, "2026.8"):
            field.district(
                ROOT / "data/current/solmara.gpkg",
                ROOT / "data/addresses/addresses.gpkg",
            )

    def test_companion_pin(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
            folder = Path(work)
            addresses = folder / "addresses.gpkg"
            addresses.write_bytes(b"not the linked address register")
            with closing(sqlite3.connect(folder / "housing.gpkg")) as db, db:
                db.execute("create table housing_edition(version,parent,sha256)")
                db.execute(
                    "insert into housing_edition values('2026.8-H2','2026.8-A3','old')"
                )
            with self.assertRaisesRegex(ValueError, "housing"):
                field.housing({}, addresses)

    def test_static_files_are_offline(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
            target = Path(work)
            page = field.write(target, dict(version="test"))
            self.assertEqual(page, target / "explorer/index.html")
            assets = re.findall(r'(?:href|src)="(?!data:)([^"]+)"', page.read_text())
            self.assertEqual(len(assets), len(set(assets)))
            self.assertIn("district.js", assets)
            self.assertIn("vendor/three/three.min.js", assets)
            for name in assets:
                asset = (page.parent / name).resolve()
                self.assertTrue(
                    asset.is_relative_to(page.parent.resolve()) and asset.is_file(),
                    name,
                )
            self.assertIn(
                "globalThis.marindiDistrict = ",
                (page.parent / "district.js").read_text(),
            )
            app = (page.parent / "app.js").read_text()
            self.assertNotIn("../data/", app)
            self.assertNotIn("Market Street and Market Walk", app)
            self.assertNotIn("Rain can also change the walk", app)
            self.assertNotIn('$("register").hidden=false;', app)
            with self.assertRaises(FileExistsError):
                field.write(target, {})


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.national = FOLDER / "solmara.gpkg"
        cls.addresses = FOLDER / "addresses/addresses.gpkg"
        cls.data = field.district(cls.national, cls.addresses)
        cls.blocks = cls.data["buildings"] + cls.data["additionalBuildings"]
        cls.hall = next(b for b in cls.blocks if b["siteId"] == "MK-001")

    def test_register_and_housing(self):
        data = self.data
        self.assertEqual(
            (data["version"], data["addressVersion"], data["housingVersion"]),
            ("2026.8", "2026.8-A3", "2026.8-H2"),
        )
        self.assertEqual(len(self.blocks), len({b["structureId"] for b in self.blocks}))
        with closing(
            sqlite3.connect(
                self.addresses.with_name("housing.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            profiles = {
                r[0]: r[1:]
                for r in db.execute(
                    "SELECT id,roof,form,height_m,floors FROM homes WHERE place_id='ST-0516'"
                )
            }
        for b in self.blocks:
            self.assertEqual(
                (b["roof"], b["form"], b["height_m"], b["floors"]),
                profiles[b["structureId"]],
            )
        self.assertEqual(
            [a["doorId"] for a in self.hall["addresses"]],
            ["D-0516-10948", "D-0516-10948X"],
        )
        for b in self.blocks:
            for a in b["addresses"]:
                self.assertEqual(a["path"][:2], [a["entrance"], a["gate"]])

    def test_kerb_is_the_end_of_the_local_walk(self):
        entrances = {a["siteId"]: a for a in self.hall["addresses"]}
        for key in ("AT-002", "MK-001"):
            spur = next(r for r in self.data["roads"] if r["name"] == key)
            self.assertEqual(entrances[key]["path"][-1], spur["points"][-1])

    def test_roads_reach_market_doors_and_avoid_buildings(self):
        roofs = sh.STRtree([sh.Polygon(b["ring"]).buffer(-0.02) for b in self.blocks])
        approaches = {}
        for road in self.data["roads"]:
            line = sh.LineString(road["points"])
            self.assertEqual(
                len(roofs.query(line, predicate="intersects")), 0, road["id"]
            )
            if road["kind"] == "approach":
                approaches[road["name"]] = road
        for door in self.hall["addresses"]:
            road = approaches[door["siteId"]]
            self.assertEqual(road["class"], "trail")
            self.assertEqual(road["points"][0], door["entrance"])
        self.assertTrue(any(r["name"] == "Market Square" for r in self.data["roads"]))

    def test_two_bridges_and_six_recomputed_routes(self):
        data = self.data
        self.assertEqual(
            {b["name"] for b in data["bridges"]}, {"Island Road", "Salvet coast road"}
        )
        for b in data["bridges"]:
            self.assertTrue(
                sh.LineString(data["river"]).covers(sh.Point(b["x"], b["z"]))
            )
        router = Router(self.national)
        self.assertEqual(len(data["journeys"]), 6)
        for trip in data["journeys"].values():
            expected = router.route(
                trip["origin"], "MK-001", trip["mode"], trip["season"], trip["closed"]
            )
            self.assertEqual(trip["minutes"], expected["minutes"])
            self.assertEqual(trip["metres"], expected["metres"])
            self.assertEqual(trip["points"][-1], self.hall["entrance"])

    def test_scene_meshes_and_local_journey_playback(self):
        # Exercise the actual shipped assets in HTML order without a browser.
        code = r"""
        const fs = require("node:fs"), vm = require("node:vm");
        const assert = require("node:assert/strict"), c = vm.createContext({});
        const html = fs.readFileSync("index.html","utf8");
        for (const [,file] of html.matchAll(/<script defer src="([^"]+)"><\/script>/g)) {
            const script = new vm.Script(fs.readFileSync(file,"utf8"), {filename:file});
            if (file!=="app.js") script.runInContext(c);
        }
        const d = c.explorerDistrict(c.marindiDistrict), T = c.THREE;
        const ground = c.explorerSurface(T,d);
        const nav = c.explorerNavigation(d,ground,c.explorerFootprintVisible);
        const houses = c.explorerFrontages(T,d,ground.ground);
        const trees = c.explorerGroves(T,c.MarindiKit(T),d,ground,nav);
        nav.obstacles.push(...trees.userData.trunks,...houses.userData.poles);
        const scene = c.explorerLife(T,c.MarindiKit(T),d,ground,nav).group;
        scene.updateMatrixWorld(true);
        const approaches = d.roads.filter(r=>["MK-001","AT-002"].includes(r.name));
        assert.deepEqual(Array.from(approaches,r=>r.name).sort(),["AT-002","MK-001"]);
        for(const z of [6.6,27,37.2]) {
            assert.ok(!nav.can(-30.4,z,"walk"),"Western shops retained");
            assert.ok(nav.can(30.4,z,"walk"),"Eastern passage open");
        }
        assert.ok(!nav.can(30.4,16.8,"walk"),"Shop between passages retained");
        for(const road of approaches) {
            const path = c.explorerPath(road.points);
            const door = nav.doors.find(d=>d.siteId===road.name);
            assert.deepEqual(Array.from(path.points[0]),[door.x,door.z]);
            for(let i=0;i<=Math.ceil(path.length*10);i++){
                const p=path.at(i/10);
                assert.ok(nav.can(p.x,p.z,"walk"),road.name+" blocked at "+i/10+" m");
            }
            // Probe the actual rendered geometry above the kerb, including
            // the cash machine, kiosks, shop fronts and stationary customers.
            for(let i=1;i<path.points.length;i++){
                const [x,z]=path.points[i-1],[a,b]=path.points[i];
                const delta = new T.Vector3(a-x,0,b-z), length=delta.length();
                delta.normalize();
                for(const y of [.25,.85,1.05,1.4,1.7]) for(const side of [-.25,0,.25]) {
                    const start=new T.Vector3(x-side*delta.z,y,z+side*delta.x);
                    const ray=new T.Raycaster(start,delta,0,length);
                    const hit=ray.intersectObject(scene,true)[0];
                    assert.ok(!hit,road.name+" intersects a mesh at "+hit?.point.toArray());
                }
            }
        }
        assert.equal(nav.pick(0,0).siteId,"MK-001");
        assert.equal(nav.doors.length,895);
        for (const door of nav.doors) {
            const p = nav.arrival(door,houses.userData.entrances.get(door.building.id));
            assert.ok(nav.can(p.x,p.z,"walk"),door.doorId);
        }
        for (const [name,path] of Object.entries(c.explorerJourneys(d,nav))) {
            const trip = d.journeys[name];
            assert.ok(path.length>300,name);
            if(trip.mode==="walk") assert.deepEqual(path.points,trip.points,name);
            for(let i=0;i<path.length;i+=0.5) {
                const p = path.at(i);
                assert.ok(nav.can(p.x,p.z,trip.mode,trip.closed.length>0),name+" at "+i);
            }
        }
        """
        subprocess.run(["node", "-e", code], cwd=FOLDER / "explorer", check=True)

    def test_compiled_files(self):
        path = FOLDER / "explorer/district.js"
        data = json.loads(
            path.read_text()
            .removeprefix("globalThis.marindiDistrict = ")
            .strip()
            .removesuffix(";")
        )
        self.assertEqual(data, self.data)
        self.assertFalse(
            any(
                k in path.read_text()
                for k in ('"households":', '"occupancy":', '"residents":')
            )
        )
        if (FOLDER / "addresses/Addresses.html").is_file():
            self.assertIn(
                "../addresses/Addresses.html#ST-0516/",
                (path.parent / "app.js").read_text(),
            )


if __name__ == "__main__":
    FOLDER = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else None
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    if FOLDER:
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Release))
    sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
