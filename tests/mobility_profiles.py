"""Check hypothetical trips, partial surveys and G2 terrace approaches."""

import csv
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mobility_profiles as model  # noqa: E402

LEVEL = dict(
    length_m=50,
    grade_pct=0,
    width_m=1.5,
    steps=0,
    surface=1,
    crossfall_pct=1,
    handrail=-1,
    barrier=0,
)


def trip(profile, weather="dry", **changes):
    return model.cost(profile, weather, **(LEVEL | changes))


class Profiles(unittest.TestCase):
    def test_round_trip(self):
        rules = json.loads(json.dumps(model.rules(), allow_nan=False))
        self.assertEqual(
            list(rules["profiles"]),
            [
                "walk",
                "rest",
                "chair",
                "crutches",
                "pushchair",
                "outreach",
                "produce",
                "stretcher",
            ],
        )
        self.assertEqual(rules["surfaces"], list(model.SURFACES))
        self.assertEqual(rules["reasons"], list(model.REASONS))
        for name in rules["profiles"]:
            with self.subTest(name=name):
                normal = trip(name)
                self.assertEqual(normal.status, 0)
                self.assertEqual(normal.reason, 0)
                self.assertGreater(normal.seconds, 0)
                self.assertLess(normal.seconds, trip(name, "rain").seconds)
                self.assertLess(trip(name, "rain").seconds, trip(name, "storm").seconds)
                split = trip(name, length_m=[15, 35])
                self.assertAlmostEqual(normal.seconds.item(), split.seconds.sum())
                altered = rules["profiles"][name]
                altered["speed_mps"] /= 2
                self.assertGreater(trip(name, config=rules).seconds, normal.seconds)
                self.assertEqual(trip(name).seconds, normal.seconds)

    def test_direction_and_steps(self):
        up, down = trip("walk", grade_pct=[4, -4]).seconds
        self.assertGreater(up, down)
        stairs = dict(steps=5, grade_pct=[52, -52], length_m=2)
        going = trip("walk", **stairs)
        np.testing.assert_array_equal(going.status, [0, 0])
        self.assertGreater(going.seconds[0], going.seconds[1])
        for name in ("rest", "crutches"):
            np.testing.assert_array_equal(
                trip(name, **stairs, handrail=[0, 1]).status, [1, 0]
            )
            np.testing.assert_array_equal(trip(name, **stairs).status, [2, 2])
        for name in ("chair", "stretcher"):
            self.assertEqual(trip(name, steps=1, handrail=1).status, 3)

    def test_missing_and_precedence(self):
        for key, missing in dict(
            steps=-1, grade_pct=np.nan, width_m=np.nan, crossfall_pct=np.nan, surface=0
        ).items():
            with self.subTest(key=key):
                result = trip("chair", **{key: missing})
                self.assertEqual(result.status, 2)
                self.assertTrue(np.isfinite(result.seconds))
        self.assertEqual(
            trip("walk", surface=3, handrail=-1, steps=-1, crossfall_pct=np.nan).status,
            0,
        )
        result = trip("chair", steps=[1, -1, 0], grade_pct=6, width_m=np.nan)
        np.testing.assert_array_equal(result.status, [3, 2, 2])
        self.assertEqual(model.REASONS[result.reason[0]], "Steps")
        self.assertTrue(np.isinf(result.seconds[0]))
        self.assertEqual(trip("chair", steps=-1, width_m=0.5).status, 3)
        self.assertEqual(trip("chair", grade_pct=6, steps=-1).status, 2)

    def test_profile_thresholds(self):
        grade = [0, -5, 6, 100 / 12, -9]
        self.assertEqual(trip("chair", width_m=0.9144).status, 0)
        np.testing.assert_array_equal(
            trip("chair", grade_pct=grade).status, [0, 0, 1, 1, 3]
        )
        np.testing.assert_array_equal(
            trip("chair", crossfall_pct=[100 / 48, -3, 9]).status, [0, 1, 3]
        )
        self.assertEqual(trip("chair", surface=4).status, 3)
        self.assertEqual(trip("chair", surface=2).status, 1)
        self.assertEqual(trip("walk", surface=2).status, 0)

    def test_weather_and_counterfactual(self):
        hazards = np.array([0, 1, 2, 3, -1])
        np.testing.assert_array_equal(trip("walk", barrier=hazards).status, np.zeros(5))
        np.testing.assert_array_equal(
            trip("walk", "rain", barrier=hazards).status, [0, 2, 2, 2, 2]
        )
        closed = trip("walk", "storm", barrier=hazards)
        np.testing.assert_array_equal(closed.status, [0, 3, 3, 3, 2])
        np.testing.assert_array_equal(hazards, [0, 1, 2, 3, -1])
        self.assertEqual(len(set(closed.reason.tolist())), 5)
        self.assertEqual(trip("chair", "storm", surface=1, barrier=0).status, 0)
        self.assertGreater(
            trip("walk", "rain", surface=3).seconds, trip("walk", "rain").seconds
        )

    def test_invalid_inputs(self):
        for key, value in (
            ("length_m", -1),
            ("length_m", np.nan),
            ("steps", -2),
            ("steps", 1.5),
            ("surface", -1),
            ("surface", 256),
            ("barrier", 4),
            ("handrail", 2),
            ("width_m", -0.5),
            ("crossfall_pct", np.inf),
            ("grade_pct", np.inf),
        ):
            with (
                self.subTest(key=key, value=value),
                self.assertRaisesRegex(ValueError, key),
            ):
                trip("walk", **{key: value})

    def test_invalid_scenario_does_not_open_a_staircase(self):
        for key, value in (
            ("stairs", "block"),
            ("speed_mps", -1),
            ("grade_pct", [9, 6]),
            ("width_m", [0.7, 1]),
            ("up_step_s", np.nan),
            ("surface_status", [2, 0, 0, 1, 4]),
        ):
            settings = model.rules()
            settings["profiles"]["chair"][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                trip("chair", steps=1, config=settings)

    def test_invalid_weather(self):
        for key, value in (("hazard_status", 5), ("surface_factor", [1, 0, 1, 1, 1])):
            settings = model.rules()
            settings["weather"]["rain"][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                trip("chair", "rain", config=settings)

    def test_g2_terrace_survey(self):
        with (ROOT / "data/reference/terraces/terraces.csv").open() as source:
            terraces = list(csv.DictReader(source))
        rises = np.array([float(r["gate_m"]) - float(r["pad_m"]) for r in terraces])
        lengths = np.array([float(r["length_m"]) for r in terraces])
        edges = dict(
            steps=[int(r["steps"]) for r in terraces],
            length_m=lengths,
            grade_pct=100 * rises / [float(r["run_m"]) for r in terraces],
            width_m=np.nan,
            surface=0,
            crossfall_pct=np.nan,
        )
        result = trip("chair", **edges)
        self.assertEqual(result.seconds.dtype, np.float64)
        self.assertEqual(result.reason.dtype, np.uint8)
        self.assertEqual(result.status.dtype, np.uint8)
        self.assertEqual((result.status == 3).sum(), 12)
        self.assertEqual((result.status == 2).sum(), 14)
        prior = json.loads((ROOT / "data/reference/walks/summary.json").read_text())
        self.assertEqual(
            sum(
                int(r["residents"])
                for r, s in zip(terraces, result.status, strict=True)
                if s == 3
            ),
            prior["steps_people"],
        )


if __name__ == "__main__":
    unittest.main()
