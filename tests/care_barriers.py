"""Audit the channel-step screen, including the published national comparison."""

import csv
import hashlib
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import shapely as geo
from osgeo import ogr
from scipy.sparse.csgraph import dijkstra

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import care_barriers as audit  # noqa: E402

STUDY = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else ROOT / "data/studies/barriers"


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


class Model(unittest.TestCase):
    def test_strict_limit_and_distance_to_entire_step(self):
        step = geo.LineString([(0, 0), (100, 0)])
        sites = {"B": geo.Point(0, 200), "A": geo.Point(100, 200)}
        self.assertEqual(audit.nearest(step, sites), ("A", 200, 0))
        key, distance, flag = audit.nearest(step, {"A": geo.Point(50, 201)})
        self.assertEqual((key, flag), ("A", 1))
        self.assertAlmostEqual(distance, 201)

    def test_incoming_slope_and_bidirectional_closure(self):
        height = np.array([[10, 0, 0, 0]], dtype=float)
        speeds = np.array([[1003000, 1003000, 0, 1003000]])
        labels, links = audit.graph(height, speeds)
        self.assertAlmostEqual(links[0, 1], 2 * np.exp(0.35))
        self.assertAlmostEqual(links[1, 0], 2)
        self.assertTrue(np.isinf(dijkstra(links, indices=0)[2]))
        audit.close(links, labels, [((0, 0), (0, 1))])
        self.assertTrue(np.isinf(dijkstra(links, indices=0)[1]))
        self.assertTrue(np.isinf(dijkstra(links, indices=1)[0]))

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            audit.build(ROOT)

    def test_reject_shifted_residents_even_if_totals_match(self):
        data = {
            k: dict(
                accessmod_minutes="1",
                accessmod_status="reachable",
                homes_within_hour="10",
                unreachable="0",
                unknown="0",
            )
            for k in ("a", "b")
        }
        with self.assertRaisesRegex(ValueError, "a"):
            audit.verify(data, ["a", "b"], [1, 1], [9, 11], [0, 0])


class Published(unittest.TestCase):
    def test_intersections_and_distances(self):
        data = rows(STUDY / "steps.csv")
        self.assertEqual(len(data), 458)
        self.assertEqual(len({r["step_id"] for r in data}), 458)
        self.assertEqual(sum(int(r["flagged"]) for r in data), 88)
        with ogr.Open(str(audit.care.NATIONAL / "national.gpkg"), 0) as db:
            water = geo.STRtree([g for _, g in audit.care.shapes(db, "water_reaches")])
            points = {r["id"]: p for r, p in audit.care.shapes(db, "net_crossings")}
        pairs = set()
        for row in data:
            a = float(row["x1"]), float(row["y1"])
            b = float(row["x2"]), float(row["y2"])
            pairs.add(frozenset((a, b)))
            line = geo.LineString((a, b))
            self.assertIn(round(line.length, 3), (100, 141.421))
            self.assertGreater(len(water.query(line, predicate="intersects")), 0)
            d = line.distance(points[row["crossing_id"]])
            self.assertAlmostEqual(d, float(row["distance_m"]), places=5)
            self.assertAlmostEqual(d, min(geo.distance(line, list(points.values()))))
            self.assertEqual(int(row["flagged"]), int(d > 200))
        self.assertEqual(len(pairs), 458)

    def test_places_and_scenarios(self):
        data = rows(STUDY / "places.csv")
        self.assertEqual(len(data), 415)
        official = rows(ROOT / "data/studies/care/places.csv")
        expected = {
            r["place_id"]: int(r["homes_within_hour"])
            for r in official
            if (r["layout"], r["scenario"]) == ("named", "rainy_drive")
        }
        self.assertEqual({r["place_id"]: int(r["reference"]) for r in data}, expected)
        for r in data:
            self.assertGreaterEqual(int(r["loss"]), 0)
            self.assertEqual(int(r["reference"]), int(r["screened"]) + int(r["loss"]))
        self.assertEqual(sum(int(r["loss"]) for r in data), 8203)
        info = json.loads((STUDY / "audit.json").read_text())
        self.assertEqual(info["step_count"], 458)
        self.assertEqual(info["flagged_count"], 88)
        self.assertEqual(len(info["input_sha256"]), 6)
        for name, digest in info["input_sha256"].items():
            self.assertEqual(
                hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest
            )
        for layout, screened in (
            ("named", [806047, 522804, 322173, 258198]),
            ("max_60", [1089238, 848860, 449081, 358395]),
        ):
            for scenario, total in zip(audit.care.SCENARIOS, screened):
                item = info["scenarios"][layout][scenario]
                reference = sum(
                    int(r["homes_within_hour"])
                    for r in official
                    if (r["layout"], r["scenario"]) == (layout, scenario)
                )
                self.assertEqual(item["reference"], reference)
                self.assertEqual(item["screened"], total)
                self.assertEqual(item["unreachable_screened"], 18594)


if __name__ == "__main__":
    unittest.main()
