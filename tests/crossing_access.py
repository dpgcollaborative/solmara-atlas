"""Compare every one-at-a-time failure with an independent NetworkX graph."""

from pathlib import Path
import csv
import json
from tempfile import TemporaryDirectory
import io
import subprocess
import sys
import unittest

import networkx as nx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import national_catalog as nc  # noqa: E402
import crossing_access as ca  # noqa: E402


class Crossings(unittest.TestCase):
    def test_isolation_is_not_delay(self):
        rows = [("a", 70, 65.0), ("b", 50, 60.0), ("c", 30, None), ("d", 100, 4)]
        m = ca.effects(rows, {"b": 60.1, "d": 4.0})
        self.assertEqual(m["newly_cut_off"], 70)
        self.assertEqual(m["delayed"], 50)
        self.assertEqual(m["lost_within_hour"], 50)
        with self.assertRaisesRegex(ValueError, "improved"):
            ca.effects(rows, {"d": 3.9})

    def test_all_hospital_disruptions(self):
        self.check_plan("named", 5)
        self.check_plan("min_time", 14)
        self.check_plan("max_60", 14)

    def check_plan(self, plan, nsites):
        with nc.read(PACK) as db:
            scope = {
                r[0]: r[1] for r in db.execute("SELECT id,node_id FROM net_crossings")
            }
            edges = db.execute("""SELECT from_node,to_node,id,ferry_id,dry_mixed_min,rainy_mixed_min
                                  FROM net_edges""").fetchall()
            scope.update({f: None for _, _, _, f, _, _ in edges if f})
            sources = [
                r[0]
                for r in db.execute("""SELECT node_id FROM net_stops
                       WHERE id IN (SELECT id FROM services WHERE kind IN ('referral-hospital','district-hospital'))""")
            ]
            if plan != "named":
                # Read destinations from the precomputed assignments, independently
                # of the candidate flags used by the experiment.
                sources = [
                    r[0]
                    for r in db.execute(
                        """SELECT DISTINCT node_id
                   FROM net_stops WHERE id IN (SELECT destination FROM planning_access
                   WHERE plan=?)""",
                        (plan,),
                    )
                ]
            places = db.execute("""SELECT s.node_id, p.residents
                       FROM places p JOIN net_stops s ON p.place_id=s.id""").fetchall()
        self.assertEqual((len(places), len(sources), len(scope)), (415, nsites, 175))
        for index, season in enumerate(("dry", "rainy")):
            samples = list(ca.screen(PACK, season, plan))
            self.assertEqual({r["asset"] for r in samples}, set(scope))
            self.assertEqual(len(samples), len(scope))
            # Compute the baseline at full precision. Rounded times on
            # the display layer can turn unchanged trips into false delays.
            for row in [{"asset": ""}, *samples]:
                asset = row["asset"]
                graph = nx.MultiGraph()
                graph.add_nodes_from(sources)
                for a, b, key, ferry, *cost in edges:
                    if (
                        scope.get(asset) not in (a, b)
                        and ferry != asset
                        and cost[index] is not None
                    ):
                        graph.add_edge(a, b, key, weight=cost[index])
                dist = nx.multi_source_dijkstra_path_length(
                    graph, sources, weight="weight"
                )
                if not asset:
                    baseline = dist
                    continue
                checks = [(n, baseline[p], dist.get(p)) for p, n in places]
                self.assertEqual(
                    row["newly_cut_off"], sum(n for n, _, d in checks if d is None)
                )
                self.assertEqual(
                    row["delayed"],
                    sum(n for n, t, d in checks if d is not None and d > t + 1e-6),
                )
                self.assertEqual(
                    row["lost_within_hour"],
                    sum(n for n, t, d in checks if t <= 60 and (d is None or d > 60)),
                )
            if season == "dry" and plan == "named":
                self.assertEqual(
                    next(
                        r for r in samples if r["asset"] == "TC-TN--44476558_-7200000"
                    )["delayed"],
                    36252,
                )

    def test_cli(self):
        call = [
            sys.executable,
            "-B",
            str(ROOT / "scripts/crossing_access.py"),
            str(PACK),
        ]
        with TemporaryDirectory() as d:
            view = Path(d) / "Crossings.html"
            result = subprocess.run(
                [*call, "--view", str(view)], check=True, capture_output=True, text=True
            )
            page = view.read_text()
        self.assertEqual(result.stderr, "")

        # GDAL's WebP encoder can vary by platform. Check that the mapped
        # features, numeric results, template and controls are reproducible.
        def without_webp(html):
            before, href, after = html.partition('href="data:image/webp;base64,')
            self.assertTrue(href)
            image, rest = after.split('"', 1)
            self.assertGreater(len(image), 10000)
            return before + rest

        self.assertEqual(
            without_webp(page),
            without_webp((ROOT / "examples/Crossings.html").read_text()),
        )
        data = json.loads(
            page.split('<script id="atlas" type="application/json">')[1].split(
                "</script>"
            )[0]
        )
        self.assertEqual(len(data["assets"]), 175)
        self.assertEqual(len(data["places"]), 415)
        self.assertEqual(len(data["runs"]), 6)
        for key, block in data["runs"].items():
            self.assertEqual(block.keys(), data["assets"].keys())
            for effect in block.values():
                counts = [0, 0]
                seen = set()
                for place, delay in effect["points"]:
                    self.assertNotIn(place, seen)
                    seen.add(place)
                    counts[int(delay is not None)] += data["places"][place]["n"]
                self.assertEqual(counts, [effect["cut"], effect["delay"]])
        self.assertEqual(
            result.stdout, (ROOT / "examples/crossing-access.csv").read_text()
        )
        rows = list(csv.DictReader(io.StringIO(result.stdout)))
        self.assertEqual(len(rows), 1050)
        self.assertEqual({r["plan"] for r in rows}, {"named", "min_time", "max_60"})
        self.assertEqual({r["release"] for r in rows}, {"2026.6"})
        self.assertEqual(
            {r["newly_cut_off"] for r in rows if r["asset"] == "FR-02"}, {"10218"}
        )


if __name__ == "__main__":
    PACK = (
        Path(sys.argv.pop(1))
        if len(sys.argv) > 1 and sys.argv[1].endswith(".gpkg")
        else ROOT / "data/national/national.gpkg"
    )
    unittest.main()
