"""Check the optional hospital allocations against the national model."""

import json
import math
import subprocess
import sys
import unittest
from collections import Counter
from contextlib import closing
from pathlib import Path

import networkx as nx
import numpy as np
from osgeo import ogr
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import national_catalog as nc
import national_planning as planning
from national_transport import Router


class Objectives(unittest.TestCase):
    def test_population_threshold_and_fixed_hospitals(self):
        # A saves more resident-minutes. B puts both places inside an hour.
        # B depends on the existing site to cover place 2.
        times = {
            "B": np.array([[60, 120], [60, 120]]),
            "A": np.array([[61, 0], [61, 0]]),
            "C": np.array([[60, 120], [60, 120]]),
        }
        baseline = np.array([[100, 50], [120, 55]])
        chosen, count = planning.optimize(
            baseline, times, [2, 1], {"district": list(times)}, {"district": 1}
        )
        self.assertEqual(count, 3)
        self.assertEqual(chosen, {"min_time": ["A"], "max_60": ["B"]})
        # The second season changes the preferred coverage site.
        times["A"][1, 0] = 60
        times["B"][1, 0] = times["C"][1, 0] = 120
        chosen, _ = planning.optimize(
            baseline, times, [2, 1], {"district": list(times)}, {"district": 1}
        )
        self.assertEqual(chosen["max_60"], ["A"])

    def test_infeasible_district(self):
        with self.assertRaisesRegex(ValueError, "XS-0001"):
            planning.optimize(np.ones((2, 1)), {}, [1], {"XS-0001": []}, {"XS-0001": 1})


