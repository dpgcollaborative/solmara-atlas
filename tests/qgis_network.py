"""Cross-check regional directions and minutes using QGIS Python."""

import csv
import json
import sys
import unittest
from pathlib import Path

from osgeo import ogr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.qgis_network import RegionalNetwork  # noqa: E402


class RegionalRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ogr.UseExceptions()
        db = ogr.Open(str(PACKAGE), 0)
        cls.destinations = {"hospital": {}, "office": {}}
        for table in (
            "country/services",
            "country/registration-offices",
            "health/facilities",
        ):
            with (ROOT / "data" / (table + ".csv")).open() as fp:
                for row in csv.DictReader(fp):
                    if table.startswith("health/") and row["level"] in (
                        "district-hospital",
                        "referral-hospital",
                    ):
                        cls.destinations["hospital"][row["id"]] = row["settlementId"]
                    if row.get("kind") in ("cr-office", "civil-registration-office"):
                        cls.destinations["office"][row["id"]] = row["settlementId"]
        cls.ferry_origins = {
            row["settlementId"]
            for row in db.GetLayerByName("communities")
            if row["ferryRouteId"]
        }
        cls.lines = {
            row["edge_id"]: (
                row["from_node"],
                row["to_node"],
                [list(p) for p in row.geometry().GetPoints()],
            )
            for row in db.GetLayerByName("transport_edges")
        }

    def check_geometry(self, route, feature):
        self.assertEqual(route["status"], "reachable")
        coordinates = []
        durations = feature["properties"].get("segmentMinutes")
        for step in route["steps"]:
            a, b, points = self.lines[step["edge_id"]]
            self.assertIn(step["direction"], ("forward", "reverse"))
            if step["direction"] == "reverse":
                a, b, points = b, a, points[::-1]
            self.assertEqual((step["from_node"], step["to_node"]), (a, b))
            if coordinates:
                self.assertEqual(coordinates[-1], points[0])
            if durations is not None:
                # The atlas rounds each movement segment to eight decimal places.
                index = max(0, len(coordinates) - 1)
                count = len(points) - 1
                self.assertAlmostEqual(
                    step["minutes"] - step["wait_minutes"],
                    sum(durations[index : index + count]),
                    delta=count * 5e-9 + 1e-9,
                )
            coordinates.extend(points[1:] if coordinates else points)
        if durations is not None:
            self.assertEqual(len(durations), len(coordinates) - 1)
        self.assertEqual(coordinates, feature["geometry"]["coordinates"])
        self.assertAlmostEqual(
            route["minutes"], sum(s["minutes"] for s in route["steps"])
        )

    def test_all_regional_paths(self):
        context = ROOT / "data/context"
        features = json.loads((context / "travel-routes.geojson").read_text())[
            "features"
        ]
        lines = {f["properties"]["travelId"]: f for f in features}
        times = json.loads((context / "travel-times.geojson").read_text())["features"]
        networks = {}
        self.assertEqual(len(self.destinations["hospital"]), 14)
        self.assertEqual(len(self.destinations["office"]), 22)
        self.assertEqual(
            set(lines),
            {r["properties"]["travelId"] for r in times if r["properties"]["minutes"]},
        )
        self.assertEqual(len(times), 396)
        for feature in times:
            p = feature["properties"]
            key = p["mode"], p["season"]
            if key not in networks:
                networks[key] = RegionalNetwork(PACKAGE, *key)
            with self.subTest(trip=p["travelId"]):
                start = p["settlementId"]
                if key[0] == "ferry" and start not in self.ferry_origins:
                    self.assertEqual(p["status"], "not-applicable")
                    continue
                # Check the selected centre against every eligible alternative.
                options = {
                    site: networks[key].route(start, end)
                    for site, end in self.destinations[p["destinationType"]].items()
                    if end not in {"LC-040204-03", "LC-040204-05"}
                }
                available = [
                    (r["minutes"], site)
                    for site, r in options.items()
                    if r["status"] == "reachable"
                ]
                if not available:
                    statuses = {r["status"] for r in options.values()}
                    self.assertEqual(statuses, {p["status"]})
                    self.assertIsNone(p["minutes"])
                    continue
                self.assertEqual(p["status"], "reachable")
                _, best = min(available)
                self.assertEqual(best, p["destinationId"])
                route = options[best]
                if route["steps"]:
                    self.check_geometry(route, lines.pop(p["travelId"]))
                self.assertEqual(round(route["minutes"]), p["minutes"])
                self.assertEqual(round(route["km"], 2), p["distanceKm"])
                self.assertEqual(route["wait_minutes"], p["ferryWaitMinutes"] or 0)
                boats = [s["ferry_id"] for s in route["steps"] if s["ferry_id"]]
                self.assertEqual(
                    boats, [p["ferryRouteId"]] if p["ferryRouteId"] else []
                )
        self.assertFalse(lines)

    def test_seasonal_scenarios_and_marindi_detour(self):
        path = PACKAGE.with_name("Solmara-scenarios.geojson")
        features = json.loads(path.read_text())["features"]
        self.assertEqual(len(features), 6)
        for feature in features:
            p = feature["properties"]
            with self.subTest(scenario=feature["id"]):
                graph = RegionalNetwork(
                    PACKAGE, p["mode"], p["season"], p["closed_crossing"]
                )
                route = graph.route(p["origin"], p["destination"])
                self.check_geometry(route, feature)
                self.assertEqual([s["edge_id"] for s in route["steps"]], p["edge_ids"])
                self.assertEqual(round(route["minutes"], 2), p["minutes"])
                self.assertEqual(round(route["km"], 3), p["km"])
                self.assertEqual(route["wait_minutes"], p["wait_minutes"])

    def test_direction_and_one_sailing(self):
        ferry = RegionalNetwork(PACKAGE, "ferry", "rainy")
        out = ferry.route("ST-0739", "ST-0271")
        back = ferry.route("ST-0271", "ST-0739")
        self.assertAlmostEqual(out["minutes"], back["minutes"])
        self.assertEqual(back["wait_minutes"], 65)
        for a, b in zip(out["steps"], reversed(back["steps"]), strict=True):
            self.assertEqual(a["edge_id"], b["edge_id"])
            self.assertNotEqual(a["direction"], b["direction"])
        # Orvan to Nor requires one boat. Pyr to Nor would require two.
        self.assertEqual(ferry.route("ST-0904", "ST-0187")["status"], "reachable")
        self.assertEqual(ferry.route("ST-0739", "ST-0187")["status"], "unreachable")
        self.assertEqual(ferry.route("ST-0904", "ST-0271")["status"], "unreachable")

    def test_closure_and_mode(self):
        dry = RegionalNetwork(PACKAGE, "road", "dry")
        wet = RegionalNetwork(PACKAGE, "road", "rainy")
        self.assertEqual(dry.route("ST-0325", "ST-0238")["status"], "reachable")
        self.assertEqual(wet.route("ST-0325", "ST-0238")["status"], "unreachable")
        self.assertEqual(wet.route("ST-0904", "ST-0271")["status"], "off-network")
        self.assertEqual(dry.route("ST-0325", "ST-0325")["minutes"], 0)
        with self.assertRaisesRegex(ValueError, "settlement"):
            wet.route("ST-0325", "unknown")
        with self.assertRaisesRegex(ValueError, "crossing"):
            RegionalNetwork(PACKAGE, "road", "dry", "missing")
        with self.assertRaisesRegex(ValueError, "mode"):
            RegionalNetwork(PACKAGE, "mixed", "dry")
        with self.assertRaisesRegex(ValueError, "season"):
            RegionalNetwork(PACKAGE, "foot", "summer")


if __name__ == "__main__":
    PACKAGE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
