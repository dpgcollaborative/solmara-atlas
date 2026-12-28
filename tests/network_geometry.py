"""Run with the QGIS Python used to build the facility graph."""

import csv
import json
import sys
import unittest
from pathlib import Path

import shapely as geo
from osgeo import ogr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_network as model  # noqa: E402


class LocalNetwork(unittest.TestCase):
    def test_streets_need_matching_crossings(self):
        line = geo.LineString([(0, 0), (1, 0)])
        water = geo.LineString([(0.25, -1), (0.25, 1)])
        self.assertRaisesRegex(
            ValueError,
            "Crossing",
            model.check_crossings,
            "School Road",
            line,
            water,
            [],
        )
        model.check_crossings("School Road", line, water, [geo.Point(0.25, 0)])

    def test_regional_route_geometry_and_times_match_the_live_simulator(self):
        from simulate_access import simulate

        package = ROOT / "data/geography/solmara.gpkg"
        db = ogr.Open(str(package), 0)
        edges, nodes, _ = model.regional(db)
        by_id = {edge["edge_id"]: edge for edge in edges}
        context = ROOT / "data/context"
        destinations = {}
        for name in (
            "country/services.csv",
            "country/registration-offices.csv",
            "health/facilities.csv",
        ):
            with (ROOT / "data" / name).open(newline="", encoding="utf-8") as file:
                destinations.update(
                    (f["id"], f["settlementId"]) for f in csv.DictReader(file)
                )
        lines = json.loads((context / "travel-routes.geojson").read_text())["features"]
        for route in lines:
            p = route["properties"]
            key = p["travelId"]
            dest = destinations[p["destinationId"]]
            result = simulate(package, p["settlementId"], dest, p["mode"], p["season"])
            self.assertEqual(result["status"], "reachable", key)
            self.assertAlmostEqual(
                result["minutes"], p["minutes"], delta=0.501, msg=key
            )
            self.assertAlmostEqual(result["km"], p["distanceKm"], delta=0.0051, msg=key)
            self.assertEqual(result["wait_minutes"], p["ferryWaitMinutes"] or 0, key)
            path = [nodes[p["settlementId"]][1]]
            for identifier in result["edge_ids"]:
                edge = by_id[identifier]["coordinates"]
                if edge[-1] == path[-1]:
                    edge = edge[::-1]
                self.assertEqual(edge[0], path[-1], key)
                path.extend(edge[1:])
            self.assertEqual(path[-1], nodes[dest][1], key)
            self.assertEqual(
                [list(xy) for xy in path], route["geometry"]["coordinates"], key
            )

    def test_network_matches_source_layers(self):
        db = ogr.Open(str(ROOT / "data/geography/solmara.gpkg"), 0)
        edges, nodes, _ = model.regional(db)
        network = model.facility_network(db, edges, nodes)
        actual = json.loads((ROOT / "data/country/network.json").read_text())
        self.assertTrue(json.loads(json.dumps(network)) == actual)
        rivers = geo.union_all([g for _, g in model.layer(db, "water_reaches")])
        shore = geo.union_all([g for _, g in model.layer(db, "islands")])
        shore -= geo.union_all([g for _, g in model.layer(db, "lakes")])
        for edge in network["edges"]:
            if edge["edgeId"]:
                continue
            line = geo.LineString(edge["points"])
            self.assertTrue(shore.covers(line), edge["name"])
            if edge["kind"] in {"approach", "street_link"}:
                self.assertFalse(line.intersects(rivers), edge["name"])


if __name__ == "__main__":
    unittest.main()