class Allocation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((DIRECTORY / "planning.json").read_text())
        cls.summary = cls.report["summary"]
        cls.package = DIRECTORY / "national.gpkg"
        cls.router = Router(cls.package)

    def test_inventory_and_map(self):
        with closing(nc.read(self.package)) as db:
            quotas = {
                k: (n, authored, gap)
                for k, n, authored, gap in db.execute(
                    "SELECT district_code,planned,authored,unplaced "
                    "FROM district_supply WHERE service='hospitals'"
                )
            }
            hospitals = db.execute(
                "SELECT id,settlementId,districtCode FROM services "
                "WHERE kind IN ('referral-hospital','district-hospital') ORDER BY id"
            ).fetchall()
            eligible = dict(
                db.execute("""
                SELECT DISTINCT s.id,p.district_code FROM net_stops s
                JOIN places p ON p.place_id=s.id
                JOIN availability a ON a.id=s.id
                JOIN district_supply d ON d.district_code=p.district_code
                JOIN net_edges e ON s.node_id IN (e.from_node,e.to_node)
                WHERE d.service='hospitals' AND d.unplaced>0
                AND a.supply='grid' AND a.water='piped'
                AND e.dry_vehicle=1 AND e.rainy_vehicle=1
                AND e.class IN ('main road','local road')
                AND s.id NOT IN (SELECT settlementId FROM services WHERE kind LIKE '%hospital')
            """)
            )
        self.assertEqual(len(hospitals), 5)
        self.assertEqual(self.summary["named"]["sites"], [h[0] for h in hospitals])
        self.assertEqual(len(eligible), 31)
        self.assertEqual(set(self.report["districts"]), set(quotas))
        with ogr.Open(str(self.package)) as src:
            coords = {
                r["place_id"]: list(r.geometry().GetPoint_2D(0))
                for r in src.GetLayerByName("places")
            }
        geo = json.loads((DIRECTORY / "planning.geojson").read_text())
        self.assertEqual(geo["type"], "FeatureCollection")
        features = geo["features"]
        self.assertEqual(len(features), len(eligible))
        self.assertEqual({f["properties"]["place_id"] for f in features}, set(eligible))
        for feature in features:
            p = feature["properties"]
            self.assertEqual(p["status"], "hypothetical")
            self.assertIn("centre", p["basis"])
            self.assertEqual(
                feature["geometry"],
                {"type": "Point", "coordinates": coords[p["place_id"]]},
            )
            self.assertEqual(p["district_code"], eligible[p["place_id"]])
        counts = Counter(eligible.values())
        self.assertEqual(
            self.report["combinations"],
            math.prod(math.comb(counts[k], gap) for k, (_, _, gap) in quotas.items()),
        )
        self.assertEqual(self.report["combinations"], 80640)
        for scenario in ("min_time", "max_60"):
            ids = [
                f["properties"]["place_id"]
                for f in features
                if f["properties"][scenario]
            ]
            self.assertEqual(len(ids), 9)
            self.assertEqual(
                sorted(self.summary[scenario]["sites"]),
                sorted(ids + [h[0] for h in hospitals]),
            )
            allocated = Counter(eligible[key] for key in ids)
            for k, (total, named, gap) in quotas.items():
                self.assertEqual(
                    self.report["districts"][k][scenario],
                    sorted(key for key in ids if eligible[key] == k),
                )
                self.assertEqual(allocated[k], gap)
                self.assertEqual(allocated[k] + named, total)

    def test_trips_and_totals(self):
        places = self.report["places"]
        self.assertEqual(len(places), 415)
        self.assertEqual(sum(p["residents"] for p in places.values()), 1318200)
        with closing(nc.read(self.package)) as db:
            for place, run, residents, destination, minutes in db.execute(
                "SELECT place_id,scenario,residents,service_id,minutes FROM service_access "
                "WHERE category='hospital' AND scenario IN ('dry_mixed','rainy_mixed')"
            ):
                self.assertEqual(places[place]["residents"], residents)
                row = places[place]["named"][run]
                self.assertEqual(row["destination"], destination)
                self.assertAlmostEqual(row["minutes"], minutes)
        for name in ("named", "min_time", "max_60"):
            summary = self.summary[name]
            for season in ("dry", "rainy"):
                for mode in ("mixed", "drive"):
                    run = f"{season}_{mode}"
                    routes = self.router.targets(summary["sites"], mode, season)
                    within = off = cost = 0
                    for key, place in places.items():
                        row = place[name][run]
                        n = place["residents"]
                        if key not in routes:
                            self.assertIsNone(row["minutes"])
                            self.assertIsNone(row["destination"])
                            off += n
                            continue
                        minutes, _, _, dest = routes[key]
                        self.assertAlmostEqual(row["minutes"], minutes)
                        self.assertEqual(row["destination"], dest)
                        self.assertLessEqual(minutes, place["named"][run]["minutes"])
                        cost += n * minutes
                        if minutes <= 60:
                            within += n
                    self.assertEqual(summary[run]["unreachable"], off)
                    self.assertEqual(summary[run]["within60"], within)
                    self.assertAlmostEqual(
                        summary[run]["mean_minutes"], cost / (1318200 - off)
                    )
                    self.assertEqual(off > 0, mode == "drive")

    def test_independent_optima(self):
        # Compute gains over the named hospitals with NetworkX. One assignment
        # variable per faster (origin, season, site) can replace the baseline.
        places = self.report["places"]
        districts = self.report["districts"]
        sites = [k for row in districts.values() for k in row["eligible"]]
        nodes = {k: row["node_id"] for k, row in self.router.stops.items()}
        gains = []
        for season in ("dry", "rainy"):
            graph = nx.MultiGraph()
            for edge in self.router.edges.values():
                cost = edge[f"{season}_mixed_min"]
                if cost is not None:
                    graph.add_edge(edge["from_node"], edge["to_node"], weight=cost)
            for j, site in enumerate(sites):
                times = nx.single_source_dijkstra_path_length(graph, nodes[site])
                for i, (key, p) in enumerate(places.items()):
                    before = p["named"][season + "_mixed"]["minutes"]
                    after = times[nodes[key]]
                    if after < before:
                        n = p["residents"]
                        origin = i if season == "dry" else i + len(places)
                        gains.append(
                            (
                                origin,
                                j,
                                n * (before - after),
                                n if after <= 60 < before else 0,
                            )
                        )

        # Binary site decisions, district equalities, at most one assignment
        # per origin/season, and assignments only to open sites. Continuous
        # assignments suffice since each origin can take its best open site.
        m = len(districts)
        first_link = m + 2 * len(places)
        size = len(sites) + len(gains)
        a = lil_matrix((first_link + len(gains), size))
        rhs = np.zeros(a.shape[0])
        rhs[m:first_link] = 1
        for i, district in enumerate(districts.values()):
            for site in district["eligible"]:
                a[i, sites.index(site)] = 1
            rhs[i] = district["unplaced"]
        objective = np.zeros((2, size))
        for i, (origin, site, saved, covered) in enumerate(gains):
            var = len(sites) + i
            a[m + origin, var] = 1
            a[first_link + i, var] = 1
            a[first_link + i, site] = -1
            objective[:, var] = (-saved, -covered)
        lower = np.full(len(rhs), -np.inf)
        lower[:m] = rhs[:m]
        for scenario, costs in zip(("min_time", "max_60"), objective):
            solution = milp(
                costs,
                integrality=np.arange(size) < len(sites),
                constraints=LinearConstraint(a.tocsr(), lower, rhs),
                bounds=Bounds(0, 1),
                options={"mip_rel_gap": 0.0},
            )
            self.assertTrue(solution.success, solution.message)
            self.assertEqual(solution.mip_gap, 0)
            gain = 0
            for run in ("dry_mixed", "rainy_mixed"):
                base, plan = self.summary["named"][run], self.summary[scenario][run]
                if scenario == "min_time":
                    gain += (base["mean_minutes"] - plan["mean_minutes"]) * self.report[
                        "population"
                    ]
                else:
                    gain += plan["within60"] - base["within60"]
            self.assertAlmostEqual(-solution.fun, gain, delta=1e-5)

    def test_cli_reports_missing_input(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(nc.ROOT / "scripts/national_planning.py"),
                str(DIRECTORY / "missing"),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("national.gpkg", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    DIRECTORY = Path(sys.argv.pop(1))
    unittest.main()
