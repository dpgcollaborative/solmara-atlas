"""Reproduce the installed 130 mm storm, then test the climate sensitivities."""

from collections import Counter
import csv
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

import networkx as nx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import climate_event as ce  # noqa: E402

CURRENT = ROOT / "data/current/solmara.gpkg"
CASES = [("", 0, 130), ("_p07", 7, 139.1), ("_p14", 14, 148.2), ("_p28", 28, 166.4)]


class Rules(unittest.TestCase):
    def test_require_complete_pairs_and_keep_policies_separate(self):
        rows = [
            dict(crossing_id=k, scenario=soil, flag=f)
            for k, soil, f in [
                ("A", "drained", "all"),
                ("A", "cyclone", "all"),
                ("B", "drained", "central"),
                ("B", "cyclone", "all"),
                ("C", "drained", "none"),
                ("C", "cyclone", "upper"),
            ]
        ]
        self.assertEqual(
            ce.inspections(rows), {"combined": ["A"], "expanded": ["A", "B"]}
        )
        for bad in (rows[:-1], [*rows, rows[1]], [*rows[:-1], dict(rows[-1], flag="")]):
            with self.assertRaisesRegex(ValueError, "crossing"):
                ce.inspections(bad)


class Experiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name) / "storms"
        cls.report = ce.build(cls.folder.parent)
        cls.db = sqlite3.connect(CURRENT.as_uri() + "?mode=ro", uri=True)
        cls.addClassCleanup(cls.db.close)
        cls.db.row_factory = sqlite3.Row
        cls.data = {}
        for name in ("crossings", "places", "hospital", "events"):
            groups = {}
            with (cls.folder / f"{name}.csv").open(newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    key = row.get("place_id", row.get("crossing_id", "event"))
                    group = groups.setdefault(row["scenario"], {})
                    if key in group:
                        raise AssertionError(f"Duplicate {key} in {name}")
                    group[key] = row
            cls.data[name] = groups

    def test_water_balance_and_identical_rainfall_for_both_soils(self):
        self.assertEqual(
            json.loads((self.folder / "summary.json").read_text()), self.report
        )
        self.assertEqual(self.report["active_cells"], 762649)
        for table in self.data.values():
            self.assertEqual(len(table), 8)
        events = self.report["events"]
        audit = json.loads((ROOT / "data/studies/runoff/audit.json").read_text())
        for name in ("cyclone", "drained"):
            for field in ("rain_m3", "outflow_m3", "coefficient"):
                self.assertEqual(events[name][field], audit["events"][name][field])
        for suffix, pct, mean in CASES:
            c, b = events["cyclone" + suffix], events["drained" + suffix]
            self.assertEqual(c["rain_m3"], b["rain_m3"])
            self.assertGreater(c["outflow_m3"], b["outflow_m3"])
            for origin, soil in [("cyclone", "C"), ("drained", "B")]:
                name = origin + suffix
                row = events[name]
                self.assertEqual(row["soil"], soil)
                self.assertEqual(row["increase_pct"], pct)
                self.assertEqual(row["mean_rain_mm"], mean)
                self.assertEqual(
                    float(self.data["events"][name]["event"]["outflow_m3"]),
                    row["outflow_m3"],
                )
                self.assertAlmostEqual(row["rain_m3"], 762649 * 10 * mean, delta=1)
                self.assertAlmostEqual(
                    row["rain_m3"], row["loss_m3"] + row["excess_m3"], delta=0.02
                )
                self.assertAlmostEqual(row["excess_m3"], row["outflow_m3"], delta=1)
                if pct:
                    self.assertGreater(
                        row["coefficient"], events[origin]["coefficient"]
                    )

    def test_unchanged_current_baselines_including_hospital_destinations(self):
        for name, table, column, filters in [
            ("crossings", "storm_crossings", "crossing_id", "scenario != 'rainy'"),
            ("places", "storm_places", "place_id", "scenario != 'rainy'"),
            (
                "hospital",
                "operational_access",
                "place_id",
                "category='hospital' AND scenario IN ('combined','expanded')",
            ),
        ]:
            source = list(self.db.execute(f"SELECT * FROM {table} WHERE {filters}"))
            self.assertEqual(len(source), 342 if name == "crossings" else 830)
            for row in source:
                actual = self.data[name][row["scenario"]][row[column]]
                for field in set(row.keys()) - {"fid", "geom", "id", "category"}:
                    if isinstance(row[field], float):
                        self.assertAlmostEqual(
                            float(actual[field]), row[field], places=7
                        )
                    else:
                        self.assertEqual(
                            actual[field], "" if row[field] is None else str(row[field])
                        )

    def test_each_crossing_and_place_scales_against_its_own_baseline(self):
        ranks = ["none", "upper", "central", "all"]
        for base in ("cyclone", "drained"):
            previous = base
            for suffix, pct, _ in CASES:
                name = base + suffix
                for layer, count in (("places", 415), ("crossings", 171)):
                    items = self.data[layer][name]
                    self.assertEqual(len(items), count)
                    for key, r in items.items():
                        self.assertTrue(
                            77 < float(r["lon"]) < 82 and -12 < float(r["lat"]) < -9
                        )
                        before = self.data[layer][previous][key]
                        if layer == "places":
                            rain = float(self.data[layer][base][key]["rain_mm"])
                            self.assertAlmostEqual(
                                float(r["rain_mm"]), rain * (1 + pct / 100), delta=0.012
                            )
                            self.assertGreaterEqual(
                                float(r["excess_mm"]), float(before["excess_mm"])
                            )
                        else:
                            self.assertGreaterEqual(
                                ranks.index(r["flag"]), ranks.index(before["flag"])
                            )
                            self.assertGreaterEqual(
                                float(r["runoff_m3"]), float(before["runoff_m3"])
                            )
                counts = Counter(r["flag"] for r in items.values())
                for flag in ranks:
                    self.assertEqual(
                        self.report["events"][name]["flags_" + flag], counts[flag]
                    )
                previous = name

    def test_ferries_and_storm_screen_are_distinct_decisions(self):
        for suffix, pct, _ in CASES:
            drained, cyclone = [
                {
                    k
                    for k, r in self.data["crossings"][s + suffix].items()
                    if r["flag"] == "all"
                }
                for s in ("drained", "cyclone")
            ]
            for policy, keys in [
                ("combined", drained & cyclone),
                ("expanded", cyclone),
            ]:
                case = policy + suffix
                summary = self.report["hospital"][case]
                self.assertEqual(summary["paused"], sorted(keys | {"FR-01", "FR-02"}))
                self.assertEqual(summary["crossings"], len(keys))
                rows = self.data["hospital"][case]
                self.assertEqual(len(rows), 415)
                for key, row in rows.items():
                    base = self.data["hospital"][policy][key]
                    self.assertEqual(row["policy"], policy)
                    self.assertEqual(int(row["increase_pct"]), pct)
                    self.assertEqual(
                        int(row["newly_unreachable"]),
                        int(bool(base["minutes"]) and not row["minutes"]),
                    )
                    if row["minutes"]:
                        self.assertGreaterEqual(
                            float(row["minutes"]), float(base["minutes"]) - 1e-6
                        )
                newly = sum(
                    int(r["residents"]) * int(r["newly_unreachable"])
                    for r in rows.values()
                )
                self.assertEqual(
                    newly,
                    summary["unreachable"]
                    - self.report["hospital"][policy]["unreachable"],
                )
                self.assertEqual(newly, summary["newly_unreachable"])

    def test_high_stress_trips_against_independent_shortest_paths(self):
        closed = set(self.report["hospital"]["expanded_p28"]["paused"])
        stops = dict(self.db.execute("SELECT id,node_id FROM net_stops"))
        blocked = {
            n
            for key, n in self.db.execute("SELECT id,node_id FROM net_crossings")
            if key in closed
        }
        graph = nx.MultiGraph()
        graph.add_nodes_from(set(stops.values()) - blocked)
        for a, b, ferry, minutes in self.db.execute(
            "SELECT from_node,to_node,ferry_id,rainy_mixed_min FROM net_edges WHERE rainy_mixed_min IS NOT NULL"
        ):
            if a not in blocked and b not in blocked and ferry not in closed:
                graph.add_edge(a, b, weight=minutes)
        hospitals = {
            stops[k]
            for (k,) in self.db.execute(
                "SELECT id FROM services WHERE kind LIKE '%-hospital'"
            )
        }
        expected = nx.multi_source_dijkstra_path_length(graph, hospitals - blocked)
        for k, r in self.data["hospital"]["expanded_p28"].items():
            if stops[k] in expected:
                self.assertAlmostEqual(float(r["minutes"]), expected[stops[k]])
            else:
                self.assertEqual(r["minutes"], "")


if __name__ == "__main__":
    unittest.main()
