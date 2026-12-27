"""Reconcile storm routes with G2 and audit rainy hospital reach and allocation."""

import argparse
from collections import Counter, defaultdict
import csv
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from baseline_hospital import build, alternatives, walk_network  # noqa: E402

DATA = ROOT / "data"
OUTPUT = None
BRE = "TC-TN-9080301_-42919699"


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class Assumptions(unittest.TestCase):
    def test_keep_ferry_and_walking_without_changing_original_graph(self):
        class Graph:
            edges = {
                "A": dict(rainy_vehicle=1, rainy_mixed_min=4, rainy_walk_min=16),
                "B": dict(rainy_vehicle=0, rainy_mixed_min=8, rainy_walk_min=None),
                "C": dict(rainy_vehicle=0, rainy_mixed_min=7, rainy_walk_min=7),
            }

        source = Graph()
        clone = walk_network(source)
        self.assertEqual(
            [e["rainy_mixed_min"] for e in clone.edges.values()], [16, 8, 7]
        )
        self.assertEqual(source.edges["A"]["rainy_mixed_min"], 4)

    def test_pickup_or_walk_and_choose_again(self):
        mixed = np.array([[10, 13], [25, 42], [30, 35]])
        walk = np.array([[40, 18], [25, 52], [50, 35]])
        np.testing.assert_array_equal(
            alternatives(mixed, walk, 15, [0, 15]), [[25, 33], [25, 67], [45, 50]]
        )
        self.assertEqual(alternatives(mixed, walk, 15, [0, 0])[0].argmin(), 1)
        self.assertEqual(alternatives(mixed, walk, 15, [0, 15])[0].argmin(), 0)

    def test_refuse_existing_and_sealed_paths(self):
        with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
            folder = Path(work)
            (folder / "hospital").mkdir()
            with self.assertRaises(FileExistsError):
                build(DATA, folder)
            (folder / "SHA256SUMS").touch()
            with self.assertRaisesRegex(ValueError, "sealed"):
                build(DATA, folder)


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if OUTPUT is not None:
            cls.out = OUTPUT / "hospital"
        else:
            tmp = TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH"))
            cls.addClassCleanup(tmp.cleanup)
            stage = Path(tmp.name)
            summary = build(DATA, stage)
            cls.out = stage / "hospital"
            if json.loads((cls.out / "summary.json").read_text()) != summary:
                raise AssertionError("Summary return value differs")
        cls.storms = read(cls.out / "storms.csv")
        cls.access = read(cls.out / "access.csv")

    def test_c3_replay_and_components(self):
        official = {
            (r["scenario"], r["place_id"]): r
            for r in read(DATA / "reference/climate/storms/hospital.csv")
        }
        results = {r["scenario"]: r for r in self.storms}
        self.assertEqual(len(results), 96)
        total = defaultdict(Counter)
        members = Counter()
        for row in read(self.out / "storm_places.csv"):
            key = row["scenario"]
            case = results[key]
            if case["roster"] == "five" and float(case["slope_floor"]) == 0.001:
                old = official.pop((case["climate_case"], row["place_id"]))
                self.assertEqual(
                    (row["residents"], row["stop_id"]),
                    (old["residents"], old["service_id"]),
                )
                if row["minutes"]:
                    self.assertAlmostEqual(
                        float(row["minutes"]), float(old["minutes"]), places=5
                    )
                else:
                    self.assertFalse(old["minutes"])
            n = int(row["residents"])
            total[key]["residents"] += n
            members[key, row["component"]] += n
            if row["stop_id"] == "":
                self.assertEqual(row["minutes"], "")
                total[key]["isolated"] += n
                total[key]["isolated_places"] += 1
        self.assertFalse(official)
        for key, row in results.items():
            self.assertEqual(total[key]["residents"], 1318200)
            for column in ("isolated", "isolated_places"):
                self.assertEqual(total[key][column], int(row[column]))
        for row in read(self.out / "components.csv"):
            self.assertEqual(
                members.pop((row["scenario"], row["component"])), int(row["residents"])
            )
        self.assertFalse(members)

    def test_crossing_switch_and_hospital_availability(self):
        cases = {
            (r["roster"], float(r["slope_floor"])): r
            for r in self.storms
            if r["policy"] == "combined" and r["increase_pct"] == "14"
        }
        for roster in ("five", "all", "no_eastmere"):
            a, b = (cases[roster, f] for f in (0.001, 0.000975))
            self.assertEqual(
                set(b["paused_crossings"].split("|"))
                - set(a["paused_crossings"].split("|")),
                {BRE},
            )
            self.assertEqual(int(b["crossings"]), int(a["crossings"]) + 1)
            if roster == "all":
                self.assertEqual(float(b["eastmere_min"]), 0)
                self.assertEqual(a["isolated"], b["isolated"])
            elif roster == "five":
                self.assertEqual(b["eastmere_min"], "")
                self.assertGreater(int(b["isolated"]), int(a["isolated"]))
            else:
                # Vellano remains in Eastmere's component when Brenna is paused.
                self.assertEqual(b["eastmere_stop"], "ST-0908")
                self.assertAlmostEqual(float(b["eastmere_min"]), 55.723425)
                self.assertEqual(b["isolated"], cases["all", 0.000975]["isolated"])
        severe = {
            r["roster"]: r
            for r in self.storms
            if r["climate_case"] == "expanded_p28" and float(r["slope_floor"]) == 0.001
        }
        self.assertEqual(severe["no_eastmere"]["eastmere_min"], "")
        self.assertEqual(
            int(severe["no_eastmere"]["isolated"]) - int(severe["all"]["isolated"]),
            117350,
        )

    def test_section_flags(self):
        controls = {
            (r["crossing_id"], r["soil"], r["increase_pct"]): r["flag"]
            for r in read(DATA / "reference/climate/storms/crossings.csv")
        }
        for r in read(self.out / "thresholds.csv"):
            key = r["crossing_id"], r["soil"], r["increase_pct"]
            self.assertEqual(bool(int(r["flag_1000"])), controls.pop(key) == "all")
            flags = [int(r[f"flag_{floor}"]) for floor in (900, 975, 1000, 1100)]
            self.assertEqual(flags, sorted(flags, reverse=True))
            if key == (BRE, "B", "14"):
                self.assertTrue(0.000975 < float(r["critical_slope"]) < 0.001)
        self.assertFalse(controls)

    def test_places_and_scenarios(self):
        people = Counter()
        places = defaultdict(set)
        for r in read(self.out / "access_places.csv"):
            scenario = r["scenario"]
            places[scenario].add(r["place_id"])
            people[scenario] += int(r["within60"])
            self.assertLessEqual(int(r["within60"]), int(r["residents"]))
        for result in self.access:
            name = result["scenario"]
            self.assertEqual(len(places[name]), 415)
            self.assertEqual(people[name], int(result["within60"]))
            self.assertEqual(
                int(result["capacity"]) - int(result["maximum_served"]),
                int(result["unused"]),
            )

    def test_reach_and_endpoint_counterfactuals(self):
        controls = {
            r["case"]: r
            for r in read(DATA / "reconciled/capacity/national.csv")
            if r["season"] == "rainy"
        }
        rows = {
            (r["roster"], int(r["pickup_min"]), int(r["proxy_min"])): r
            for r in self.access
        }
        self.assertEqual(len(rows), 13)
        for delay, case in [(0, "official"), (15, "plus15")]:
            for field in ("within60", "beds", "capacity", "maximum_served"):
                self.assertEqual(rows["all", 0, delay][field], controls[case][field])
        for roster in ("all", "five", "no_eastmere"):
            for field in ("within60", "maximum_served"):
                base, terminal, pickup, both = (
                    int(rows[roster, a, b][field])
                    for a, b in [(0, 0), (0, 15), (15, 0), (15, 15)]
                )
                self.assertLessEqual(both, min(terminal, pickup))
                self.assertLessEqual(max(terminal, pickup), base)
                if roster == "five":
                    self.assertEqual((terminal, both), (base, pickup))
        base = rows["all", 15, 15]
        self.assertEqual(int(base["within60"]), 611039)
        self.assertEqual(int(rows["all", 15, 0]["within60"]), 693711)
        self.assertEqual(int(rows["all", 5, 0]["within60"]), 792487)
        self.assertEqual(int(base["maximum_served"]), 444691)
        proxies = read(self.out / "proxies.csv")
        self.assertEqual(len({r["stop_id"] for r in proxies}), 8)
        self.assertEqual(sum(len(r["site_ids"].split("|")) for r in proxies), 9)
        for r in proxies:
            self.assertEqual(
                int(r["within60"]) - int(base["within60"]), int(r["reach_gain"])
            )
            self.assertEqual(
                int(r["maximum_served"]) - int(base["maximum_served"]),
                int(r["capacity_gain"]),
            )
            self.assertGreaterEqual(int(r["capacity_gain"]), 0)
        self.assertLess(int(base["maximum_served"]), int(base["capacity"]))
        self.assertEqual(
            [
                (r["site_ids"], int(r["capacity_gain"]))
                for r in proxies
                if int(r["capacity_gain"])
            ],
            [("HF-143", 10099)],
        )
        self.assertEqual(
            max(proxies, key=lambda r: int(r["reach_gain"]))["site_ids"], "HF-187"
        )
        self.assertEqual(max(int(r["reach_gain"]) for r in proxies), 20309)

    def test_independent_minimum_cuts(self):
        beds = {
            r["site_id"]: int(r["beds"])
            for r in read(DATA / "reconciled/directory/sites.csv")
            if r["service"] == "hospitals"
        }
        group_rows = read(self.out / "choices.csv")
        for r in self.access + read(self.out / "proxies.csv"):
            ids = r["active_sites"].split("|")
            bits = {s: 1 << i for i, s in enumerate(ids)}
            subsets = np.arange(1 << len(bits))
            cuts = sum(((subsets & bits[s]) != 0) * beds[s] * 511 for s in ids)
            total = 0
            for row in group_rows:
                if row["scenario"] != r["scenario"]:
                    continue
                names = set(row["site_ids"].split("|"))
                self.assertEqual("HF-213" in names, "HF-214" in names)
                n = int(row["residents"])
                mask = sum(bits[s] for s in names)
                total += n
                cuts += (mask & ~subsets != 0) * n
            self.assertEqual(total, int(r["within60"]))
            self.assertEqual(int(cuts.min()), int(r["maximum_served"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, nargs="?")
    OUTPUT = cli.parse_args().folder
    unittest.main(argv=[sys.argv[0]])
