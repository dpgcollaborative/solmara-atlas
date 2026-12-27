"""Build in private scratch or audit a delivered P2 capacity study."""

import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "scripts"))
from reconcile_capacity import build, controls, hospitals, workload  # noqa: E402

SOURCE = DATA / "reconciled"
CASES = {
    ("dry", "official"): 1058380,
    ("rainy", "official"): 845416,
    ("dry", "plus15"): 1001034,
    ("rainy", "plus15"): 773729,
}


def read(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def scenario(row):
    return row["season"], row["case"]


class Model(unittest.TestCase):
    def test_duplicate_place_rejected_before_routing(self):
        with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
            folder = Path(work)
            (folder / "access").mkdir()
            shutil.copyfile(
                SOURCE / "directory/access/national.csv", folder / "access/national.csv"
            )
            rows = read(SOURCE / "directory/access/places.csv")
            rows.append(next(r for r in rows if r["service"] == "hospitals"))
            with (folder / "access/places.csv").open("w", newline="") as out:
                writer = csv.DictWriter(out, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                controls(folder)

    def test_split_and_inclusive_limit(self):
        # A can reach two sites. B can reach only the first. Shortest-first
        # sends A to the first site, whereas both could fit by swapping A.
        minutes = np.array([[1, 60], [2, 60.00001]])
        result, flows = workload(minutes, np.array([511, 511]), [1, 1])
        self.assertEqual(
            (result["capacity"], result["served"], result["maximum_served"]),
            (1022, 511, 1022),
        )
        self.assertEqual(result["allocation_gap"], 511)
        np.testing.assert_array_equal(flows, [[511, 0], [0, 0]])
        _, split = workload(np.array([[5, 5]]), np.array([600]), [1, 1])
        np.testing.assert_array_equal(split, [[511, 89]])

    def test_bad_bed_count_even_when_national_sum_holds(self):
        with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
            folder = Path(work)
            rows = read(SOURCE / "directory/sites.csv")
            for r in rows:
                if r["site_id"] in ("HF-001", "HF-002"):
                    r["beds"] = str(
                        int(r["beds"]) + (1 if r["site_id"] == "HF-001" else -1)
                    )
            with (folder / "sites.csv").open("w", newline="") as out:
                writer = csv.DictWriter(out, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "beds"):
                hospitals(DATA, folder)

    def test_refuse_existing_or_sealed(self):
        with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
            folder = Path(work)
            (folder / "capacity").mkdir()
            with self.assertRaises(FileExistsError):
                build(DATA, folder)
            (folder / "SHA256SUMS").touch()
            with self.assertRaisesRegex(ValueError, "sealed"):
                build(DATA, folder)


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if (SOURCE / "capacity").is_dir():
            cls.out = SOURCE / "capacity"
            return
        temp = TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH"))
        cls.addClassCleanup(temp.cleanup)
        stage = Path(temp.name)
        for path in (
            "directory/summary.json",
            "directory/sites.csv",
            "directory/access/national.csv",
            "directory/access/places.csv",
            "population/summary.json",
        ):
            (stage / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / path, stage / path)
        result = build(DATA, stage)
        cls.out = stage / "capacity"
        if result != json.loads((cls.out / "summary.json").read_text()):
            raise AssertionError("Summary return value differs from disk")

    def test_directory_parity_and_allocations(self):
        summary = json.loads((self.out / "summary.json").read_text())
        self.assertEqual(
            (
                summary["edition"],
                summary["doors"],
                summary["hospitals"],
                summary["distinct_stops"],
            ),
            ("2026.8-P2", 251817, 14, 13),
        )
        directory = {
            scenario(r): r
            for r in read(SOURCE / "directory/access/national.csv")
            if r["service"] == "hospitals"
        }
        reach = {
            (scenario(r), r["place_id"]): r["within60"]
            for r in read(SOURCE / "directory/access/places.csv")
            if r["service"] == "hospitals"
        }
        tables = {
            name: read(self.out / (name + ".csv"))
            for name in ("national", "hospitals", "places")
        }
        self.assertEqual([len(tables[k]) for k in tables], [4, 56, 1660])
        self.assertEqual(
            tables["national"],
            [{k: str(v) for k, v in r.items()} for r in summary["results"]],
        )
        self.assertEqual({scenario(r) for r in tables["national"]}, CASES.keys())
        roster = {
            r["site_id"]: r
            for r in read(SOURCE / "directory/sites.csv")
            if r["service"] == "hospitals"
        }
        for r in summary["results"]:
            key = scenario(r)
            self.assertEqual({k: str(r[k]) for k in directory[key]}, directory[key])
            self.assertEqual(r["within60"], CASES[key])
            self.assertEqual(r["served"], 454790)
            self.assertEqual(
                r["served85"], 534020 if key == ("rainy", "plus15") else 535041
            )
            self.assertEqual(r["served130"], 349832)
            self.assertLessEqual(r["served130"], r["served"])
            self.assertLessEqual(r["served"], r["served85"])
            self.assertEqual(r["served"] + r["unmet"], r["within60"])
            self.assertEqual(r["served"] + r["allocation_gap"], r["maximum_served"])
            self.assertLessEqual(r["maximum_served"], min(r["within60"], r["capacity"]))
            sites = [s for s in tables["hospitals"] if scenario(s) == key]
            places = [p for p in tables["places"] if scenario(p) == key]
            self.assertEqual(len({s["site_id"] for s in sites}), 14)
            self.assertEqual(len({p["place_id"] for p in places}), 415)
            self.assertEqual(sum(int(s["beds"]) for s in sites), 890)
            self.assertEqual(sum(int(s["capacity"]) for s in sites), 454790)
            self.assertEqual(sum(int(s["served"]) for s in sites), r["served"])
            for s in sites:
                for field in ("stop_id", "position", "door_id", "beds"):
                    self.assertEqual(s[field], roster[s["site_id"]][field])
                self.assertEqual(int(s["beds"]) * 511, int(s["capacity"]))
                self.assertEqual(
                    int(s["capacity"]), int(s["served"]) + int(s["unused"])
                )
                self.assertGreaterEqual(int(s["unused"]), 0)
            for p in places:
                self.assertEqual(p["within60"], reach[key, p["place_id"]])
                self.assertEqual(int(p["within60"]), int(p["served"]) + int(p["unmet"]))
                self.assertGreaterEqual(int(p["unmet"]), 0)
            for k in ("residents", "within60", "served", "unmet"):
                self.assertEqual(sum(int(p[k]) for p in places), r[k])
            print(
                *key,
                {
                    k: r[k]
                    for k in (
                        "within60",
                        "served",
                        "maximum_served",
                        "allocation_gap",
                        "unmet",
                        "served85",
                        "served130",
                    )
                },
            )

    def test_rainy_proxy_delay_changes_who_is_allocated(self):
        rows = read(self.out / "places.csv")
        outcomes = {
            case: {
                r["place_id"]: int(r["served"])
                for r in rows
                if scenario(r) == ("rainy", case)
            }
            for case in ("official", "plus15")
        }
        baseline, delayed = outcomes["official"], outcomes["plus15"]
        changes = [delayed[k] - v for k, v in baseline.items() if delayed[k] != v]
        self.assertEqual(
            (len(changes), sum(changes), sum(n for n in changes if n > 0)),
            (24, 0, 4752),
        )
        self.assertEqual((baseline["ST-0516"], delayed["ST-0516"]), (48784, 47291))
        self.assertEqual((baseline["ST-0014"], delayed["ST-0014"]), (12797, 14893))

    def test_exhaustive_min_cut(self):
        # Independently minimise over all 16,384 subsets of hospitals.
        groups = read(self.out / "choices.csv")
        sites = read(self.out / "hospitals.csv")
        for r in read(self.out / "national.csv"):
            key = scenario(r)
            limits = {
                s["site_id"]: int(s["capacity"]) for s in sites if scenario(s) == key
            }
            bits = {s: 1 << i for i, s in enumerate(sorted(limits))}
            subsets = np.arange(1 << len(bits))
            cuts = sum((subsets & bits[s] != 0) * c for s, c in limits.items())
            residents = 0
            for group in groups:
                if scenario(group) != key:
                    continue
                choices = set(group["site_ids"].split("|"))
                self.assertEqual("HF-213" in choices, "HF-214" in choices)
                mask = sum(bits[s] for s in choices)
                n = int(group["residents"])
                residents += n
                cuts += (mask & ~subsets != 0) * n
            self.assertEqual(residents, int(r["within60"]))
            self.assertEqual(int(cuts.min()), int(r["maximum_served"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, nargs="?", default=SOURCE)
    SOURCE = cli.parse_args().folder
    unittest.main(argv=[sys.argv[0]])
