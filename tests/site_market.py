"""Audit the street and entrance graph against both national and A2 sources."""

from collections import Counter
from contextlib import closing
from itertools import combinations
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

import networkx as nx
from osgeo import ogr
from pyproj import Transformer
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import site_market as market  # noqa: E402

PARENT = ROOT / "data/current/solmara.gpkg"
ADDRESSES = ROOT / "data/addresses/addresses.gpkg"


def read(path, name, where=None):
    project = Transformer.from_crs(4326, 32744, always_xy=True).transform
    with ogr.Open(str(path)) as db:
        layer = db.GetLayerByName(name)
        if where:
            layer.SetAttributeFilter(where)
        geographic = layer.GetSpatialRef().GetAuthorityCode(None) == "4326"
        for f in layer:
            g = sh.from_wkb(bytes(f.geometry().ExportToWkb()))
            if geographic:
                g = sh.transform(g, project, interleaved=False)
            yield f.items(), g


class Perimeter(unittest.TestCase):
    def test_share_coincident_cuts_and_keep_corners(self):
        ring = sh.LineString([(0, 0), (8, 0), (8, 5), (0, 5), (0, 0)])
        points = [sh.Point(0, 0), sh.Point(4, 5), sh.Point(8, 2), sh.Point(4, 5)]
        legs = list(market._ring_legs(ring, points))
        self.assertEqual(len(legs), 3)
        self.assertEqual(sum(g.length for g in legs), ring.length)
        self.assertTrue(sh.union_all(legs).equals(ring))

    def test_disconnected_approach_is_not_snapped_silently(self):
        ring = sh.LineString([(0, 0), (8, 0), (8, 5), (0, 5), (0, 0)])
        with self.assertRaisesRegex(ValueError, "perimeter"):
            list(market._ring_legs(ring, [sh.Point(1, 1), sh.Point(0, 2)]))


