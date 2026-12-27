"""Synthetic country controls and the intra-band assumptions are independently recoverable."""

from pathlib import Path
import copy
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_profile as profile  # noqa: E402


class Profile(unittest.TestCase):
    def test_controlled_rounding(self):
        self.assertEqual(profile.apportion(10, [1, 1, 1]), [4, 3, 3])
        self.assertEqual(profile.apportion(10, [0, 3, 2]), [0, 6, 4])
        self.assertEqual(profile.apportion(0, [0, 0]), [0, 0])
        for total, weights in ((1, [0, 0]), (4, [1, -1]), (-1, [1])):
            with self.assertRaises(ValueError):
                profile.apportion(total, weights)

    def test_anchors_and_shape(self):
        c = profile.load()
        ages = c["age_targets"]
        self.assertEqual(len(ages), 101)
        self.assertEqual(sum(ages), 1318200)
        self.assertEqual(
            [
                sum(ages[a:b])
                for a, b in [
                    (0, 5),
                    (6, 12),
                    (12, 15),
                    (15, 18),
                    (0, 18),
                    (65, 101),
                    (80, 101),
                ]
            ],
            [116312, 143108, 72143, 70081, 425397, 91283, 12760],
        )
        self.assertTrue(all(ages))
        self.assertGreater(sum(ages[80:85]), sum(ages[85:90]))
        self.assertEqual(sum(c["age_sex"]["male"]), 655696)
        self.assertEqual(sum(c["age_sex"]["female"]), 662504)
        self.assertEqual(len(c["zones"]), 9)

    def test_external_shape_only_changes_intermediate_cohorts(self):
        c = profile.load()
        alternative = profile.comparator(c)
        actual = c["age_targets"]
        self.assertNotEqual(alternative, actual)
        for start, end in ((0, 5), (5, 10), (10, 15), (15, 18), (18, 20), (20, 101)):
            self.assertEqual(sum(alternative[start:end]), sum(actual[start:end]))
        self.assertNotEqual(sum(alternative[6:12]), sum(actual[6:12]))

    def test_detect_mixed_input(self):
        p = profile.load()
        clone = copy.deepcopy(p)
        clone["age_sex"]["male"][0] += 1
        with self.assertRaisesRegex(ValueError, "age|profile"):
            profile.validate(clone)
        clone = copy.deepcopy(p)
        clone["derived"]["adultPopulation"] -= 1
        with self.assertRaisesRegex(ValueError, "adultPopulation"):
            profile.validate(clone)


if __name__ == "__main__":
    unittest.main()
