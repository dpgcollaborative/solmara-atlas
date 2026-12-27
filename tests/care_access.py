"""Small tests and independent checks of a completed AccessMod study."""

import csv
import hashlib
import json
import sqlite3
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import care_access as care  # noqa: E402

STUDY = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else ROOT / "data/studies/care"


def graph(z, speed):
    """Reconstruct incoming cell costs independently of GRASS and AccessMod."""
    valid = speed > 0
    labels = np.full(speed.shape, -1, np.int32)
    labels[valid] = np.arange(valid.sum())
    heights = z[valid].astype(float)
    codes = speed[valid]
    walk = codes < 2_000_000
    pace = 60 / (codes % 1_000_000)  # minutes/metre
    edges, weights = [], []
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if not (dr or dc):
                continue
            other = np.roll(labels, (dr, dc), axis=(0, 1))
            pairs = valid & (other >= 0)
            a, b = labels[pairs], other[pairs]
            length = 100 * np.hypot(dr, dc)
            # The search moves away from hospitals. The patient goes b to a.
            grade = (heights[a] - heights[b]) / length
            factor = np.exp(3.5 * (abs(grade + 0.05) - 0.05))
            cost = pace[a] * np.where(walk[a], factor, 1)
            cost += pace[b] * np.where(walk[b], factor, 1)
            edges.append((a, b))
            weights.append(cost * length / 2)
    n = len(heights)
    return labels, csr_matrix((np.concatenate(weights), np.hstack(edges)), shape=(n, n))


class Model(unittest.TestCase):
    def test_barriers_do_not_sever_the_mapped_network(self):
        grid = care.Grid(care.NATIONAL)
        rasters = {}
        grid.save = lambda path, array: rasters.update({path.stem: array})
        with care.ogr.Open(str(care.NATIONAL / "national.gpkg"), 0) as db:
            valid = care.surfaces(grid, db, care.NATIONAL, Path("."))
            edges = list(care.shapes(db, "net_edges"))
        for season in ("dry", "rainy"):
            roads = grid.burn((1, g) for r, g in edges if r[season + "_vehicle"]) > 0
            vehicle = rasters[season + "_drive"] >= 3_000_000
            self.assertEqual(int((vehicle != roads).sum()), 0)
            self.assertFalse(np.any(rasters[season + "_walk"] >= 3_000_000))
        network = (
            grid.burn((1, g) for r, g in edges if r["dry_drive_min"] is not None) > 0
        )
        self.assertTrue(valid[network].all())
        self.assertTrue(np.all(rasters["terrain"][valid] != -9999))

    def test_mode_and_speed_in_thousandths(self):
        self.assertEqual(care.speed_code(3, False), 1003000)
        self.assertEqual(care.speed_code(1.5, False), 1001500)
        self.assertEqual(care.speed_code(50, True), 3050000)
        self.assertEqual(care.bed_capacity(100), 51100)

    def test_no_double_counting_and_second_choice(self):
        # Rows are weighted homes, columns hospitals. Send three of the
        # first home's residents to B after A fills. No trips beyond 60.
        times = np.array([[1, 4], [2, 3], [60, 61], [np.inf, np.inf]])
        got = care.allocate(times, [7, 2, 4, 9], [4, 10])
        np.testing.assert_array_equal(got, [[4, 3], [0, 2], [0, 0], [0, 0]])
        np.testing.assert_array_equal(
            care.allocate(times, [7, 2, 4, 9], [20, 10]),
            [[7, 0], [2, 0], [4, 0], [0, 0]],
        )

    def test_bad_travel_times(self):
        with self.assertRaises(ValueError):
            care.allocate(np.array([[-1]]), [1], [1])

    def test_threshold_uses_residents_and_includes_exact_limit(self):
        counts = care.thresholds([55, 60.001, 65, np.inf], [9, 3, 5, 120])
        self.assertEqual(counts, {"55": 9, "60": 9, "65": 17})

    def test_shortest_first_can_leave_a_reachable_bed_empty(self):
        trips = np.array([[1, 2], [3, 61]])
        self.assertEqual(care.allocate(trips, [1, 1], [1, 1]).sum(), 1)
        self.assertEqual(care.maximum_served(trips, [1, 1], [1, 1]), 2)

    def test_capacity_can_shift_patients_outside_nearest_catchment(self):
        homes = [{"place_id": "P", "residents": 9}, {"place_id": "P", "residents": 4}]
        durations = np.array([[10, 30], [65, 75]])
        trips = care.allocate(durations, [9, 4], [3, 10])
        a, b = care.catchments({}, ["A", "B"], homes, durations, trips)
        self.assertEqual(
            (a["nearest_residents"], a["nearest_within_hour"], a["served"]), (13, 9, 3)
        )
        self.assertEqual(
            (b["nearest_residents"], b["nearest_within_hour"], b["served"]), (0, 0, 6)
        )


