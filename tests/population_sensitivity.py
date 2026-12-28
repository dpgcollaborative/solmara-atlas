"""Reconcile each of the 24 sensitivity runs from settlements upwards."""

from collections import Counter, defaultdict
from copy import deepcopy
import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_profile  # noqa: E402
import population_sensitivity as ps  # noqa: E402

METRICS = ("age0_4", "age6_11", "age12_17", "age65_plus", "alone65")
MODELS = ("base", "timor", "weak")


def read(path):
    with path.open(encoding="utf-8", newline="") as fp:
        return list(csv.DictReader(fp))


class Assumptions(unittest.TestCase):
    def test_change_one_input(self):
        controls = population_profile.load()
        original = deepcopy(controls)
        profiles = ps.profiles(controls)
        self.assertEqual(controls, original)
        self.assertEqual(profiles["base"], original)
        timor, weak = profiles["timor"], profiles["weak"]
        self.assertEqual(timor["zones"], original["zones"])
        self.assertEqual(timor["age_targets"], population_profile.comparator(original))
        self.assertEqual(weak["age_targets"], original["age_targets"])
        for key, zone in original["zones"].items():
            rate = (18 + zone["births_per_1000"]) / 2
            self.assertEqual(weak["zones"][key], zone | {"births_per_1000": rate})

    def test_mixed_baseline(self):
        rows = read(STAGE / "places.csv")
        # A duplicated ID cannot be hidden by indexing rows by place.
        with self.assertRaisesRegex(ValueError, "duplicate"):
            ps.check_baseline(rows + [rows[0]], rows)
        for field in ("age6_11", "alone65", "zone", "households"):
            changed = rows[:-1] + [rows[-1] | {field: "different"}]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                ps.check_baseline(changed, rows)

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            ps.build(ROOT / "data/reference", STAGE, population_profile.load())


class Products(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = json.loads((SENSITIVITY / "summary.json").read_text())
        cls.source = {p["place_id"]: p for p in read(STAGE / "places.csv")}
        cls.runs = defaultdict(dict)
        raw = read(SENSITIVITY / "runs.csv")
        for row in raw:
            run = row["model"], int(row["seed"])
            cls.runs[run][row["level"], row["key"]] = {m: int(row[m]) for m in METRICS}
        cls.raw_count = len(raw)

    def test_complete_replay(self):
        seeds = self.summary["seeds"]
        self.assertEqual(len(set(seeds)), 8)
        self.assertIn(2026, seeds)
        self.assertEqual(set(self.runs), {(m, s) for m in MODELS for s in seeds})
        self.assertEqual(self.raw_count, 24 * (415 + 12 + 9 + 1))
        self.assertEqual(self.summary["as_of"], "2026-01-01")
        for key, source in self.source.items():
            self.assertEqual(
                self.runs["base", 2026]["place", key],
                {m: int(source[m]) for m in METRICS},
            )

    def test_totals_in_each_run_before_ranges(self):
        for (model, seed), rows in self.runs.items():
            totals = defaultdict(Counter)
            for key, place in self.source.items():
                values = rows["place", key]
                self.assertLessEqual(values["alone65"], int(place["living_alone"]))
                self.assertLessEqual(values["alone65"], values["age65_plus"])
                self.assertGreaterEqual(min(values.values()), 0)
                self.assertLessEqual(
                    sum(values.values()) - values["alone65"], int(place["residents"])
                )
                totals["national", "XS"].update(values)
                totals["zone", place["zone"]].update(values)
                totals["district", place["district_code"]].update(values)
            self.assertEqual(len(rows), len(self.source) + len(totals))
            for area, expected in totals.items():
                self.assertEqual(rows[area], dict(expected), (model, seed, area))
            national = rows["national", "XS"]
            self.assertEqual(national["age0_4"], 116312)
            self.assertEqual(national["age65_plus"], 91283)
            self.assertEqual(
                national["age6_11"], 140849 if model == "timor" else 143108
            )
            self.assertEqual(
                national["age12_17"], 143758 if model == "timor" else 142224
            )

    def test_extrema_are_observed_within_each_model(self):
        for level, filename, field, n in (
            ("place", "places.csv", "place_id", 415),
            ("district", "districts.csv", "district_code", 12),
            ("zone", "zones.csv", "zone", 9),
            ("national", "national.csv", None, 1),
        ):
            table = read(SENSITIVITY / filename)
            self.assertEqual(len(table), n)
            self.assertEqual(sum(int(r["residents"]) for r in table), 1318200)
            self.assertEqual(sum(int(r["households"]) for r in table), 313233)
            if field:
                self.assertEqual(len({r[field] for r in table}), n)
            for row in table:
                area = (level, row[field] if field else "XS")
                for model in MODELS:
                    for m in METRICS:
                        key = m if model == "base" else f"{m}_{model}"
                        samples = [
                            self.runs[model, s][area][m] for s in self.summary["seeds"]
                        ]
                        self.assertEqual(int(row[key]), self.runs[model, 2026][area][m])
                        self.assertEqual(int(row[key + "_min"]), min(samples))
                        self.assertEqual(int(row[key + "_max"]), max(samples))
        national = self.summary["national"]
        self.assertEqual({k: str(v) for k, v in national.items()}, table[0])
        self.assertLess(national["alone65_min"], national["alone65_max"])

    def test_reduced_zone_differences(self):
        for seed in self.summary["seeds"]:
            highland = ("zone", "remote-highland")
            metro = ("zone", "metropolitan")
            base, weak = self.runs["base", seed], self.runs["weak", seed]
            self.assertGreater(base[highland]["age0_4"], weak[highland]["age0_4"])
            self.assertLess(base[metro]["age0_4"], weak[metro]["age0_4"])

    def test_zero_counts_can_be_forced_or_vary_by_seed(self):
        fixed = {k for k, p in self.source.items() if int(p["living_alone"]) == 0}
        zero_max = set()
        zero_min = set()
        for row in read(SENSITIVITY / "places.csv"):
            if int(row["alone65_max"]) == 0:
                zero_max.add(row["place_id"])
            if int(row["alone65_min"]) == 0:
                zero_min.add(row["place_id"])
        self.assertTrue(fixed <= zero_max < zero_min)
        self.assertEqual(len(fixed), 71)
        self.assertLess(len(zero_min), len(self.source))


if __name__ == "__main__":
    STAGE = Path(sys.argv.pop(1)).resolve()
    SENSITIVITY = STAGE / "sensitivity"
    unittest.main()