class Square(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patch = market.replacement()
        cls.old = {r["id"]: (r, g) for r, g in read(PARENT, "net_edges")}
        cls.edges = {
            k: v for k, v in cls.old.items() if k not in cls.patch.remove_edges
        } | cls.patch.edges
        cls.ring = next(read(PARENT, "market_perimeter"))[1]

    def test_six_intrusions_are_gone_and_only_doors_touch_hall(self):
        roofs = [g for _, g in read(ADDRESSES, "structures", "place_id='ST-0516'")]
        tree = sh.STRtree(roofs)
        before = tree.query([g for _, g in self.old.values()], predicate="intersects")
        self.assertEqual(len(before[0]), 6)
        for row, g in self.edges.values():
            if row["kind"] == "approach" and row["name"] in ("MK-001", "AT-002"):
                self.assertEqual(
                    g.coords[0], self.patch.stops[row["name"]][1].coords[0]
                )
                for i in tree.query(g, predicate="intersects"):
                    self.assertLess(
                        g.intersection(roofs[i]).hausdorff_distance(
                            sh.Point(g.coords[0])
                        ),
                        1e-6,
                    )
            else:
                self.assertEqual(
                    len(tree.query(g, predicate="intersects")), 0, row["id"]
                )
        for d, g in read(ADDRESSES, "doors", "site_id IN ('MK-001','AT-002')"):
            self.assertEqual(g, self.patch.stops[d["site_id"]][1])
        self.assertTrue(self.ring.covers(self.patch.stops["ST-0516"][1]))

    def test_noded_perimeter_and_clean_joins(self):
        patch = self.patch
        self.assertEqual(len(patch.remove_edges), 11)
        self.assertEqual(len(patch.remove_nodes), 4)
        ring = [g for r, g in patch.edges.values() if r["name"] == "Market Square"]
        self.assertAlmostEqual(sum(g.length for g in ring), 392)
        self.assertTrue(sh.union_all(ring).equals(self.ring))
        nodes = {
            r["id"]: g
            for r, g in read(PARENT, "net_nodes")
            if r["id"] not in patch.remove_nodes
        }
        nodes.update({k: g for k, (_, g) in patch.nodes.items()})
        degree = Counter()
        for row, line in self.edges.values():
            for field, ix in (("from_node", 0), ("to_node", -1)):
                self.assertLess(
                    nodes[row[field]].distance(sh.Point(line.coords[ix])), 1e-5
                )
                degree[row[field]] += 1
        self.assertEqual(set(degree), set(nodes))
        for key, (r, _) in patch.nodes.items():
            self.assertEqual(r["degree"], degree[key])
        for r, _ in read(PARENT, "net_crossings"):
            self.assertIn(r["node_id"], nodes)
        near = [(r, g) for r, g in self.edges.values() if g.distance(self.ring) < 1]
        for (r, a), (s, b) in combinations(near, 2):
            if a.intersects(b):
                self.assertTrue(a.touches(b))
                self.assertEqual(a.intersection(b).geom_type, "Point")
                self.assertTrue(
                    {r["from_node"], r["to_node"]} & {s["from_node"], s["to_node"]}
                )

    def test_old_legs_replay_across_square_both_seasons(self):
        p = self.patch
        self.assertEqual(set(p.crosswalk), p.remove_edges)
        self.assertEqual(set(p.node_map), p.remove_nodes)
        for key, path in p.crosswalk.items():
            old = self.old[key][0]
            node = p.node_map.get(old["from_node"], old["from_node"])
            self.assertTrue(path)
            for leg in path:
                r, _ = p.edges[leg]
                pair = {r["from_node"], r["to_node"]}
                self.assertIn(node, pair)
                (node,) = pair - {node}
                for season in ("dry", "rainy"):
                    if old[season + "_vehicle"]:
                        self.assertTrue(r[season + "_vehicle"])
            self.assertEqual(node, p.node_map.get(old["to_node"], old["to_node"]))
        for season in ("dry", "rainy"):
            vehicle, walk = nx.Graph(), nx.Graph()
            for r, g in p.edges.values():
                self.assertAlmostEqual(r["length_m"], g.length)
                self.assertGreaterEqual(r["max_grade_pct"], 0)
                self.assertGreaterEqual(r["relief_m"], 0)
                for mode in ("mixed", "walk", "drive"):
                    self.assertGreater(r[season + "_" + mode + "_min"], 0)
                if r[season + "_vehicle"]:
                    vehicle.add_edge(r["from_node"], r["to_node"])
                    self.assertNotEqual(r["class"], "trail")
                walk.add_edge(r["from_node"], r["to_node"])
            self.assertTrue(nx.is_connected(vehicle))
            self.assertTrue(nx.is_connected(walk))
            for key in ("MK-001", "AT-002"):
                self.assertNotIn(p.stops[key][0]["node_id"], vehicle)

    def test_channel_contacts_at_the_two_bridges_are_unchanged(self):
        reaches = [g for _, g in read(PARENT, "water_reaches")]
        water = sh.STRtree(reaches)

        def contacts(edges):
            lines = [g for _, g in edges.values() if g.distance(self.ring) < 350]
            i, j = water.query(lines, predicate="intersects")
            return sh.union_all(
                [lines[a].intersection(reaches[b]) for a, b in zip(i, j)]
            )

        before, after = contacts(self.old), contacts(self.edges)
        self.assertEqual(len(before.geoms), 2)
        self.assertLess(before.hausdorff_distance(after), 1e-6)

    def test_reanchor_copy_preserves_every_walk_and_refuses_parent(self):
        with self.assertRaises(ValueError):
            market.reanchor(ADDRESSES, self.patch)
        with tempfile.TemporaryDirectory() as work:
            copy = Path(work) / "copy.gpkg"
            with closing(sqlite3.connect(copy, uri=True)) as db:
                db.execute("ATTACH ? AS a", (ADDRESSES.as_uri() + "?mode=ro",))
                db.execute(
                    "CREATE TABLE walks AS SELECT * FROM a.walks WHERE place_id='ST-0516'"
                )
                db.commit()
                db.execute(
                    "UPDATE walks SET geom=(SELECT geom FROM walks WHERE door_id='D-0516-10948X') WHERE door_id='D-0516-10948'"
                )
                db.commit()
                with self.assertRaisesRegex(ValueError, "W-0516-10948"):
                    market.reanchor(copy, self.patch)
                self.assertEqual(
                    db.execute(
                        "SELECT count(*) FROM walks w JOIN a.walks old USING(fid) WHERE w.edge_id != old.edge_id"
                    ).fetchone()[0],
                    0,
                )
                db.execute(
                    "UPDATE walks SET geom=(SELECT geom FROM a.walks WHERE door_id='D-0516-10948') WHERE door_id='D-0516-10948'"
                )
                db.commit()
                self.assertEqual(market.reanchor(copy, self.patch), 59)
                self.assertEqual(market.reanchor(copy, self.patch), 0)
                new = db.execute("SELECT id, edge_id, fraction, geom FROM walks")
                records = {key: (edge, fraction, g) for key, edge, fraction, g in new}
                self.assertEqual(
                    db.execute(
                        "SELECT count(*) FROM walks w JOIN a.walks old USING(fid) WHERE w.geom != old.geom"
                    ).fetchone()[0],
                    0,
                )
            for w, g in read(ADDRESSES, "walks", "place_id='ST-0516'"):
                edge, fraction, _ = records[w["id"]]
                self.assertNotEqual(self.edges[edge][0]["kind"], "approach")
                target = self.edges[edge][1].interpolate(fraction, normalized=True)
                self.assertLess(sh.Point(g.coords[-1]).distance(target), 0.01)

    def test_export_is_a_metric_patch_and_refuses_replacement(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "square"
            p = market.build(folder)
            with self.assertRaises(FileExistsError):
                market.build(folder)
            with ogr.Open(str(folder / "market.gpkg")) as db:
                for name, records in (
                    ("net_nodes", p.nodes),
                    ("net_edges", p.edges),
                    ("net_stops", p.stops),
                ):
                    layer = db.GetLayerByName(name)
                    self.assertEqual(
                        layer.GetSpatialRef().GetAuthorityCode(None), "32744"
                    )
                    self.assertEqual({r["id"] for r in layer}, set(records))
                links = db.GetLayerByName("market_links")
                self.assertEqual(len(links), sum(map(len, p.crosswalk.values())))


if __name__ == "__main__":
    unittest.main()
