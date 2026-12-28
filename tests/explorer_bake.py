"""Check the offline district against the installed Atlas and 25 m terrain."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

from osgeo import gdal, ogr
import shapely as geo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "data/current/solmara.gpkg"
ADDRESSES = None
SNAPSHOT = ROOT / "explorer/district.js"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "explorer"))
from national_transport import Router  # noqa: E402

gdal.UseExceptions()


class Projection(unittest.TestCase):
    def test_east_and_south_are_positive_metres(self):
        from bake import local

        self.assertEqual(local((79, -10), 79.001, -10.001), [109.45, 110.61])

    def test_address_edition_must_match_parent_version_and_bytes(self):
        from bake import check_edition

        for parent in ("2026.6", "2026.7"):
            edition = dict(version="2026.7-A1", parent=parent, sha256="stale")
            with self.assertRaisesRegex(ValueError, "parent"):
                check_edition(edition, "2026.7")

    def test_moved_door_and_walk_start_are_rejected(self):
        from bake import check_access

        for source, path in (
            ([3, 4], []),
            ([1, 2], [[2, 3], [2, 5]]),
            ([1, 2], [[1, 2], [9, 9]]),
        ):
            with self.assertRaisesRegex(ValueError, "D-1"):
                check_access("D-1", [1, 2], source, [2, 5], path)
        check_access("D-1", [1, 2], [1, 2], [2, 5], [])


class District(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = SNAPSHOT.read_text()
        cls.data = json.loads(
            cls.script.removeprefix("globalThis.marindiDistrict = ")[:-2]
        )
        cls.db = ogr.Open(str(PACKAGE), 0)
        cls.router = Router(PACKAGE)

    def rebuild(self, *args):
        result = subprocess.run(
            [sys.executable, "-B", ROOT / "explorer/bake.py", *args],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_rebuild_stays_current(self):
        self.assertTrue(self.script.endswith(";\n"))
        base = self.rebuild()
        if "addressVersion" in self.data:
            self.check_enrichment(base, self.script)
        else:
            self.assertTrue(base == self.script, "Rebuild explorer/district.js")
        if ADDRESSES:
            enriched = self.rebuild("--addresses", ADDRESSES)
            if "addressVersion" in self.data:
                self.assertTrue(
                    self.script == enriched,
                    "Rebuild the address snapshot with the matching inputs",
                )
            else:
                self.check_enrichment(base, enriched)
        catalog = json.loads((ROOT / "data/current/catalog.json").read_text())
        self.assertEqual(self.data["version"], catalog["release"])
        self.assertEqual(self.data["center"], [79.191008, -10.332713])

    def check_enrichment(self, base, enriched):
        def parse(script):
            return json.loads(script.removeprefix("globalThis.marindiDistrict = ")[:-2])

        data = parse(enriched)
        self.assertEqual(data.pop("addressVersion"), data["version"] + "-A1")
        additional = data.pop("additionalBuildings")
        self.assertEqual(len(additional), 806)
        square = geo.box(-500, -500, 500, 500)
        self.assertEqual(
            sum(square.intersects(geo.Polygon(b["ring"])) for b in additional), 554
        )
        self.assertEqual(sum(not b["addresses"] for b in additional), 8)
        extra = []
        for b in additional:
            self.assertTrue(b["generated"])
            self.assertEqual(bool(b.get("entranceGenerated")), not b["addresses"])
            if not b["addresses"]:
                self.assertIn(b["entrance"], b["ring"])
            for a in b["addresses"]:
                self.assertEqual(a["doorId"], a["addressId"])
                self.assertEqual(a["path"][:2], [a["entrance"], a["gate"]])
                self.assertEqual(b["address"], a["label"])
                extra.append(a)
        self.assertEqual(len(extra), 798)
        self.assertEqual(
            sum(square.covers(geo.Point(a["entrance"])) for a in extra), 532
        )
        lanes = data.pop("lanes")
        self.assertEqual(len({r["id"] for r in lanes}), len(lanes))
        self.assertIn("Orchard Lane", {r["name"] for r in lanes})
        for lane in lanes:
            self.assertEqual(lane["class"], "trail")
            self.assertGreater(lane["width"], 0)
            self.assertTrue(
                geo.box(-600, -600, 600, 600).covers(geo.LineString(lane["points"]))
            )
        self.assertFalse(
            any(
                key in enriched
                for key in ('"households":', '"occupancy":', '"residents":')
            )
        )
        doors = {}
        for b in data["buildings"]:
            self.assertGreater(b.pop("floors"), 0)
            self.assertTrue(b.pop("roof"))
            self.assertGreater(b.pop("year"), 0)
            for key in ("doorId", "label", "gate", "path"):
                self.assertEqual(b.pop(key), b["addresses"][0][key])
            for a in b["addresses"]:
                door = a.pop("doorId")
                label, gate, line = a.pop("label"), a.pop("gate"), a.pop("path")
                self.assertNotIn(door, doors)
                doors[door] = (label, gate, line)
                if line:
                    self.assertEqual(line[:2], [a["entrance"], gate])
        self.assertEqual(len(doors), 518)
        # Door keys are edition-specific. Resolve the example from the
        # household's Atlas address, just as the viewer does.
        home = next(
            a
            for b in parse(enriched)["buildings"]
            for a in b["addresses"]
            if a["addressId"] == data["home"]["addressId"]
        )
        self.assertEqual(
            doors[home["doorId"]],
            (
                "4 Orchard Lane",
                [-438.36, -168.74],
                [
                    [-441.32, -169.78],
                    [-438.36, -168.74],
                    [-434.02, -167.7],
                    [-423.5, -167],
                ],
            ),
        )
        self.assertTrue(all(line for _, _, line in doors.values()))
        # No changes to the original fields and no additional resident data.
        self.assertTrue(data == parse(base))

    def test_buildings_and_all_address_points(self):
        buildings = {b["id"]: b for b in self.data["buildings"]}
        self.assertEqual(len(buildings), len(self.data["buildings"]))
        self.assertEqual(len(buildings), 517)
        square = geo.box(-500, -500, 500, 500)
        self.assertEqual(
            sum(square.intersects(geo.Polygon(b["ring"])) for b in buildings.values()),
            367,
        )
        addresses = {}
        for b in buildings.values():
            self.assertNotEqual(b["ring"][0], b["ring"][-1])
            self.assertTrue(geo.Polygon(b["ring"]).is_valid)
            for key, value in b["addresses"][0].items():
                self.assertEqual(b[key], value)
            for addr in b["addresses"]:
                addresses[addr["addressId"]] = b["id"], addr
        market = next(b for b in buildings.values() if b["siteId"] == "MK-001")
        self.assertEqual(
            [a["siteId"] for a in market["addresses"]], ["MK-001", "AT-002"]
        )
        wgs = self.db.GetLayerByName("services").GetSpatialRef()
        for row in self.db.GetLayerByName("addresses"):
            if row["building_id"] not in buildings:
                continue
            building_id, addr = addresses.pop(row["id"])
            self.assertEqual(building_id, row["building_id"])
            self.assertEqual(addr["address"], row["address"])
            self.assertEqual(addr["siteId"], row["site_id"])
            p = row.geometry().Clone()
            p.TransformTo(wgs)
            self.assertAlmostEqual(
                addr["entrance"][0], (p.GetX() - 79.191008) * 109450, places=2
            )
            self.assertAlmostEqual(
                addr["entrance"][1], (-10.332713 - p.GetY()) * 110610, places=2
            )
        self.assertFalse(addresses)

    def test_complete_footprints_including_partial_boundary_buildings(self):
        source = self.db.GetLayerByName("buildings")
        wgs = self.db.GetLayerByName("services").GetSpatialRef()
        window = geo.box(-600, -600, 600, 600)
        actual = {b["id"]: b["ring"] for b in self.data["buildings"]}
        for row in source:
            geom = row.geometry().Clone()
            geom.TransformTo(wgs)
            vertices = [
                [(x - 79.191008) * 109450, (-10.332713 - y) * 110610]
                for x, y in geom.GetGeometryRef(0).GetPoints()[:-1]
            ]
            if window.intersects(geo.Polygon(vertices)):
                self.assertEqual(
                    actual.pop(row["id"]),
                    [[round(x, 2), round(z, 2)] for x, z in vertices],
                )
        self.assertFalse(actual)

    def test_road_and_water_geometry_at_both_crossings(self):
        roads = self.data["roads"]
        self.assertEqual(len(roads), 116)
        self.assertEqual(self.data["riverName"], "Marindi River")
        river = geo.LineString(self.data["river"])
        self.assertEqual(river.bounds[::2], (-600, 600))
        self.assertEqual(
            {b["name"] for b in self.data["bridges"]},
            {"Island Road", "Salvet coast road"},
        )
        for b in self.data["bridges"]:
            point = geo.Point(b["x"], b["z"])
            self.assertTrue(river.intersects(point))
            edges = [r for r in roads if point.intersects(geo.LineString(r["points"]))]
            self.assertEqual([e["name"] for e in edges], [b["name"]] * 2)
            self.assertEqual({e["width"] for e in edges}, {b["width"]})
            self.assertIn(b["id"], self.router.crossings)

    def test_journeys_follow_the_atlas(self):
        home = self.data["home"]
        self.assertEqual(home["address"], "4 Orchard Lane, Marindi")
        self.assertEqual([home["x"], home["z"]], [-441.32, -169.78])
        journeys = self.data["journeys"]
        self.assertEqual(journeys["walk"]["points"][0], home["stop"])
        obstacles = geo.MultiPolygon(
            [
                geo.Polygon(b["ring"])
                for b in self.data["buildings"]
                if b["siteId"] != "MK-001"
            ]
        )
        self.assertNotEqual(journeys["wetWalk"]["points"], journeys["walk"]["points"])
        for key in ("walk", "open", "closed", "wetWalk", "wetOpen", "wetClosed"):
            walk = key in ("walk", "wetWalk")
            expected = self.router.route(
                "HH-0000001" if walk else "ST-0014",
                "MK-001",
                mode="walk" if walk else "drive",
                season="rainy" if key.startswith("wet") else "dry",
                closed=["TC-TN--44476558_-7200000"]
                if key in ("closed", "wetClosed")
                else [],
            )
            trip = journeys[key]
            for field in (
                "minutes",
                "metres",
                "origin",
                "destination",
                "season",
                "mode",
                "closed",
            ):
                self.assertEqual(trip[field], expected[field])
            path = geo.LineString(trip["points"])
            self.assertGreater(path.distance(obstacles), 2)
            self.assertAlmostEqual(path.length, expected["metres"], delta=0.1)
            self.assertEqual(trip["points"][-1], [0, 0])

    def samples(self, grid, filename, limit):
        ds = gdal.Open(str(ROOT / "data/national" / filename))
        raster = ds.ReadAsArray()
        inverse = gdal.InvGeoTransform(ds.GetGeoTransform())
        lon, lat = self.data["center"]
        for axis, size in (("x", "cols"), ("z", "rows")):
            self.assertLessEqual(grid[axis], -limit)
            self.assertGreaterEqual(grid[axis] + (grid[size] - 1) * grid["step"], limit)
        for j in range(grid["rows"]):
            for i in range(grid["cols"]):
                x = grid["x"] + i * grid["step"]
                z = grid["z"] + j * grid["step"]
                u, v = gdal.ApplyGeoTransform(
                    inverse, lon + x / 109450, lat - z / 110610
                )
                self.assertAlmostEqual(u - int(u), 0.5, places=5)
                self.assertAlmostEqual(v - int(v), 0.5, places=5)
                yield float(raster[int(v), int(u)])

    def test_horizon_uses_local_datum_and_sea_level_for_ocean(self):
        grid = self.data["horizon"]
        self.assertEqual(grid["step"], 200)
        self.assertEqual(grid["base"], self.data["terrain"]["base"])
        self.assertEqual(
            grid["heights"],
            [
                round((0 if value == -9999 else value) - grid["base"])
                for value in self.samples(grid, "elevation_100m.tif", 10000)
            ],
        )

    def test_mobile_is_the_authored_grid(self):
        grid = self.data["mobile"]
        self.assertEqual(grid["step"], 400)
        self.assertEqual(
            grid["levels"], list(self.samples(grid, "mobile_atlas.tif", 600))
        )
        self.assertEqual(
            {grid["labels"][level] for level in grid["levels"]}, {"Reliable 4G"}
        )

    def test_terrain_retains_native_samples_and_market_datum(self):
        t = self.data["terrain"]
        self.assertEqual(t["step"], 25)
        self.assertEqual(len(t["heights"]), t["cols"] * t["rows"])
        ds = gdal.Open(str(ROOT / "data/national/marindi_25m.tif"))
        a = ds.ReadAsArray()
        u, v = gdal.ApplyGeoTransform(
            gdal.InvGeoTransform(ds.GetGeoTransform()), *self.data["center"]
        )
        x, z = u - 0.5, v - 0.5
        for k, height in enumerate(t["heights"]):
            i = x + (t["x"] + k % t["cols"] * 25) / 25
            j = z + (t["z"] + k // t["cols"] * 25) / 25
            self.assertAlmostEqual(i, round(i), places=3)
            self.assertAlmostEqual(j, round(j), places=3)
            self.assertAlmostEqual(
                height + t["base"], a[round(j), round(i)], delta=0.002
            )
        self.assertAlmostEqual(
            t["base"],
            sum(
                float(a[j, i]) * (1 - abs(x - i)) * (1 - abs(z - j))
                for j in (math.floor(z), math.ceil(z))
                for i in (math.floor(x), math.ceil(x))
            ),
            places=3,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--addresses", type=Path)
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    options, rest = parser.parse_known_args()
    ADDRESSES = options.addresses
    SNAPSHOT = options.snapshot
    unittest.main(argv=[sys.argv[0], *rest])
