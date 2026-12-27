"""Run with QGIS Python after building to a temporary output directory."""

import csv
import json
import subprocess
import sys
import unittest
from collections import defaultdict
from pathlib import Path

import shapely as geo
from osgeo import ogr

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
sys.path[0] = str(ROOT / "scripts")
from national_transport import Router  # noqa: E402

ogr.UseExceptions()


def features(db, name):
    layer = db.GetLayerByName(name)
    assert layer.GetSpatialRef().GetAuthorityCode(None) == "4326"
    for row in layer:
        yield row.items(), geo.from_wkb(bytes(row.geometry().ExportToWkb()))


class Transport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = OUT / "transport.gpkg"
        cls.db = ogr.Open(str(cls.package))
        cls.source = ogr.Open(str(ROOT / "data/geography/solmara.gpkg"))
        cls.router = Router(cls.package)
        cls.old = Router(cls.package, baseline=True)
        cls.stops = {r["id"]: (r, p) for r, p in features(cls.db, "net_stops")}
        cls.edges = list(features(cls.db, "net_edges"))

    def test_inventory_and_locations(self):
        manifest = json.loads((OUT / "transport.json").read_text())
        self.assertEqual(
            set(manifest["layers"]),
            {"net_stops", "net_nodes", "net_crossings", "net_edges"},
        )
        for name in manifest["layers"]:
            rows = [r["id"] for r, _ in features(self.db, name)]
            self.assertTrue(all(isinstance(i, str) and i for i in rows))
            self.assertEqual(len(set(rows)), len(rows))
        self.assertEqual(len(self.stops), 415 + 70 + 9 + 4)
        for layer, key in [("places", "place_id"), ("services", "id")]:
            for row, point in features(self.source, layer):
                self.assertEqual(point, self.stops[row[key]][1])
        for season in ["dry", "rainy"]:
            times = self.router.targets(["HF-001"], season=season)
            self.assertEqual(set(times), set(self.stops))
        for stop in ["ST-0542", "ST-0737"]:
            self.assertEqual(self.old.route(stop, "HF-001")["status"], "off-network")
            self.assertTrue(
                any(s["modelled"] for s in self.router.route(stop, "HF-001")["steps"])
            )

    def test_source_conservation_and_permissions(self):
        network = json.loads((ROOT / "data/country/network.json").read_text())
        groups = defaultdict(list)
        for r, line in self.edges:
            self.assertGreater(r["length_m"], 0)
            if r["modelled"]:
                self.assertEqual(r["class"], "trail")
                self.assertIsNone(r["source_index"])
                for season in ("dry", "rainy"):
                    self.assertFalse(r[f"{season}_vehicle"])
                    for mode in ("mixed", "drive"):
                        self.assertEqual(
                            r[f"{season}_walk_min"], r[f"{season}_{mode}_min"]
                        )
            else:
                groups[r["source_index"]].append((r, line))
        self.assertEqual(len(groups), len(network["edges"]))
        for index, edge in enumerate(network["edges"], 1):
            parts = groups[index]
            self.assertAlmostEqual(
                sum(r["length_m"] for r, _ in parts), edge["metres"], places=5
            )
            combined = geo.union_all([g for _, g in parts])
            self.assertLess(
                geo.hausdorff_distance(combined, geo.LineString(edge["points"])),
                1e-9,
            )
            for i, season in enumerate(("dry", "rainy")):
                for mode, source in [("walk", "foot"), ("mixed", "mixed")]:
                    durations = [r[f"{season}_{mode}_min"] for r, _ in parts]
                    if edge[source][i] is None:
                        self.assertTrue(all(m is None for m in durations))
                    else:
                        self.assertAlmostEqual(
                            sum(durations), edge[source][i], places=8
                        )

    def test_noding_and_crossings(self):
        nodes = {r["id"]: p for r, p in features(self.db, "net_nodes")}
        for row, point in self.stops.values():
            self.assertEqual(nodes[row["node_id"]], point)
        crossings = dict()
        for row, point in features(self.db, "net_crossings"):
            crossings[row["id"]] = point
            self.assertEqual(nodes[row["node_id"]], point)
        for name in ("crossings", "street_crossings"):
            for row, pt in features(self.source, name):
                self.assertLess(crossings[row["crossing_id"]].distance(pt), 1e-9)
        land = geo.union_all([g for _, g in features(self.source, "islands")])
        land -= geo.union_all([g for _, g in features(self.source, "lakes")])
        water = geo.union_all([g for _, g in features(self.source, "water_reaches")])
        points = geo.MultiPoint(list(crossings.values()))
        lines = [g for _, g in self.edges]
        index = geo.STRtree(lines)
        for i, (row, line) in enumerate(self.edges):
            self.assertTrue(line.is_simple)
            self.assertEqual(nodes[row["from_node"]], geo.Point(line.coords[0]))
            self.assertEqual(nodes[row["to_node"]], geo.Point(line.coords[-1]))
            if row["modelled"]:
                self.assertTrue(land.covers(line), row)
                self.assertLessEqual(row["max_grade_pct"], 25.001)
            for hit in geo.get_parts(line.intersection(water)):
                if not hit.is_empty:
                    self.assertEqual(hit.geom_type, "Point")
                    self.assertLess(hit.distance(points), 1e-9)
                    self.assertLess(hit.distance(line.boundary), 1e-9)
            for j in index.query(line, predicate="intersects"):
                if i < j:
                    self.assertTrue(line.touches(lines[j]), (row, self.edges[j][0]))
                    crossing = line.intersection(lines[j])
                    self.assertTrue(line.boundary.covers(crossing))
                    self.assertTrue(lines[j].boundary.covers(crossing))

    def test_paths_avoid_mapped_roofs(self):
        source = json.loads((ROOT / "data/country/roofs.geojson").read_text())
        index = geo.STRtree(
            [geo.geometry.shape(f["geometry"]) for f in source["features"]]
        )
        for row, line in self.edges:
            if row["modelled"]:
                self.assertEqual(
                    len(index.query(line, predicate="intersects")), 0, row["id"]
                )

    def test_baseline_against_all_facility_estimates(self):
        with (ROOT / "data/country/facility-travel.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 21000)
        results = {}
        expanded = {}
        additions = 0
        for r in rows:
            mode = "walk" if r["mode"] == "foot" else r["mode"]
            origin, site, season = r["originId"], r["siteId"], r["season"]
            key = origin, mode, season
            if key not in results:
                results[key] = self.old.targets([origin], mode, season)
                expanded[key] = self.router.targets([origin], mode, season)
            route = results[key].get(site)
            new = expanded[key].get(site)
            if new and not route:
                self.assertEqual(r["status"], "off-network")
                self.assertTrue(origin in ("ST-0542", "ST-0737") or site == "PS-009")
                additions += 1
            elif route:
                for a, b in zip(route[:3], new[:3], strict=True):
                    self.assertAlmostEqual(a, b)
            if route is None:
                self.assertEqual(
                    self.old.route(origin, site, mode, season)["status"], r["status"]
                )
            else:
                minutes, distance, wait, _ = route
                self.assertEqual(r["status"], "reachable")
                self.assertEqual(
                    max(int(distance > 0), round(minutes)), int(r["minutes"]), r
                )
                self.assertEqual(round(distance), int(r["metres"]), r)
                self.assertEqual(wait, int(r["ferryWait"]), r)
        self.assertEqual(additions, 818)

    def test_directions_and_disruptions(self):
        for season, wait in (("dry", 25), ("rainy", 65)):
            trip = self.router.route("ST-0739", "HF-004", "mixed", season)
            self.assertEqual(trip["wait_minutes"], wait)
            self.assertEqual(sum(s["wait_minutes"] for s in trip["steps"]), wait)
            self.assertAlmostEqual(
                sum(s["minutes"] for s in trip["steps"]), trip["minutes"]
            )
            self.assertIn("FR-02", [s["ferry_id"] for s in trip["steps"]])
            self.assertTrue(all(s["instruction"] for s in trip["steps"]))
            sailing = next(s for s in trip["steps"] if s["ferry_id"])
            self.assertIn("Pyr Ferry", sailing["instruction"])
            self.assertIn(f"{wait} min", sailing["instruction"])
            for a, b in zip(trip["steps"], trip["steps"][1:]):
                self.assertEqual(a["to_node"], b["from_node"])
                self.assertEqual(a["coordinates"][-1], b["coordinates"][0])
            self.assertEqual(
                self.router.route("ST-0739", "HF-004", closed=("FR-02",))["status"],
                "unreachable",
            )
            for mode in ("walk", "drive"):
                self.assertEqual(
                    self.router.route("ST-0739", "HF-004", mode)["status"],
                    "unreachable",
                )
            walk = self.router.route("ST-0904", "HF-004", "walk", season)
            self.assertEqual(set(s["mode"] for s in walk["steps"]), {"walk"})
            first = next(s["crossing_id"] for s in walk["steps"] if s["crossing_id"])
            detour = self.router.route("ST-0904", "HF-004", "walk", season, (first,))
            self.assertNotIn(first, [s["crossing_id"] for s in detour["steps"]])
            self.assertTrue(
                detour["minutes"] is None or detour["minutes"] > walk["minutes"]
            )
        self.assertRaises(ValueError, self.router.route, "ST-0739", "bad")
        self.assertRaises(ValueError, self.router.targets, ["HF-004"], closed=["bad"])
        self.assertRaises(ValueError, self.router.targets, ["HF-004"], mode="bad")
        self.assertRaises(ValueError, self.router.targets, ["HF-004"], season="bad")

    def test_route_command(self):
        process = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "scripts/national_transport.py"),
                str(self.package),
                "LC-030310-01",
                "HF-004",
                "--season",
                "rainy",
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(process.stderr, "")
        self.assertEqual(json.loads(process.stdout)["wait_minutes"], 65)

    def test_exact_closures_and_cli_errors(self):
        trip = self.router.route("LC-030310-01", "HF-004")
        key = trip["steps"][0]["id"]
        self.assertRegex(key, r"^NP-LC-030310-01-[0-9a-f]{16}$")
        self.assertEqual(
            self.router.route("LC-030310-01", "HF-004", closed=[key])["status"],
            "unreachable",
        )
        for package, extra, message in [
            (self.package, ["--close", "NE-0001-1"], "Unknown closure"),
            (self.package, ["--season", "bad"], "invalid choice"),
            (
                ROOT / "data/geography/solmara.gpkg",
                [],
                "Missing national transport layers",
            ),
            (OUT / "missing.gpkg", [], "Cannot open"),
        ]:
            p = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "scripts/national_transport.py"),
                    str(package),
                    "LC-030310-01",
                    "HF-004",
                    *extra,
                ],
                text=True,
                capture_output=True,
            )
            self.assertEqual(p.returncode, 2)
            self.assertFalse(p.stdout)
            self.assertIn(message, p.stderr)
            self.assertNotIn("Traceback", p.stderr)


if __name__ == "__main__":
    unittest.main()
