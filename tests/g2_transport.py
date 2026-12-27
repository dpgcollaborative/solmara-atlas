"""Compare G2 household routing with independent joins to regional endpoints."""

import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from osgeo import ogr
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from national_transport import Router as RegionalRouter  # noqa: E402
from g2_transport import Router  # noqa: E402

FIELD = ROOT / "data/field/solmara.gpkg"
PACKAGE = (
    Path(sys.argv.pop(1))
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
    else ROOT / "data/reference/solmara.gpkg"
)
HOSPITALS = ["HF-001", "HF-002", "HF-003", "HF-004", "HF-008"]
UTM = Transformer.from_crs(4326, 32744, always_xy=True).transform


class Original(unittest.TestCase):
    def test_without_layer(self):
        old, effective = RegionalRouter(FIELD), Router(FIELD)
        self.assertEqual(effective.edges, old.edges)
        self.assertEqual(effective.stops, old.stops)
        self.assertEqual(
            effective.route("HH-0000002", "HF-002"), old.route("HH-0000002", "HF-002")
        )


class Households(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original, cls.router = RegionalRouter(PACKAGE), Router(PACKAGE)
        with ogr.Open(str(PACKAGE)) as db:
            cls.homes = {
                r["id"]: r.items() | {"xy": r.geometry().GetPoints()}
                for r in db.GetLayerByName("home_access")
            }

    def test_private_joins_and_original_edges(self):
        self.assertEqual(set(self.homes), {f"HH-{n:07}" for n in (2, 4, 5, 8, 9)})
        graph, _ = self.router._graph("mixed", "dry", ())
        used = {leg for items in graph.values() for _, leg, _ in items}
        for key, edge in self.original.edges.items():
            self.assertEqual(self.router.edges[key], edge)
            if edge["kind"] == "approach" and edge["name"] in self.homes:
                self.assertNotIn(key, used)
                self.assertNotIn(
                    edge["name"], self.router.targets(HOSPITALS, closed=[key])
                )
        for key, row in self.homes.items():
            edge = self.original.edges[row["edge_id"]]
            self.assertNotEqual(self.router._node(key), self.original._node(key))
            self.assertEqual(len(graph[self.router._node(key)]), 1)
            node, leg, _ = graph[self.router._node(key)][0]
            self.assertEqual(self.router.edges[leg]["name"], key)
            if row["fraction"] in (0, 1):
                self.assertEqual(
                    node, edge["to_node" if row["fraction"] else "from_node"]
                )
            else:
                self.assertNotIn(row["edge_id"], used)
                self.assertNotIn(
                    key, self.router.targets(HOSPITALS, closed=[row["edge_id"]])
                )
            self.assertNotIn(key, self.router.targets(HOSPITALS, closed=[leg]))

    def test_bad_contact_fails_before_routing(self):
        row = self.homes["HH-0000002"]
        with self.assertRaisesRegex(ValueError, "Approach misses"):
            self.router._join(row["edge_id"], [(row | {"fraction": 0.0}, row["xy"])])

    def test_installed_route_interfaces(self):
        expected = self.router.route("HH-0000008", "HF-002", season="rainy")
        self.assertAlmostEqual(expected["minutes"], 22.73013, places=5)
        for script in ("national_transport.py", "g2_transport.py"):
            with self.subTest(script=script):
                output = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        script,
                        PACKAGE.name,
                        "HH-0000008",
                        "HF-002",
                        "--season",
                        "rainy",
                    ],
                    cwd=PACKAGE.parent,
                    check=True,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(output.stderr, "")
                trip = json.loads(output.stdout)
                self.assertEqual(trip["minutes"], expected["minutes"])
                self.assertEqual(trip, expected)
        imported = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "from national_transport import Router; print(Router('"
                + PACKAGE.name
                + "').route('HH-0000008','HF-002',season='rainy')['minutes'])",
            ],
            cwd=PACKAGE.parent,
            check=True,
            text=True,
            capture_output=True,
        )
        self.assertEqual(float(imported.stdout), expected["minutes"])

    def test_portable_cli(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as folder:
            for name in ("g2_transport.py", "national_transport.py"):
                shutil.copyfile(ROOT / "scripts" / name, Path(folder) / name)
            home, hospital = "HH-0000008", "HF-002"
            run = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "g2_transport.py",
                    str(PACKAGE.resolve()),
                    home,
                    hospital,
                    "--season",
                    "rainy",
                ],
                cwd=folder,
                capture_output=True,
                check=True,
                text=True,
            )
            self.assertEqual(run.stderr, "")
            self.assertEqual(
                json.loads(run.stdout),
                self.router.route(home, hospital, season="rainy"),
            )

    def test_routes_both_directions(self):
        for season, speed in [("dry", 3), ("rainy", 2)]:
            for mode in ("mixed", "drive", "walk"):
                labels, _ = self.original._search(HOSPITALS, mode, season, ())
                result = self.router.targets(HOSPITALS, mode, season)
                for key, row in self.homes.items():
                    edge = self.original.edges[row["edge_id"]]
                    f = row["fraction"]
                    options = []
                    for endpoint, part in (("from_node", f), ("to_node", 1 - f)):
                        if edge[endpoint] in labels:
                            t, d, w, site = labels[edge[endpoint]]
                            options.append(
                                (
                                    t
                                    + part * edge[f"{season}_{mode}_min"]
                                    + row["length_m"] * 0.06 / speed,
                                    d + part * edge["length_m"] + row["length_m"],
                                    w,
                                    site,
                                )
                            )
                    if not options:
                        self.assertNotIn(key, result)
                        continue
                    t, d, w, site = min(options)
                    self.assertAlmostEqual(result[key][0], t)
                    self.assertAlmostEqual(result[key][1], d)
                    self.assertEqual(result[key][2:], (w, site))
                    for start, end in ((key, site), (site, key)):
                        trip = self.router.route(start, end, mode, season)
                        self.assertAlmostEqual(trip["minutes"], t)
                        steps = trip["steps"]
                        leg = steps[0] if start == key else steps[-1]
                        self.assertEqual((leg["mode"], leg["name"]), ("walk", key))
                        self.assertAlmostEqual(
                            leg["minutes"], row["length_m"] * 0.06 / speed
                        )
                        points = (
                            leg["coordinates"]
                            if start == key
                            else leg["coordinates"][::-1]
                        )
                        for point, xy in zip(points, row["xy"], strict=True):
                            self.assertLess(math.dist(UTM(*point), xy[:2]), 0.001)
                        for a, b in zip(steps, steps[1:]):
                            self.assertEqual(a["coordinates"][-1], b["coordinates"][0])

    def test_other_stops_and_closures(self):
        for closed in ((), ("FR-01", "FR-02"), (next(iter(self.router.crossings)),)):
            expected = self.original.targets(HOSPITALS, season="rainy", closed=closed)
            observed = self.router.targets(HOSPITALS, season="rainy", closed=closed)
            self.assertEqual(
                expected.keys() - self.homes.keys(), observed.keys() - self.homes.keys()
            )
            for key in expected.keys() - self.homes.keys():
                self.assertAlmostEqual(expected[key][0], observed[key][0])
                self.assertAlmostEqual(expected[key][1], observed[key][1])
                self.assertEqual(expected[key][2:], observed[key][2:])
        with self.assertRaisesRegex(ValueError, "Unknown closure"):
            self.router.targets(HOSPITALS, closed=["invalid-host"])


if __name__ == "__main__":
    unittest.main()
