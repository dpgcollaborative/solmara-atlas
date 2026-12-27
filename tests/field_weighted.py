"""Audit the weighted first mile against all A3 doors and the exported GIS network."""

import csv
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

import networkx as nx
import numpy as np
from osgeo import ogr
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_national  # noqa: E402
import field_walks as walks  # noqa: E402
import field_weighted as weighted  # noqa: E402
from map_districts import shapes  # noqa: E402
from national_walk import shapes as metric  # noqa: E402


class Entry(unittest.TestCase):
    def test_equal_times_use_network_length_before_hospital_id(self):
        edge = dict(length_m=120, from_node="A", to_node="B", dry_mixed_min=4)
        costs = {"A": (20, 300, 0, "HF-A"), "B": (20, 240, 0, "HF-B")}
        self.assertEqual(weighted.via(edge, 0.5, "dry_mixed_min", costs), "B")
        self.assertEqual(weighted.via(edge, 0.2, "dry_mixed_min", costs), "A")


class Weighted(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.folder = Path(scratch.name)
        cls.package = cls.folder / "national.gpkg"
        source = NATIONAL / "national.gpkg"
        if not source.exists():
            source = FIELD / "solmara.gpkg"
        shutil.copyfile(source, cls.package)
        for key in ("planning.json", "planning.geojson", "elevation_100m.tif"):
            source_file = NATIONAL / key
            if key == "elevation_100m.tif" and NATIONAL == FIELD:
                source_file = FIELD / "basemaps" / key
            shutil.copyfile(source_file, cls.folder / key)
        # Recreate the stage immediately before comparison_layers on a private copy.
        with ogr.Open(str(cls.package), 1) as db:
            for layer in (
                "walk_access",
                "walk_paths",
                "hospital_candidates",
                "planning_access",
            ):
                if db.GetLayerByName(layer) is not None:
                    db.DeleteLayer(layer)
        weighted.build(FIELD, cls.folder)
        build_national.comparison_layers(cls.folder)
        with (cls.folder / "walk.csv").open(newline="") as stream:
            cls.rows = list(csv.DictReader(stream))
        cls.report = json.loads((cls.folder / "walk.json").read_text())
        cls.address = walks.read(FIELD / "addresses/addresses.gpkg")
        cls.addClassCleanup(cls.address.close)
        cls.db = walks.read(cls.package)
        cls.addClassCleanup(cls.db.close)
        cls.address.execute("ATTACH ? as n", (cls.package.as_uri() + "?mode=ro",))

    def test_weights_household_stories_and_summaries(self):
        self.assertEqual(len(self.rows), 32652)
        if (FIELD / "release.json").is_file():
            self.assertEqual(self.report, json.loads((FIELD / "walk.json").read_text()))
            self.assertTrue(
                (FIELD / "walk.csv").read_bytes()
                == (self.folder / "walk.csv").read_bytes()
            )
        self.assertIn("sample", self.report["method"].lower())
        stories = dict(self.db.execute("SELECT origin_id,id FROM household_links"))
        for season in ("dry", "rainy"):
            rows = [r for r in self.rows if r["season"] == season]
            summary = self.report[season]["national"]
            self.assertEqual(summary["origins"], 16326)
            self.assertEqual(sum(int(r["residents"]) for r in rows), 1318200)
            self.assertEqual(sum(int(r["households"]) for r in rows), 313233)
            self.assertEqual(
                {r["id"]: r["story_id"] for r in rows if r["story_id"]}, stories
            )
            self.assertEqual(
                sum(int(r["residents"]) for r in rows if float(r["minutes"]) <= 60),
                summary["within60"]["minutes"],
            )
        self.assertEqual(
            self.db.execute("""SELECT count(*) FROM walk_access a JOIN residential_points p ON p.id=a.origin_id
        WHERE p.residents=a.residents AND p.households=a.households AND p.place_id=a.place_id""").fetchone()[
                0
            ],
            32652,
        )
        with self.assertRaises(FileExistsError):
            weighted.build(FIELD, self.folder)

    def test_every_route_matches_its_door_and_the_public_graph(self):
        full = self.folder / "all_doors"
        walks.calculate(FIELD, self.package, full)
        mapping = dict(
            self.address.execute(
                "SELECT d.id,p.id FROM doors d JOIN n.residential_points p ON d.source_id=p.address_id"
            )
        )
        with gzip.open(full / "effective.csv.gz", "rt", newline="") as stream:
            reference = {
                mapping[r["door_id"]]: r
                for r in csv.DictReader(stream)
                if r["door_id"] in mapping
            }
        self.assertEqual(len(reference), 16326)
        stops = dict(self.db.execute("SELECT id,node_id FROM net_stops"))
        for season in ("dry", "rainy"):
            graph = nx.MultiGraph()
            edges = {}
            for key, a, b, minutes in self.db.execute(
                f"SELECT id,from_node,to_node,{season}_mixed_min FROM net_edges"
            ):
                if minutes is not None:
                    edges[key] = a, b, minutes
                    graph.add_edge(a, b, weight=minutes)
            costs = nx.multi_source_dijkstra_path_length(
                graph, [stops[k] for k in self.report["hospitals"]]
            )
            for r in self.rows:
                if r["season"] != season:
                    continue
                actual = reference[r["id"]]
                self.assertEqual(r["edge_id"], actual["edge_id"])
                self.assertAlmostEqual(
                    float(r["fraction"]), float(actual["fraction"]), places=11
                )
                self.assertEqual(r["hospital"], actual[season + "_site"])
                self.assertEqual(
                    float(r["minutes"]), float(actual[season + "_hospital_min"])
                )
                self.assertEqual(
                    float(r["walk_min"]), float(actual[season + "_walk_min"])
                )
                self.assertAlmostEqual(
                    float(r["walk_m"]), float(actual["effective_m"]), delta=0.000051
                )
                a, b, cost = edges[r["edge_id"]]
                node = r["via_node"]
                self.assertIn(node, (a, b))
                fraction = float(r["fraction"])
                onward = cost * (fraction if node == a else 1 - fraction) + costs[node]
                self.assertAlmostEqual(
                    float(r["minutes"]), onward + float(r["walk_min"]), delta=2e-7
                )
                self.assertAlmostEqual(
                    float(r["anchor_min"]), costs[stops[r["place_id"]]]
                )
                if r["story_id"]:
                    self.assertAlmostEqual(
                        float(r["story_min"]), costs[stops[r["story_id"]]]
                    )

    def test_exported_paths_touch_only_the_start_door_and_no_water(self):
        roofs = sh.STRtree(
            shapes(r[0] for r in self.address.execute("SELECT geom FROM structures"))
        )
        with ogr.Open(str(self.package)) as db:
            water = sh.STRtree(
                [g for name in ("water_reaches", "lakes") for r, g in metric(db, name)]
            )
            land = sh.union_all([g for _, g in metric(db, "islands")])
            edges = {r["id"]: g for r, g in metric(db, "net_edges")}
        sh.prepare(land)
        data = self.address.execute("""
            SELECT l.geom, d.geom, g.geom, a.edge_id, a.fraction
            FROM n.walk_paths l JOIN n.walk_access a ON l.id=a.id
            JOIN n.residential_points p ON l.origin_id=p.id
            JOIN doors d ON p.address_id=d.source_id JOIN gates g ON g.door_id=d.id
        """)
        count = 0
        while items := data.fetchmany(1024):
            count += len(items)
            blobs, doors, gates, legs, fractions = zip(*items)
            lines = shapes(blobs)
            start = sh.get_point(lines, 0)
            self.assertTrue(sh.equals(start, shapes(doors)).all())
            self.assertTrue(sh.equals(sh.get_point(lines, 1), shapes(gates)).all())
            self.assertTrue(sh.covers(land, lines).all())
            self.assertEqual(len(water.query(lines, predicate="intersects")[0]), 0)
            i, j = roofs.query(lines, predicate="intersects")
            contacts = sh.intersection(lines[i], roofs.geometries[j])
            xy, index = sh.get_coordinates(contacts, return_index=True)
            self.assertTrue(np.all(sh.distance(sh.points(xy), start[i[index]]) < 1e-6))
            targets = sh.line_interpolate_point(
                [edges[key] for key in legs], fractions, normalized=True
            )
            self.assertLess(
                float(sh.distance(sh.get_point(lines, -1), targets).max()), 0.001
            )
        self.assertEqual(count, 32652)


if __name__ == "__main__":
    FIELD = Path(sys.argv.pop(1)).resolve()
    NATIONAL = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else FIELD
    unittest.main()