def rows(name):
    with (STUDY / name).open() as stream:
        return list(csv.DictReader(stream))


class Study(unittest.TestCase):
    def test_independent_travel_times(self):
        grid = care.Grid(care.NATIONAL)
        rasters = {}
        grid.save = lambda path, array: rasters.update({path.stem: array})
        with care.ogr.Open(str(care.NATIONAL / "national.gpkg"), 0) as db:
            valid = care.surfaces(grid, db, care.NATIONAL, Path("."))
            sites = [p for p, _ in care.inventory(db)]
            places = {r["place_id"]: p for r, p in care.shapes(db, "places")}
            homes = list(care.shapes(db, "residential_points"))
        points = sites + list(places.values()) + [p for _, p in homes]
        cells, distances = grid.locate(points, valid)
        self.assertLessEqual(max(distances), 150)
        weights = np.array([r["residents"] for r, _ in homes])
        published = rows("places.csv")
        study = json.loads((STUDY / "summary.json").read_text())["results"]
        capacity = np.array([480, 180, 75, 75, 75] + [50] * 9) * 511
        for scenario in care.SCENARIOS:
            labels, links = graph(rasters["terrain"], rasters[scenario])
            idx = labels[cells]
            arrivals = dijkstra(links, indices=idx[:14])[:, idx[14:]].T
            for layout, n in (("named", 5), ("max_60", 14)):
                expected = arrivals[:, :n].min(axis=1)
                records = {
                    r["place_id"]: r
                    for r in published
                    if r["scenario"] == scenario and r["layout"] == layout
                }
                observed = [
                    float(records[key]["accessmod_minutes"] or "inf") for key in places
                ]
                np.testing.assert_allclose(observed, expected[:415], atol=1e-5, rtol=0)
                self.assertEqual(
                    int(weights[expected[415:] <= 60].sum()),
                    sum(int(r["homes_within_hour"]) for r in records.values()),
                )
                self.assertEqual(int(weights[np.isinf(expected[415:])].sum()), 18594)
                # Enumerate every hospital subset rather than running max flow.
                # Either serve residents outside this subset or use a slot inside.
                bits = 2 ** np.arange(n)
                subsets = np.arange(2**n)[:, None]
                limits = ((subsets & bits) > 0) @ capacity[:n]
                options = (arrivals[415:, :n] <= 60) @ bits
                groups, index = np.unique(options, return_inverse=True)
                population = np.bincount(index.ravel(), weights)
                outside = ((groups & ~subsets) != 0) @ population
                self.assertEqual(
                    int((limits + outside).min()),
                    study[layout][scenario]["maximum_served"],
                )

    def test_published_results(self):
        summary = json.loads((STUDY / "summary.json").read_text())
        self.assertEqual(summary["edition"], "2026.6")
        self.assertIn("r.walk.accessmod", summary["engine"])
        for name, digest in summary["input_sha256"].items():
            self.assertEqual(
                hashlib.sha256((care.NATIONAL / name).read_bytes()).hexdigest(), digest
            )
        self.assertAlmostEqual(
            summary["runtime"]["uphill_check_seconds"], 120 * np.exp(0.35), places=3
        )
        places = rows("places.csv")
        hospitals = rows("hospitals.csv")
        catchments = rows("catchments.csv")
        db = sqlite3.connect(
            f"file:{ROOT}/data/national/national.gpkg?mode=ro", uri=True
        )
        weights = dict(db.execute("SELECT place_id, residents FROM places"))
        named = {
            r[0]
            for r in db.execute("SELECT id FROM services WHERE kind LIKE '%hospital'")
        }
        extra = {
            r[0] for r in db.execute("SELECT id FROM hospital_candidates WHERE max_60")
        }
        groups = {(r["layout"], r["scenario"]) for r in places}
        self.assertEqual(len(groups), 8)
        self.assertEqual(len(places), 8 * 415)
        self.assertEqual(len(hospitals), 4 * (5 + 14))
        for layout, scenario in sorted(groups):
            expected = named if layout == "named" else named | extra
            sites = [
                r
                for r in hospitals
                if (r["layout"], r["scenario"]) == (layout, scenario)
            ]
            data = [
                r for r in places if (r["layout"], r["scenario"]) == (layout, scenario)
            ]
            flows = [
                r
                for r in catchments
                if (r["layout"], r["scenario"]) == (layout, scenario)
            ]
            self.assertEqual(
                len(flows), len({(r["place_id"], r["site_id"]) for r in flows})
            )
            for f in flows:
                self.assertIn(f["place_id"], weights)
                self.assertIn(f["site_id"], expected)
                self.assertGreaterEqual(
                    int(f["nearest_residents"]), int(f["nearest_within_hour"])
                )
            self.assertEqual({r["site_id"] for r in sites}, expected)
            self.assertEqual(
                {r["place_id"]: int(r["residents"]) for r in data}, weights
            )
            for h in sites:
                for k in ("served", "nearest_within_hour"):
                    self.assertEqual(
                        sum(int(f[k]) for f in flows if f["site_id"] == h["site_id"]),
                        int(h[k]),
                    )
                self.assertLessEqual(int(h["served"]), int(h["capacity"]))
                self.assertEqual(
                    h["status"], "named" if h["site_id"] in named else "hypothetical"
                )
            self.assertEqual(
                sum(int(h["served"]) for h in sites),
                sum(int(r["served"]) for r in data),
            )
            metrics = summary["results"][layout][scenario]
            self.assertLessEqual(metrics["served"], metrics["maximum_served"])
            self.assertLessEqual(
                metrics["maximum_served"], metrics["homes_within_hour"]
            )
            self.assertLessEqual(
                metrics["maximum_served"], sum(int(s["capacity"]) for s in sites)
            )
            self.assertEqual(
                metrics["maximum_served"] - metrics["served"], metrics["allocation_gap"]
            )
            self.assertEqual(
                metrics["allocation_gap"],
                48566 if (layout, scenario) == ("max_60", "rainy_drive") else 0,
            )
            for key in (
                "served",
                "unmet",
                "beyond_hour",
                "unreachable",
                "unknown",
                "homes_within_hour",
            ):
                self.assertEqual(metrics[key], sum(int(r[key]) for r in data))
            self.assertEqual(
                sum(int(h["nearest_within_hour"]) for h in sites),
                metrics["homes_within_hour"],
            )
            for r in data:
                origin = [f for f in flows if f["place_id"] == r["place_id"]]
                self.assertEqual(
                    sum(int(f["served"]) for f in origin), int(r["served"])
                )
                self.assertEqual(
                    sum(int(f["nearest_residents"]) for f in origin),
                    int(r["homes_within_hour"]) + int(r["beyond_hour"]),
                )
                self.assertEqual(
                    int(r["served"]) + int(r["unmet"]), int(r["homes_within_hour"])
                )
                self.assertEqual(
                    sum(
                        int(r[k])
                        for k in (
                            "homes_within_hour",
                            "beyond_hour",
                            "unreachable",
                            "unknown",
                        )
                    ),
                    int(r["residents"]),
                )
                for model in ("graph", "accessmod"):
                    if r[f"{model}_status"] == "reachable":
                        self.assertGreaterEqual(float(r[f"{model}_minutes"]), 0)
                        self.assertIn(r[f"{model}_site"], expected)
                    else:
                        self.assertIn(r[f"{model}_status"], ("unknown", "unreachable"))
                        self.assertEqual(r[f"{model}_minutes"], "")
                        self.assertEqual(r[f"{model}_site"], "")
            if layout == "max_60" and scenario.endswith("drive"):
                reference = dict(
                    db.execute(
                        "SELECT place_id,minutes FROM planning_access WHERE plan='max_60' AND scenario=?",
                        (scenario,),
                    )
                )
            elif layout == "named" and scenario.endswith("walk"):
                reference = dict(
                    db.execute(
                        "SELECT place_id,minutes FROM service_access WHERE category='hospital' AND scenario=?",
                        (scenario,),
                    )
                )
            else:
                continue
            for r in data:
                if reference[r["place_id"]] is None:
                    self.assertEqual(r["graph_status"], "unreachable")
                else:
                    self.assertAlmostEqual(
                        float(r["graph_minutes"]), reference[r["place_id"]], places=4
                    )
        db.close()


if __name__ == "__main__":
    unittest.main()
