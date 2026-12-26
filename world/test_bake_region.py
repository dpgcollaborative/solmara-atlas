"""Check the larger crop against the active release and the original district."""

from contextlib import closing
from collections import Counter
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import unittest

import shapely as sh
from pyproj import Transformer

if __package__:
    from . import bake_region as region
else:
    import bake_region as region


class Checks(unittest.TestCase):
    def test_reject_stale_active_manifest(self):
        with self.assertRaisesRegex(ValueError, "manifest"):
            region.provenance(
                {
                    "current": "2026.8-G2",
                    "root": "reference",
                    "manifest_sha256": "different",
                }
            )

    def test_refuse_overwrite(self):
        with self.assertRaises(FileExistsError):
            region.write(Path(__file__), {})


class Region(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = region.district()
        cls.buildings = cls.data["buildings"] + cls.data["additionalBuildings"]
        script = (region.REFERENCE / "explorer/district.js").read_text()
        cls.core = json.loads(script.split("=", 1)[1].strip().removesuffix(";"))

    def test_provenance(self):
        marker = self.data["region"]
        self.assertEqual((marker["half"], marker["halo"]), (1500, 125))
        self.assertEqual(
            marker["manifest_sha256"],
            sha256((region.REFERENCE / "SHA256SUMS").read_bytes()).hexdigest(),
        )
        self.assertEqual(
            [self.data[k] for k in ("version", "addressVersion", "housingVersion")],
            ["2026.8-G2", "2026.8-A4", "2026.8-H3"],
        )

    def test_old_core_and_projection_are_unchanged(self):
        for name in ("center", "home", "bridges", "journeys", "riverName"):
            self.assertEqual(self.data[name], self.core[name])
        for name in ("buildings", "additionalBuildings", "roads", "lanes"):
            by_id = {r["id"]: r for r in self.data[name]}
            self.assertEqual(len(by_id), len(self.data[name]))
            for old in self.core[name]:
                self.assertEqual(by_id[old["id"]], old, old["id"])
        for layer, key in [
            ("terrain", "heights"),
            ("mobile", "levels"),
            ("horizon", "heights"),
        ]:
            old, new = self.core[layer], self.data[layer]
            self.assertGreater(new["cols"], old["cols"])
            self.assertGreater(new["rows"], old["rows"])
            self.assertEqual(new["step"], old["step"])
            for axis, dim in [("x", "cols"), ("z", "rows")]:
                self.assertLessEqual(new[axis], -1625)
                self.assertGreaterEqual(new[axis] + (new[dim] - 1) * new["step"], 1625)
            i, j = [round((old[k] - new[k]) / old["step"]) for k in ("x", "z")]
            for row in range(old["rows"]):
                off = (j + row) * new["cols"] + i
                self.assertEqual(
                    new[key][off : off + old["cols"]],
                    old[key][row * old["cols"] : (row + 1) * old["cols"]],
                )

    def test_all_intersecting_roofs_and_anchors(self):
        x, z = self.data["center"]
        project = Transformer.from_crs(32744, 4326, always_xy=True).transform

        def local(p):
            u, v = project(*p)
            return [round((u - x) * 109450, 2), round((z - v) * 110610, 2)]

        window = sh.box(-1625, -1625, 1625, 1625)
        with closing(
            region.ref.field.read(region.REFERENCE / "addresses/addresses.gpkg")
        ) as db:
            buildings = {b["structureId"]: b for b in self.buildings}
            self.assertEqual(len(buildings), 9487)
            rows = db.execute("SELECT id,place_id,geom FROM structures").fetchall()
            rings = region.ref.shapes(r[2] for r in rows)
            # Independent broad phase across all places, no locality or R-tree filter.
            east, north = Transformer.from_crs(4326, 32744, always_xy=True).transform(
                x, z
            )
            hits = sh.intersects(
                rings, sh.box(east - 2000, north - 2000, east + 2000, north + 2000)
            ).nonzero()[0]
            places = set()
            for i in hits:
                key, place, _ = rows[i]
                polygon = sh.Polygon([local(p) for p in rings[i].exterior.coords])
                if not polygon.intersects(window):
                    continue
                places.add(place)
                b = buildings.pop(key)
                roof = sh.Polygon(b["ring"])
                self.assertTrue(roof.equals(polygon), key)
                self.assertFalse(roof.exterior.is_ccw, key)
            self.assertEqual(len(places), 4)
            self.assertEqual(len(buildings), 0)
            doors = {
                a["doorId"]: (b["structureId"], a)
                for b in self.buildings
                for a in b["addresses"]
            }
            self.assertEqual(len(doors), 9344)
            self.assertEqual(
                sum(max(map(abs, a["entrance"])) <= 1500 for _, a in doors.values()),
                8449,
            )
            for place in places:
                for key, owner, p, g, w in db.execute(
                    """SELECT d.id,d.building_id,d.geom,g.geom,w.geom FROM doors d
                    JOIN gates g ON g.door_id=d.id JOIN walks w ON w.door_id=d.id WHERE d.place_id=?""",
                    (place,),
                ):
                    if key not in doors:
                        continue
                    structure, a = doors.pop(key)
                    self.assertEqual(owner, structure)
                    door, gate, walk = region.ref.shapes([p, g, w])
                    self.assertEqual(a["entrance"], local(door.coords[0]))
                    self.assertEqual(a["gate"], local(gate.coords[0]))
                    self.assertEqual(
                        a["path"], [local(p) for p in walk.coords][: len(a["path"])]
                    )
            self.assertEqual(len(doors), 0)

    def test_bridges_and_routes(self):
        river = self.data["river"]
        self.assertEqual((river[0][0], river[-1][0]), (1625, -1625))
        self.assertTrue(all(b[0] < a[0] for a, b in zip(river, river[1:])))
        for b in self.data["bridges"]:
            self.assertTrue(sh.LineString(river).covers(sh.Point(b["x"], b["z"])))
        stream = io.StringIO()
        region.emit(stream, self.data)
        subprocess.run(
            [
                "node",
                "-e",
                """
          require('./explorer/navigation.js');
          require('./orchard/route.js');
          const assert=require('node:assert/strict');
          require('node:vm').runInThisContext(require('node:fs').readFileSync(0,'utf8'));
          const d=explorerDistrict(marindiDistrict);
          assert.equal(new Set(d.roads.map(r=>r.id)).size,d.roads.length);
          assert.ok(d.roads.every(r=>explorerPath(r.points).length>0));
          const close=([x,z])=>Math.abs(x+447)<155&&Math.abs(z+154)<152;
          const local={...d,roads:d.roads.filter(r=>r.points.some(close)),
            buildings:d.buildings.filter(b=>b.ring.some(close)).map(b=>({...b,housing:{...b,id:b.structureId}}))};
          assert.ok(Math.abs(orchardRoute(local).route.length-200)<.01);
        """,
            ],
            input=stream.getvalue(),
            text=True,
            cwd=region.ROOT,
            check=True,
        )

    def test_extensions_meet_the_original_clipped_endpoints(self):
        for layer in ("roads", "lanes"):

            def joins(records):
                return Counter(
                    tuple(p)
                    for row in records
                    for p in (row["points"][0], row["points"][-1])
                    if max(map(abs, p)) == 600
                )

            extra = [r for r in self.data[layer] if "sourceId" in r]
            self.assertEqual(joins(extra), joins(self.core[layer]))

    def test_projected_paths_avoid_roofs_and_preserve_close_vertices(self):
        paths = [a["path"] for b in self.buildings for a in b["addresses"]]
        self.assertEqual(sum(map(len, paths)), 484901)
        # A few millimetre-scale segments collapse at centimetre precision.
        # Keep the issued walks intact, with distinct door and gate points.
        self.assertEqual(
            sum(a == b for path in paths for a, b in zip(path, path[1:])), 125
        )
        self.assertTrue(all(path[0] != path[1] for path in paths))
        lines = [sh.LineString(path) for path in paths]
        self.assertTrue(sh.is_valid(lines).all() and sh.is_simple(lines).all())
        roofs = sh.STRtree(
            [sh.Polygon(b["ring"]).buffer(-0.02) for b in self.buildings]
        )
        lines.extend(
            sh.LineString(r["points"]) for r in self.data["roads"] + self.data["lanes"]
        )
        self.assertEqual(roofs.query(lines, predicate="intersects").size, 0)


if __name__ == "__main__":
    unittest.main()
