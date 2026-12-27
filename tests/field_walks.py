"""Audit corrected walk connections, counted populations and door-to-hospital costs."""

from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import sqlite3
import sys
import unittest

import networkx as nx
import numpy as np
import shapely as sh
from shapely.ops import substring

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_walks as walks  # noqa: E402
from map_districts import shapes  # noqa: E402


class Connections(unittest.TestCase):
    def test_enter_ring_after_gate_even_at_a_single_point(self):
        ring = {
            "west": sh.LineString([(0, 2), (0, -2)]),
            "east": sh.LineString([(5, -2), (5, 2)]),
        }
        # Ignore the first crossing inside a private spur. The public walk
        # crosses east, then doubles back. Follow travel order, not XY order.
        path = sh.LineString([(-2, 0), (2, 0), (7, 0), (7, 1), (-1, 1)])
        key, fraction, run, point = walks.first_contact(path, ring)
        self.assertEqual((key, fraction, run), ("east", 0.5, 7.0))
        self.assertEqual(point, sh.Point(5, 0))
        self.assertIsNone(
            walks.first_contact(sh.LineString([(-2, 0), (2, 0), (3, 1)]), ring)
        )

    def test_overlap_starts_at_gate_even_when_the_ring_runs_backwards(self):
        path = sh.LineString([(-3, 0), (0, 0), (0, 1.5)])
        ring = {"west": sh.LineString([(0, 2), (0, -2)])}
        key, fraction, run, _ = walks.first_contact(path, ring)
        self.assertEqual((key, fraction, run), ("west", 0.5, 3.0))

    def test_fraction_may_make_farther_end_faster(self):
        edge = dict(from_node="A", to_node="B", length_m=500, dry_mixed_min=10)
        nodes = {"A": (25, 70, 0, "HF-A"), "B": (1, 270, 0, "HF-B")}
        self.assertEqual(walks.join(edge, 0.2, "dry_mixed_min", nodes), (9, "HF-B"))
        self.assertEqual(walks.join(edge, 0.2, "dry_mixed_min", {}), (None, None))

    def test_point_crossing_is_not_a_stair_route(self):
        band = walks.stair_band([sh.LineString([(0, 0), (10, 10)])])
        paths = [sh.LineString([(0, 10), (10, 0)]), sh.LineString([(5, 5), (10, 10)])]
        np.testing.assert_allclose(
            walks.step_distances(paths, band), [0, 50**0.5], atol=1e-5
        )

    def test_invalid_fractions_are_never_clamped_to_an_endpoint(self):
        path = sh.LineString([(4, 3), (3, 2), (0, 0)])
        edge = sh.LineString([(0, 0), (2, 0)])
        with self.assertRaisesRegex(ValueError, "fraction"):
            walks.gaps([path], [edge], [-0.1])
        self.assertEqual(walks.gaps([path], [edge], [0.5])[0], 1)


def check_market(field, out, changes, costs, edges, perimeter):
    with (out / "market_joins.csv").open(newline="") as file:
        joins = {r["walk_id"]: r for r in csv.DictReader(file)}
    assert len(joins) == 12
    with closing(walks.read(field / "addresses/addresses.gpkg")) as db:
        rows = db.execute("SELECT id,geom,edge_id,fraction FROM walks")
        while batch := rows.fetchmany(8192):
            paths = shapes(r[1] for r in batch)
            for i in np.flatnonzero(sh.dwithin(paths, perimeter, 0.0001)):
                key, _, old_edge, old_fraction = batch[i]
                row = changes[key]
                join = joins.pop(key)
                path = paths[i]
                assert join["plan_edge_id"] == old_edge
                assert abs(float(join["plan_fraction"]) - old_fraction) < 1e-10
                assert (
                    join["edge_id"] == row["edge_id"]
                    and join["fraction"] == row["fraction"]
                )
                edge = edges[row["edge_id"]]
                f = float(row["fraction"])
                assert edge["name"] == "Market Square" and 0 <= f <= 1
                effective = float(row["effective_m"])
                point = sh.Point(float(join["easting"]), float(join["northing"]))
                assert point.distance(path.interpolate(effective)) < 0.0001
                assert effective >= sh.Point(path.coords[0]).distance(
                    sh.Point(path.coords[1])
                )
                assert (
                    abs(float(join["removed_m"]) - path.intersection(perimeter).length)
                    < 0.0001
                )
                assert abs(float(join["removed_m"]) + effective - path.length) < 0.0001
                assert substring(path, 0, effective - 0.001).disjoint(perimeter)
                projected = sh.transform(
                    shapes([edge["geom"]])[0], walks.UTM, interleaved=False
                )
                assert (
                    projected.interpolate(f, normalized=True).distance(point) < 0.0001
                )

                def total(link, t, metres):
                    return 0.03 * metres + min(
                        costs[link["from_node"]] + t * link["rainy_mixed_min"],
                        costs[link["to_node"]] + (1 - t) * link["rainy_mixed_min"],
                    )

                prior = total(edges[old_edge], old_fraction, path.length)
                now = total(edge, f, effective)
                assert abs(now - float(row["rainy_hospital_min"])) < 1e-5
                assert abs((prior - now) * 60 - float(join["rainy_saved_s"])) < 0.001
                if key == "W-0516-11029":
                    assert 58.73 < float(join["rainy_saved_s"]) < 58.75
                if int(row["residents"]):
                    assert 17.65 < float(join["rainy_saved_s"]) < 17.67
    assert not joins


