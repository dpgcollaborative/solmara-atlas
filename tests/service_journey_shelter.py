"""Exercise-site inventory and geometry checks against sealed H3 and M2."""

from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import sys
import unittest

from shapely import LineString, Point

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data/reference"
M2 = ROOT / "data/mobility-national"
sys.path.insert(0, str(ROOT / "scripts"))
from address_build import geom  # noqa: E402
import mobility_n_data  # noqa: E402
import service_journey_shelter as exercise  # noqa: E402


class Shelters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads(
            json.dumps(exercise.shelters(REFERENCE, M2), allow_nan=False)
        )

    def test_distinct_hypothetical_sites_and_pads(self):
        self.assertEqual(len(self.rows), 9)
        self.assertEqual(len({r["place_id"] for r in self.rows}), 9)
        self.assertEqual(sum(r["initial"] for r in self.rows), 58)
        self.assertEqual(sum(r["recovery"] for r in self.rows), 31)
        for row in self.rows:
            self.assertEqual(row["site_id"], "SITE-" + row["place_id"])
            self.assertEqual(row["id"], "shelter:" + row["site_id"])
            self.assertEqual(
                (row["category"], row["kind"], row["source"]),
                ("shelter", "temporary", "H3"),
            )
            self.assertTrue(row["name"] and row["label"] and row["note"])
            for key in (
                "door_id",
                "address_id",
                "building_id",
                "days",
                "opens",
                "closes",
            ):
                self.assertEqual(row[key], "")
        orvan = next(r for r in self.rows if r["place_id"] == "ST-0904")
        self.assertEqual((orvan["initial"], orvan["recovery"]), (3, 2))

    def test_public_partial_link_then_exact_h3_path(self):
        uri = (REFERENCE / "addresses/housing.gpkg").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            paths = dict(db.execute("SELECT place_id, geom FROM shelter_paths"))
        for r in self.rows:
            key = r["place_id"]
            local = mobility_n_data.load(M2, key)
            edge = local["edges"][r["edge"]]
            self.assertIn(edge[2], ("lane", "path"))
            self.assertEqual(edge[-1], 0)
            self.assertNotIn(r["edge"], local["bridge_links"])
            link = LineString([local["nodes"][n][:2] for n in edge[:2]])
            approach = r["approach"]
            self.assertIn(r["node"], edge[:2])
            self.assertEqual(approach[0], local["nodes"][r["node"]][:2])
            path = geom(paths[key])
            self.assertEqual(approach[2:], [list(p) for p in path.coords])
            start = Point(path.coords[0])
            projection = link.interpolate(link.project(start))
            self.assertLess(projection.distance(Point(approach[1])), 1e-8)
            self.assertLessEqual(math.dist(*approach[:2]), link.length / 2 + 1e-8)
            self.assertLessEqual(r["join_gap_m"], 0.05)
            self.assertAlmostEqual(r["join_gap_m"], start.distance(projection))
            self.assertAlmostEqual(r["approach_m"], LineString(approach).length)

    def test_no_substitute_for_missing_public_link(self):
        for kind, phase, bridges in [
            ("gate", 0, []),
            ("stairs", 0, []),
            ("bridge", 0, []),
            ("lane", 0, [0]),
            ("lane", 1, []),
            ("path", 2, []),
            ("path", 0, []),
        ]:
            graph = dict(
                key="example",
                nodes=[[0, 0], [10, 0]],
                edges=[[0, 1, kind, "ref", phase]],
                bridge_links=bridges,
            )
            y = 0.051 if kind == "path" and phase == 0 else 0
            with (
                self.subTest(kind=kind, phase=phase, bridges=bridges),
                self.assertRaisesRegex(ValueError, "example"),
            ):
                exercise._join(graph, [[8, y], [8, 15]])


if __name__ == "__main__":
    unittest.main()
