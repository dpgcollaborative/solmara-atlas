"""Exercise individual age controls and their placement in A4 households."""

from collections import Counter
from contextlib import closing
import csv
from datetime import date
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from population_ages import allocate  # noqa: E402


def profile(ages):
    counts = Counter(ages)
    return {
        "age_targets": [counts[n] for n in range(101)],
        "zones": {"low": {"births_per_1000": 12}, "high": {"births_per_1000": 25}},
    }


class Allocation(unittest.TestCase):
    def test_exact_ages_and_fixed_order(self):
        homes = [("a", "p", "low", 1), ("b", "p", "low", 2), ("c", "q", "high", 3)]
        named = {"b": [13, 66]}
        controls = profile([100, 13, 66, 0, 17, 33])
        result = allocate(homes, named, controls, 42)
        self.assertEqual(result["b"], [13, 66])
        self.assertIsNot(result["b"], named["b"])
        self.assertEqual(len(result["a"]), 1)
        self.assertGreaterEqual(result["a"][0], 18)
        self.assertTrue({0, 17}.issubset(result["c"]))
        self.assertCountEqual(sum(result.values(), []), [100, 13, 66, 0, 17, 33])
        self.assertEqual(allocate([homes[1]], named, profile([13, 66]), 9), named)

    def test_refuse_contradictions(self):
        homes = [("a", "p", "low", 2)]
        for rows, named, ages, message in (
            (homes * 2, {}, [30] * 4, "duplicate"),
            (homes, {}, [30], "total"),
            (homes, {"x": [30]}, [30] * 2, "unknown"),
            (homes, {"a": [30]}, [30] * 2, "size"),
            (homes, {"a": [30, 40]}, [30] * 2, "age"),
            (homes, {}, [0, 17], "adult"),
            (homes, {}, [17, 32], "adult"),
            (homes, {}, [17, 18], "adult"),
            (homes, {"a": [17, 30]}, [17, 30], "adult"),
            ([("a", "p", "low", 0)], {}, [], "size"),
            ([("a", "p", "absent", 1)], {}, [20], "zone"),
        ):
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(ValueError, message),
            ):
                allocate(rows, named, profile(ages), 1)
        for invalid in ([0] * 100, [0] * 99 + [-1, 3], [0] * 100 + [2.0]):
            with self.assertRaisesRegex(ValueError, "age"):
                allocate(homes, {}, dict(profile([]), age_targets=invalid), 1)
        for rate in (True, -1, float("nan"), float("inf")):
            controls = profile([35, 40])
            controls["zones"]["low"]["births_per_1000"] = rate
            with self.assertRaisesRegex(ValueError, "birth"):
                allocate(homes, {}, controls, 1)

    def test_tight_cohort_does_not_count_singletons_as_child_capacity(self):
        homes = [("a", "p", "low", 1), ("b", "p", "low", 5)]
        result = allocate(homes, {}, profile([33, 37, 5, 6, 8, 14]), 7)
        self.assertGreaterEqual(result["a"][0], 18)
        self.assertEqual(sorted(a for a in result["b"] if a < 18), [5, 6, 8, 14])

    def test_scarce_compatible_adults(self):
        homes = [("a", "p", "low", 3), ("b", "p", "low", 3)]
        controls = profile([17, 17, 18, 19, 21, 34])
        result = allocate(homes, {}, controls, 1)
        self.assertIn([17, 17, 34], [sorted(row) for row in result.values()])

    def test_reproducibility_and_zone_influence_with_equal_home_sizes(self):
        homes = [(f"{z}-{i}", z, z, 4) for z in ("low", "high") for i in range(500)]
        controls = profile(
            [2, 6, 8, 14, 17, 28, 29, 34, 36, 39, 43, 48, 62, 70, 81, 92] * 250
        )
        result = allocate(homes, {}, controls, 17)
        self.assertEqual(result, allocate(homes[::-1], {}, controls, 17))
        other = allocate(homes, {}, controls, 18)
        self.assertGreater(sum(other[k] != a for k, a in result.items()), 900)
        for run in (result, other):
            minors = Counter(z for key, _, z, _ in homes for a in run[key] if a < 18)
            self.assertEqual(sum(minors.values()), 1250)
            self.assertGreater(minors["high"], minors["low"])
            self.assertTrue(any(min(a) < 18 and max(a) >= 65 for a in run.values()))