def verify(field, output=None, national=None):
    """Independently route a sample using NetworkX and inspect every exported row."""
    out = output or field / "walks"
    src = national or field / "solmara.gpkg"
    stats = json.loads((out / "summary.json").read_text())
    with closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        nodes = dict(db.execute("SELECT id,node_id FROM net_stops"))
        edges = {r["id"]: dict(r) for r in db.execute("SELECT * FROM net_edges")}
        perimeter = shapes(
            [db.execute("SELECT geom FROM market_perimeter").fetchone()[0]]
        )[0]
        hospitals = [
            r[0]
            for r in db.execute(
                "SELECT id FROM services WHERE kind IN ('referral-hospital','district-hospital')"
            )
        ]
    graph = nx.MultiGraph()
    for edge in edges.values():
        if edge["rainy_mixed_min"] is not None:
            graph.add_edge(
                edge["from_node"], edge["to_node"], weight=edge["rainy_mixed_min"]
            )
    costs = nx.multi_source_dijkstra_path_length(
        graph, [nodes[key] for key in hospitals]
    )
    with (out / "changes.csv").open(newline="") as file:
        changes = {row["walk_id"]: row for row in csv.DictReader(file)}
    assert len(changes) == 59 + 26 + 1149
    check_market(field, out, changes, costs, edges, perimeter)
    assert stats["ring_joins"] == 12 and stats["ring_shortened"] == 11
    assert stats["ring_people"] == 109
    for site in ("MK-001", "AT-002"):
        row = next(row for row in changes.values() if row["site_id"] == site)
        assert abs(float(row["rainy_hospital_min"]) - costs[nodes[site]]) < 1e-5
        spur = next(
            e for e in edges.values() if e["kind"] == "approach" and e["name"] == site
        )
        assert abs(float(row["effective_m"]) - spur["length_m"]) < 0.001
        if site == "AT-002":
            assert 10.8 < float(row["plan_m"]) - float(row["effective_m"]) < 10.9
    terrace = changes["W-040303-01-04743"]
    assert int(terrace["steps"]) == 24 and not terrace["rainy_no_steps_min"]
    assert float(terrace["effective_m"]) > float(terrace["plan_m"]) + 4
    ids = set()
    people = steps = closed = covered = 0
    with gzip.open(out / "effective.csv.gz", "rt", newline="") as file:
        for i, row in enumerate(csv.DictReader(file)):
            key = row["walk_id"]
            ids.add(key)
            n = int(row["residents"])
            people += n
            if row["rainy_hospital_min"]:
                covered += n * (float(row["rainy_hospital_min"]) <= 60)
                closed += n * (not row["rainy_suspended_min"])
            if int(row["steps"]) or float(row["step_lane_m"]):
                steps += n
                assert not row["rainy_no_steps_min"]
            else:
                assert row["rainy_no_steps_min"] == row["rainy_hospital_min"]
            if key in changes:
                assert changes.pop(key) == row
            if i % 1021 == 0 and n:
                edge = edges[row["edge_id"]]
                f = float(row["fraction"])
                onward = min(
                    costs[edge["from_node"]] + edge["rainy_mixed_min"] * f,
                    costs[edge["to_node"]] + edge["rainy_mixed_min"] * (1 - f),
                )
                assert (
                    abs(
                        float(row["rainy_walk_min"])
                        + onward
                        - float(row["rainy_hospital_min"])
                    )
                    < 1e-5
                )
    assert not changes and len(ids) == 252263
    assert people == 1318200 and steps == 6360 and closed == 10218
    assert stats["rainy_within_hour"] == covered
    with (out / "places.csv").open(newline="") as file:
        places = list(csv.DictReader(file))
    assert len(places) == 415 and sum(int(p["residents"]) for p in places) == people
    assert sum(int(p["rainy_within_hour"]) for p in places) == covered
    print(
        "Verified 252,263 walks, all changed connections and sampled rainy hospital times"
    )


if __name__ == "__main__":
    if len(sys.argv) == 2 and Path(sys.argv[1]).is_dir():
        verify(Path(sys.argv[1]).resolve())
    else:
        unittest.main()
