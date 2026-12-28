"""Cross-check the offline scalar evaluator against NumPy on identical links."""

import itertools
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mobility_profiles as model  # noqa: E402

JS = ROOT / "scripts/mobility_cost.js"
FIELDS = (
    "length_m grade_pct width_m steps surface crossfall_pct handrail barrier".split()
)
LEVEL = [17.2, 0, 1.6, 0, 1, 0, -1, 0]
# Preserve non-finite distinctions through JSON. An accidental NaN must never
# be accepted as the positive infinity that represents a closed link.
EVALUATE = """
require(process.argv[1]);
const {rules, links, pairs} = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
const input = links.map(row => row.map(x => x === null ? NaN : x));
for (const [profile, weather] of pairs) {
  const values = input.map(row => {
    const [seconds, status, reason] = travelCost(rules, profile, weather, ...row);
    if (!Number.isFinite(seconds) && seconds !== Infinity) throw Error("Invalid time");
    return [seconds === Infinity ? "inf" : seconds, status, reason];
  });
  console.log(JSON.stringify(values));
}
"""


def node(payload):
    result = subprocess.run(
        ["mise", "exec", "--", "node", "-e", EVALUATE, str(JS)],
        input=json.dumps(payload, allow_nan=False),
        text=True,
        capture_output=True,
        cwd=ROOT,
    )
    return result


def examples(profiles):
    yield LEVEL
    for p in profiles.values():
        for key in ("grade_pct", "width_m", "crossfall_pct"):
            for threshold in p[key] or ():
                for direction in (-math.inf, 0, math.inf):
                    value = (
                        math.nextafter(threshold, direction) if direction else threshold
                    )
                    for sign in [1] if key == "width_m" else [-1, 1]:
                        row = LEVEL.copy()
                        row[FIELDS.index(key)] = value * sign
                        yield row
    for row in itertools.product(
        [5],
        [None, -35, 0, 5, 35],
        [1.4],
        [-1, 0, 3],
        range(5),
        [0],
        [-1, 0, 1],
        range(-1, 4),
    ):
        yield list(row)
    rng = random.Random(274)
    for _ in range(2500):
        yield [
            rng.uniform(0, 50),
            rng.choice([None, rng.uniform(-60, 60)]),
            rng.choice([None, rng.uniform(0.25, 2)]),
            rng.choice([-1, 0, 1, 16]),
            rng.randrange(5),
            rng.choice([None, rng.uniform(-6, 6)]),
            rng.randrange(-1, 2),
            rng.randrange(-1, 4),
        ]


class Parity(unittest.TestCase):
    def compare(self, rules, links, pairs):
        result = node(dict(rules=rules, links=links, pairs=pairs))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        columns = dict(zip(FIELDS, np.asarray(links, dtype=float).T, strict=True))
        for (profile, weather), line in zip(
            pairs, result.stdout.splitlines(), strict=True
        ):
            with self.subTest(profile=profile, weather=weather):
                expected = model.cost(profile, weather, **columns, config=rules)
                actual = np.asarray(json.loads(line), dtype=float).T
                np.testing.assert_array_equal(actual, np.asarray(expected))

    def test_all_profiles_and_weather(self):
        rules = model.rules()
        self.compare(
            rules,
            list(examples(rules["profiles"])),
            list(itertools.product(model.PROFILES, model.WEATHER)),
        )

    def test_adjusted_scenario(self):
        rules = model.rules()
        p = rules["profiles"]["rest"]
        p.update(
            speed_mps=1.1, stairs="assistance", rest_s_per_50m=13, grade_pct=[4, 9]
        )
        rules["weather"]["rain"].update(
            hazard_status=1, surface_factor=[1, 1, 1.15, 2, 2.5]
        )
        self.compare(rules, list(examples({"rest": p})), [["rest", "rain"]])

    def test_invalid_inputs(self):
        for key, value in (("surface", 5), ("steps", 0.5), ("length_m", -1)):
            row = LEVEL.copy()
            row[FIELDS.index(key)] = value
            result = node(
                dict(rules=model.rules(), links=[row], pairs=[["walk", "dry"]])
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(key, result.stderr)


if __name__ == "__main__":
    unittest.main()
