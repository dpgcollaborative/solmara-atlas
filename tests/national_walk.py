"""Audit residential hospital estimates and the actual paths in walk.csv."""

import csv
import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path

import networkx as nx
import numpy as np
import shapely as geo
from osgeo import gdal, ogr
from pyproj import Transformer

sys.path[0] = str(Path(__file__).resolve().parents[1] / "scripts")
import national_walk as walk  # noqa: E402

ogr.UseExceptions()
gdal.UseExceptions()
UTM = Transformer.from_crs(4326, 32744, always_xy=True)


def shapes(db, name):
    layer = db.GetLayerByName(name)
    projected = layer.GetSpatialRef().GetAuthorityCode(None) == "32744"
    for r in layer:
        g = geo.from_wkb(bytes(r.geometry().ExportToWkb()))
        yield (
            r.items(),
            g if projected else geo.transform(g, UTM.transform, interleaved=False),
        )


class Local(unittest.TestCase):
    def test_barriers(self):
        shore = geo.box(0, 0, 100, 100) - geo.box(20, 20, 30, 30)
        obstacles = geo.STRtree(
            [geo.box(10, 10, 15, 15), geo.LineString([(40, 0), (40, 100)])]
        )
        a = np.array([[5, y] for y in [5, 12, 24, 35, 40]])
        b = np.array([[20, 5], [20, 12], [35, 24], [65, 35], [-1, 40]])
        self.assertEqual(
            walk.visible(a, b, shore, obstacles).tolist(),
            [True, False, False, False, False],
        )

    def test_grade(self):
        # Even with identical endpoint heights, a steep interior pitch is blocked.
        z = np.array([[10, 15, 10], [10, 17, 10], [10, 11, np.nan]])
        np.testing.assert_allclose(
            walk.climb(z, np.array([40, 40, 40])), [10, np.inf, np.inf]
        )

    def test_coastal_interpolation(self):
        # A land point need not have dry neighbours on every side.
        height = np.array([[2.0, 0.0], [4.0, 0.0]])
        valid = np.array([[1.0, 0.0], [1.0, 0.0]])
        positions = [[0.5, 0.5, 0.0, 0.5], [0.25, 0.51, 0.5, 1.0]]
        np.testing.assert_allclose(
            walk.heights(height, valid, positions), [3, np.nan, 2, np.nan]
        )