def reference():
    data = ROOT / "data"
    pointer = json.loads((data / "atlas.json").read_text())
    controls = json.loads((data / "population-inputs/profile.json").read_text())
    baseline = date.fromisoformat(pointer["as_of"])
    source = data / pointer["root"] / "addresses/addresses.gpkg"
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        homes = db.execute(
            """SELECT o.household_id,d.place_id,l.zone,o.residents FROM occupancy o
               JOIN address_units u ON o.unit_id=u.id JOIN doors d ON u.door_id=d.id
               JOIN localities l ON d.place_id=l.id
               WHERE (o.valid_from IS NULL OR o.valid_from<=?1)
               AND (o.valid_to IS NULL OR o.valid_to>?1) ORDER BY o.household_id""",
            (baseline.isoformat(),),
        ).fetchall()
    named = {}
    with (data / "country/people.csv").open(newline="", encoding="utf-8") as stream:
        for person in sorted(csv.DictReader(stream), key=lambda p: p["id"]):
            dob = date.fromisoformat(person["birthDate"])
            age = (
                baseline.year
                - dob.year
                - ((baseline.month, baseline.day) < (dob.month, dob.day))
            )
            named.setdefault(person["householdId"], []).append(age)
    return homes, named, controls


class National(unittest.TestCase):
    def test_adult_age_mix(self):
        homes, named, controls = reference()
        for seed in (2026, 2029, 2033):
            with self.subTest(seed=seed):
                result = allocate(homes, named, controls, seed)
                alone = Counter()
                small = Counter()
                with_children = Counter()
                minors = hashlib.sha256()
                for key, ages in sorted(result.items()):
                    if len(ages) == 1:
                        alone.update(ages)
                    if len(ages) <= 2:
                        small.update(ages)
                    if min(ages) < 18:
                        with_children.update(ages)
                        children = bytes(sorted(a for a in ages if a < 18))
                        minors.update(key.encode() + b"\x00" + children)
                # The reference household and age multiset for every minor.
                if seed == 2026:
                    self.assertEqual(
                        minors.hexdigest(),
                        "e284eaeabbbd7d5c44c776a886987d89d9bab223c42a5c31aae3df4fed83a39d",
                    )
                # Broad plausibility guards for this scenario, not census targets.
                hist = controls["age_targets"]
                self.assertEqual(sum(alone.values()), 13908)
                self.assertLess(
                    abs(with_children[18] / hist[18] - with_children[19] / hist[19]),
                    0.03,
                )
                self.assertLess(alone[18] + alone[19], 0.005 * sum(hist[18:20]))
                self.assertGreater(
                    sum(alone[a] for a in range(35, 40)), 0.005 * sum(hist[35:40])
                )
                self.assertGreater(
                    sum(alone[a] for a in range(65, 101)), 0.04 * sum(hist[65:])
                )
                self.assertGreater(
                    sum(small[a] for a in range(65, 101)), 0.20 * sum(hist[65:])
                )
                self.assertLess(
                    max(with_children[a] / hist[a] for a in range(18, 65)), 0.9
                )
                self.assertGreater(
                    sum(with_children[a] for a in range(35, 40)),
                    0.70 * sum(hist[35:40]),
                )

    def test_every_household(self):
        homes, named, controls = reference()
        self.assertEqual((len(homes), len(named)), (313233, 9))
        result = allocate(homes, named, controls, 2026)
        self.assertEqual({k: result[k] for k in named}, named)
        counts = Counter(a for row in result.values() for a in row)
        self.assertEqual(sum(counts.values()), 1318200)
        self.assertEqual([counts[i] for i in range(101)], controls["age_targets"])
        sizes = Counter()
        child_homes = Counter()
        older_only = 0
        for key, _, _, size in homes:
            ages = result[key]
            sizes[size] += 1
            self.assertEqual(len(ages), size)
            self.assertGreaterEqual(max(ages), 18)
            children = [a for a in ages if a < 18]
            if children:
                child_homes[size] += 1
                older_only += min(a for a in ages if a >= 18) >= 65
                self.assertGreaterEqual(max(ages) - max(children), 16)
                self.assertLessEqual(
                    min(a for a in ages if a >= 18) - min(children), 60
                )
                self.assertLessEqual(children.count(0), 2)
                self.assertLessEqual(len(children), (2 * size + 1) // 3)
                self.assertLessEqual(sum(a < 5 for a in children), 3)
        self.assertGreater(older_only, 1)
        self.assertGreater(child_homes[5] / sizes[5], child_homes[3] / sizes[3])
        self.assertGreater(child_homes[3] / sizes[3], child_homes[2] / sizes[2])


if __name__ == "__main__":
    unittest.main()
