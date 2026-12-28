"""Verify the optional outreach comparisons on the sealed P2 and G2 inputs."""

from collections import Counter
import csv
import json
from math import inf
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import baseline_outreach as model  # noqa: E402

DATA = ROOT / "data"
P2 = DATA / "reconciled"


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class Timing(unittest.TestCase):
    def test_same_arrivals_as_p2_reproduce_every_observed_calendar(self):
        for r in read(P2 / "population/operations/calendar.csv"):
            n = int(r["contactable"])
            contacts = tuple(
                (inf,) * (((m + 1) * n + 6) // 12 - (m * n + 6) // 12)
                for m in range(12)
            )
            held = set(map(int, r["held_months"].split("+")))
            result = model.replay(
                contacts, tuple(6 * int(i in held) for i in range(1, 13))
            )
            self.assertEqual(result["additional"], int(r["completed"]))
            self.assertEqual(result["age_months"], int(r["age_months"]))
            self.assertEqual(result["expired"], int(r["expired"]))

    def test_select_only_by_current_state_and_neutral_order(self):
        # The same four children lack a record in January. Changing their
        # subsequent routine dates cannot change which two receive a call.
        candidates = list(range(0, 60, 12))
        before = {k: inf for k in candidates}
        before[48] = 2.5
        after = {k: (6.5 if k % 24 else 11.5) for k in candidates}
        after[48] = 2.5
        a = model.select(before, "demo")
        b = model.select(after, "demo")
        self.assertEqual(a, b)
        self.assertEqual(len(a[0]), 2)
        self.assertNotIn(48, a[0])

    def test_timing_separates_net_effect_and_routine_completion(self):
        # Contact at age 3 in January. One visit in April with reviews in May.
        contacts = ((inf, 11.5, 6.5, 5.5),) + ((),) * 11
        result = model.replay(contacts, (0, 0, 0, 6) + (0,) * 8)
        self.assertEqual(result["contacts"], 4)
        self.assertEqual(result["intakes"], 3)
        self.assertEqual(result["additional"], 1)
        self.assertEqual(result["accelerated"], 1)
        self.assertEqual(result["routine_before_review"], 1)
        self.assertEqual(result["routine_before_intake"], 1)
        self.assertEqual(result["expired"], 0)

    def test_ties_and_december_carryover(self):
        contacts = ((),) * 11 + ((inf, 11.5),)
        service = (0,) * 11 + (1,)
        a = model.replay(contacts, service)
        b = model.replay(contacts, service, reverse=True)
        self.assertEqual((a["additional"], a["accelerated"], a["expired"]), (1, 0, 1))
        self.assertEqual((b["additional"], b["accelerated"], b["expired"]), (0, 1, 1))
        self.assertEqual(a["age_months"], 4)

    def test_constrained_monthly_carries_cancelled_slots_forward(self):
        self.assertEqual(
            model.budget((1, 2, 3, 4, 5, 6, 7, 8, 9, 10)), (6,) + (2,) * 9 + (0, 0)
        )
        self.assertEqual(
            model.budget((2, 3, 4, 5, 6, 7, 8, 9, 10, 11)), (0, 6) + (2,) * 9 + (0,)
        )


class FullBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        cls.summary = model.build(DATA, cls.folder)
        cls.out = cls.folder / "outreach"

    def test_split_preserves_denominators_and_controls(self):
        base = {
            r["place_id"]: r for r in read(P2 / "population/registration/places.csv")
        }
        areas = {r["code"]: r for r in read(P2 / "population/registration/areas.csv")}
        places = read(self.out / "places.csv")
        self.assertEqual(len(places), 415)
        self.assertEqual({r["place_id"] for r in places}, base.keys())
        for field, denom in (
            ("under5_unregistered", "age0_4"),
            ("missed_by_one", "births"),
        ):
            for variant in ("half", "baseline", "double"):
                total = Counter()
                for r in places:
                    p = base[r["place_id"]]
                    self.assertEqual(p["commune_code"], r["commune_code"])
                    self.assertEqual(r[denom], p[denom])
                    self.assertEqual(r["baseline_" + field], p[field])
                    n = int(r[variant + "_" + field])
                    self.assertTrue(0 <= n <= int(r[denom]))
                    for key in (
                        "XS",
                        p["commune_code"],
                        p["district_code"],
                        p["province_code"],
                    ):
                        total[key] += n
                self.assertEqual(total, {k: int(a[field]) for k, a in areas.items()})
        self.assertEqual(
            sum(int(r["age0_4"]) for r in places if int(r["over_hour"])), 33259
        )
        bounds = read(self.out / "communes.csv")
        self.assertEqual(len(bounds), 66 * 2)
        for r in bounds:
            self.assertLessEqual(int(r["minimum"]), int(r["half"]))
            self.assertLessEqual(int(r["half"]), int(r["baseline"]))
            self.assertLessEqual(int(r["baseline"]), int(r["double"]))
            self.assertLessEqual(int(r["double"]), int(r["maximum"]))

    def test_each_calendar_balances_and_equal_slots_really_are_equal(self):
        rows = read(self.out / "calendars.csv")
        self.assertEqual(len(rows), 16 * 4 * 4 * 2)
        groups = {}
        for r in rows:
            key = (r["cancel_months"], r["timing"], r["order"])
            groups.setdefault(key, {})[r["plan"]] = r
            self.assertEqual(int(r["births"]), 23728)
            self.assertEqual(int(r["registered_by_one"]), 21402 + int(r["additional"]))
            self.assertEqual(int(r["remaining_gap"]), 2326 - int(r["additional"]))
            self.assertEqual(
                int(r["intakes"]),
                sum(
                    int(r[k])
                    for k in ("additional", "accelerated", "routine_before_review")
                ),
            )
            self.assertEqual(
                int(r["contacts"]),
                sum(int(r[k]) for k in ("intakes", "expired", "routine_before_intake")),
            )
            self.assertLessEqual(int(r["intakes"]), int(r["slots"]))
            self.assertLessEqual(int(r["additional"]), int(r["missed_contacts"]))
            self.assertLessEqual(int(r["accelerated"]), int(r["routine_contacts"]))
            self.assertEqual(
                int(r["missed_contacts"]) + int(r["routine_contacts"]),
                int(r["contacts"]),
            )
            self.assertLessEqual(int(r["contacts"]), int(r["pending_at_three"]))
            if r["plan"] == "monthly_equal_slots":
                self.assertEqual(r["p2_targeted"], "")
            elif r["plan"] == "rebook":
                self.assertEqual(int(r["p2_targeted"]), 329)
            if r["timing"] == "early":
                self.assertEqual(int(r["accelerated"]), 0)
                self.assertEqual(int(r["pending_at_three"]), 2326)
        self.assertEqual(len(groups), 16 * 4 * 2)
        self.assertTrue(any(int(r["accelerated"]) > 0 for r in rows))
        self.assertTrue(any(int(r["routine_before_review"]) > 0 for r in rows))
        for plans in groups.values():
            self.assertEqual(len(plans), 4)
            self.assertEqual(len({r["contacts"] for r in plans.values()}), 1)
            self.assertEqual(
                plans["rebook"]["slots"], plans["monthly_equal_slots"]["slots"]
            )
            self.assertEqual(
                plans["island_monthly"]["attempts"],
                plans["monthly_equal_slots"]["attempts"],
            )

    def test_cli_reproduces_without_overwrite(self):
        self.assertEqual(
            self.summary, json.loads((self.out / "summary.json").read_text())
        )
        with self.assertRaises(FileExistsError):
            model.build(DATA, self.folder)
        with tempfile.TemporaryDirectory() as output:
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "scripts/baseline_outreach.py"),
                    str(DATA),
                    output,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(result.stderr, "")
            for path in self.out.iterdir():
                self.assertEqual(
                    path.read_bytes(),
                    (Path(output) / "outreach" / path.name).read_bytes(),
                )

    def test_rejects_unsealed_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "reconciled").mkdir()
            (root / "reconciled/SHA256SUMS").write_text("wrong")
            with self.assertRaisesRegex(ValueError, "edition"):
                model.build(root, root)
            self.assertFalse((root / "outreach").exists())


if __name__ == "__main__":
    unittest.main()