class National(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = ogr.Open(str(OUT / "national.gpkg"))
        cls.origins = {
            r["id"]: r.items() for r in cls.db.GetLayerByName("residential_points")
        }
        cls.edges = {e["id"]: (e, g) for e, g in shapes(cls.db, "net_edges")}
        cls.report = json.loads((OUT / "walk.json").read_text())
        with (OUT / "walk.csv").open(newline="") as src:
            cls.rows = list(csv.DictReader(src))

    def test_population_and_places(self):
        expected = {
            (key, season) for key in self.origins for season in ("dry", "rainy")
        }
        self.assertEqual({(r["id"], r["season"]) for r in self.rows}, expected)
        self.assertEqual(len(self.rows), len(expected))
        anchors = {
            (r["place_id"], r["season"]): r
            for r in (row.items() for row in self.db.GetLayerByName("service_access"))
            if r["category"] == "hospital"
            and r["mode"] == "mixed"
            and r["scenario"] == r["season"] + "_mixed"
        }
        for row in self.rows:
            origin = self.origins[row["id"]]
            for k in ("residents", "households", "place_id", "district_code"):
                self.assertEqual(row[k], str(origin[k]))
            anchor = anchors[row["place_id"], row["season"]]
            self.assertAlmostEqual(
                float(row["anchor_min"]), anchor["minutes"], places=5
            )
            self.assertEqual(row["anchor_hospital"], anchor["service_id"])
        for season in ("dry", "rainy"):
            groups = defaultdict(list)
            for r in self.rows:
                if r["season"] == season:
                    groups["national"].append(r)
                    groups[r["district_code"]].append(r)
            totals = self.report[season]["national"]
            self.assertEqual(totals["residents"], 1318200)
            self.assertLess(totals["unknown"], 0.1 * totals["residents"])
            for area, rows in groups.items():
                values = (
                    totals
                    if area == "national"
                    else self.report[season]["districts"][area]
                )
                known = [r for r in rows if r["status"] == "estimated"]
                self.assertEqual(
                    values["residents"], sum(int(r["residents"]) for r in rows)
                )
                self.assertEqual(
                    values["unknown"],
                    sum(int(r["residents"]) for r in rows if not r["minutes"]),
                )
                self.assertEqual(values["unknown_origins"], len(rows) - len(known))
                self.assertEqual(
                    values["unknown"], sum(values["unknown_by_status"].values())
                )
                distances = np.repeat(
                    [float(r["walk_m"]) for r in known],
                    [int(r["residents"]) for r in known],
                )
                if len(distances):
                    self.assertAlmostEqual(
                        values["walk_p95_m"],
                        np.quantile(distances, 0.95, method="inverted_cdf"),
                        delta=0.1,
                    )
                for field in ("anchor_min", "minutes"):
                    self.assertEqual(
                        values["within60"][field],
                        sum(
                            int(r["residents"]) for r in known if float(r[field]) <= 60
                        ),
                    )
                self.assertEqual(
                    values["within60"]["lost"] - values["within60"]["gained"],
                    values["within60"]["anchor_min"] - values["within60"]["minutes"],
                )

    def test_brenholm_bank(self):
        # A cluster across the Belan can reach Island Road on its own bank.
        # A narrow search missed the connection beyond the last homes.
        for season in ("dry", "rainy"):
            cluster = [
                r
                for r in self.rows
                if r["place_id"] == "ST-0511" and r["season"] == season
            ]
            self.assertGreater(
                sum(int(r["residents"]) for r in cluster if r["minutes"]), 13000
            )

    def test_walk_lines(self):
        land = geo.union_all([g for _, g in shapes(self.db, "islands")])
        land -= geo.union_all([g for _, g in shapes(self.db, "lakes")])
        geo.prepare(land)
        barriers = geo.STRtree(
            [
                g
                for layer in ("water_reaches", "buildings")
                for _, g in shapes(self.db, layer)
            ]
        )
        doors = {r["id"]: g for r, g in shapes(self.db, "addresses")}
        known = [r for r in self.rows if r["status"] == "estimated"]
        paths = geo.from_wkt([r["walk_wkt"] for r in known])
        self.assertTrue(geo.covers(land, paths).all())
        self.assertFalse(barriers.query(paths, predicate="intersects").size)
        self.assertLess(geo.length(paths).max(), 3001)
        np.testing.assert_allclose(
            geo.length(paths), [float(r["walk_m"]) for r in known], atol=0.1
        )
        self.assertTrue(
            (
                geo.distance(
                    geo.get_point(paths, 0),
                    [doors[self.origins[r["id"]]["address_id"]] for r in known],
                )
                < 0.51
            ).all()
        )
        entries = geo.line_interpolate_point(
            [self.edges[r["edge_id"]][1] for r in known],
            [float(r["fraction"]) for r in known],
            normalized=True,
        )
        self.assertLess(geo.distance(entries, geo.get_point(paths, -1)).max(), 0.01)

    def test_terrain_profiles(self):
        # Reconstruct the bilinear interpolation from the delivered WKT and grid.
        known = [r for r in self.rows if r["status"] == "estimated"]
        paths = geo.from_wkt([r["walk_wkt"] for r in known])
        points, path = geo.get_coordinates(paths, return_index=True)
        i = np.flatnonzero(path[:-1] == path[1:])
        lengths = np.linalg.norm(points[i] - points[i + 1], axis=1)
        self.assertLess(lengths.max(), 120.002)
        with gdal.Open(str(OUT / "elevation_100m.tif")) as src:
            z = src.ReadAsArray().astype(float)
            nodata = src.GetRasterBand(1).GetNoDataValue()
            x0, dx, _, y0, _, dy = src.GetGeoTransform()
        inverse = Transformer.from_crs(32744, 4326, always_xy=True)
        profiles = []
        for xy in np.linspace(points[i], points[i + 1], 6):
            x, y = inverse.transform(*xy.T)
            col = (x - x0) / dx - 0.5
            row = (y - y0) / dy - 0.5
            total = np.zeros(len(i))
            support = np.zeros(len(i))
            for u, v in ((0, 0), (0, 1), (1, 0), (1, 1)):
                a, b = col.astype(int) + u, row.astype(int) + v
                weight = (1 - abs(col - a)) * (1 - abs(row - b)) * (z[b, a] != nodata)
                total += weight * z[b, a]
                support += weight
            self.assertGreater(support.min(), 0.49998)
            profiles.append(total / support)
        jumps = np.abs(np.diff(profiles, axis=0))
        self.assertTrue((jumps <= lengths * 0.25 / 5 + 0.001).all())
        np.testing.assert_allclose(
            np.bincount(path[i], weights=jumps.sum(axis=0)),
            [float(r["relief_m"]) for r in known],
            atol=0.01,
        )

    def test_costs_and_stories(self):
        nodes = {r["id"]: r["node_id"] for r in self.db.GetLayerByName("net_stops")}
        homes = {
            r["origin_id"]: r["id"] for r in self.db.GetLayerByName("household_links")
        }
        hubs = {
            r["id"]
            for r in self.db.GetLayerByName("services")
            if r["kind"].endswith("-hospital")
        }
        self.assertEqual(len(homes), 9)
        self.assertEqual(len(hubs), 5)
        for season, speed in (("dry", 3), ("rainy", 2)):
            graph = nx.MultiGraph()
            cost = season + "_mixed_min"
            for edge, _ in self.edges.values():
                if edge[cost] is not None:
                    graph.add_edge(
                        edge["from_node"], edge["to_node"], weight=edge[cost]
                    )
            best = {
                k: nx.single_source_dijkstra_path_length(graph, nodes[k]) for k in hubs
            }
            stories = set()
            for row in self.rows:
                if row["season"] != season:
                    continue
                if row["id"] in homes:
                    home = homes[row["id"]]
                    stories.add(home)
                    self.assertEqual(row["story_id"], home)
                    self.assertAlmostEqual(
                        float(row["story_min"]),
                        min(b[nodes[home]] for b in best.values()),
                        places=5,
                    )
                else:
                    self.assertFalse(row["story_min"])
                if row["status"] != "estimated":
                    self.assertIn(row["status"], ("no-link", "walk-limit"))
                    self.assertFalse(
                        row["minutes"]
                        or row["edge_id"]
                        or row["hospital"]
                        or row["walk_wkt"]
                    )
                    continue
                e, _ = self.edges[row["edge_id"]]
                self.assertNotIn(e["kind"], ("ferry", "approach"))
                self.assertNotIn(e["class"], ("causeway", "ferry"))
                self.assertIsNotNone(e[season + "_walk_min"])
                self.assertNotEqual(e["name"], "Edor visiting office path")
                f = float(row["fraction"])
                self.assertTrue(0 <= f <= 1)
                costs = {
                    k: min(
                        b[e["from_node"]] + f * e[cost],
                        b[e["to_node"]] + (1 - f) * e[cost],
                    )
                    for k, b in best.items()
                }
                self.assertAlmostEqual(
                    costs[row["hospital"]], min(costs.values()), places=5
                )
                self.assertIn(row["via_node"], (e["from_node"], e["to_node"]))
                leg = f if row["via_node"] == e["from_node"] else 1 - f
                self.assertAlmostEqual(
                    best[row["hospital"]][row["via_node"]] + leg * e[cost],
                    min(costs.values()),
                    places=5,
                )
                minutes = float(row["walk_m"]) * 0.06 / speed + 0.05 * float(
                    row["relief_m"]
                )
                self.assertAlmostEqual(float(row["walk_min"]), minutes, places=5)
                self.assertAlmostEqual(
                    float(row["minutes"]), minutes + min(costs.values()), places=5
                )
            self.assertEqual(stories, set(homes.values()))


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
