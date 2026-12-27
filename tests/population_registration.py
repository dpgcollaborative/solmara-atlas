"""Exercise civil registration against G2 and country-sized age controls."""

import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_registration as model  # noqa: E402
from population_profile import load  # noqa: E402

REFERENCE = ROOT / "data/reference"
CONTROLS = load()


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def fixture(out, places):
    # Synthetic age columns only. Preserve the actual 415 G2 place denominators.
    total = 0
    with (out / "places.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "place_id",
                "name",
                "district_code",
                "zone",
                "residents",
                "age0_4",
                "age18_plus",
                "ignore_me",
            ]
        )
        for row in places:
            n = int(row["residents"])
            counts = [
                ((total + n) * value // 1318200) - (total * value // 1318200)
                for value in (116312, 892803)
            ]
            writer.writerow(
                [row[k] for k in ("place_id", "name", "district_code", "zone")]
                + [n, *counts, "extra"]
            )
            total += n


class Queue(unittest.TestCase):
    def test_fifo_ages_out_and_registers_only_after_review(self):
        # Each month two new cases reach three months. Six slots per quarter.
        rows = model.queue(24, (2, 5, 8, 11), ())
        self.assertEqual(len(rows), 12)
        self.assertEqual([r["intakes"] for r in rows[:3]], [0, 6, 0])
        self.assertEqual([r["additional_by_one"] for r in rows[:3]], [0, 0, 6])
        self.assertEqual(rows[2]["age_months_sum"], 2 * (4 + 5 + 6))
        self.assertEqual(sum(r["expired"] for r in rows), 0)
        # With one visit only, clear the six oldest cases at months 8,9,10.
        rows = model.queue(24, (12,), ())
        self.assertEqual(rows[0]["additional_by_one"], 6)
        self.assertEqual(rows[0]["age_months_sum"], 2 * (9 + 10 + 11))
        self.assertEqual(sum(r["expired"] for r in rows), 18)

    def test_balance_across_new_year_and_cancellations(self):
        for annual in (0, 1, 21, 24, 25, 1000):
            rows = model.queue(annual, (2, 5, 8, 11), (2, 11))
            self.assertEqual(sum(r["new_cases"] for r in rows), annual)
            self.assertEqual(sum(r["cancelled_visits"] for r in rows), 2)
            self.assertEqual(sum(r["slots"] for r in rows), 12)
            for i, row in enumerate(rows):
                last = rows[i - 1]
                self.assertEqual(row["additional_by_one"], last["intakes"])
                self.assertLessEqual(row["intakes"], row["slots"])
                self.assertEqual(
                    last["waiting"] + row["new_cases"],
                    row["waiting"] + row["expired"] + row["intakes"],
                )


class Registration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.rows = read(ROOT / "data/administrative/solmara-gazetteer.csv")
        fixture(self.out, self.rows)

    def test_country_and_district_conservation(self):
        summary = model.build(REFERENCE, self.out, CONTROLS)
        folder = self.out / "registration"
        self.assertEqual(summary, json.loads((folder / "summary.json").read_text()))
        places = read(folder / "places.csv")
        districts = read(folder / "districts.csv")
        self.assertEqual(len(places), 415)
        self.assertEqual(len(districts), 12)
        self.assertEqual(
            next(
                d["civil_offices"] for d in districts if d["district_code"] == "XS-0101"
            ),
            "0",
        )
        for field, expected in {
            "civil_offices": 22,
            "mapped_civil_offices": 11,
            "id_centres": 30,
            "mapped_id_centres": 4,
            "births": 23728,
            "age0_4": 116312,
            "age18_plus": 892803,
            "under5_registered": 105844,
            "adult_cardholders": 767811,
            "under5_unregistered": 10468,
            "adults_without_card": 124992,
        }.items():
            self.assertEqual(summary[field], expected)
            self.assertEqual(sum(int(d[field]) for d in districts), expected)
            if field in places[0]:
                self.assertEqual(sum(int(p[field]) for p in places), expected)
        for row in places + districts:
            for total, yes, no in (
                ("births", "registered_by_one", "missed_by_one"),
                ("age0_4", "under5_registered", "under5_unregistered"),
                ("age18_plus", "adult_cardholders", "adults_without_card"),
            ):
                self.assertEqual(int(row[total]), int(row[yes]) + int(row[no]))
                self.assertGreaterEqual(min(int(row[yes]), int(row[no])), 0)
        expected = sum(
            int(p["births"])
            * round(100 * CONTROLS["zones"][p["zone"]]["registered_by_one"])
            for p in places
        )
        self.assertEqual(summary["registered_by_one"], (expected + 50) // 100)
        self.assertEqual(summary["registered_by_one"], 21402)
        self.assertTrue(any(int(p["missed_by_one"]) == 0 for p in places))
        self.assertTrue(any(int(p["missed_by_one"]) > 0 for p in places))

    def test_policies_conserve_and_target_only_island_cancellations(self):
        result = model.build(REFERENCE, self.out, CONTROLS)
        folder = self.out / "registration"
        policies = read(folder / "policies.csv")
        months = read(folder / "queue.csv")
        scenarios = result["scenarios"]
        self.assertEqual(len(policies), len(scenarios) * 12)
        for name, summary in scenarios.items():
            selected = [r for r in policies if r["scenario"] == name]
            for field in (
                "additional_by_one",
                "missed_by_one",
                "held_visits",
                "slots",
                "expired",
                "unreached",
            ):
                self.assertEqual(sum(int(r[field]) for r in selected), summary[field])
            self.assertEqual(
                summary["registered_by_one"] + summary["missed_by_one"], 23728
            )
            self.assertEqual(
                summary["missed_by_one"], summary["expired"] + summary["unreached"]
            )
            self.assertEqual(
                summary["additional_by_one"] + summary["missed_by_one"],
                result["missed_by_one"],
            )
            self.assertLessEqual(summary["additional_by_one"], summary["slots"])
        self.assertEqual(scenarios["baseline"]["additional_by_one"], 0)
        for policy in ("quarterly", "monthly"):
            normal = scenarios[policy]
            disrupted = scenarios[policy + "_disrupted"]
            self.assertEqual(disrupted["cancelled_visits"], 4)
            self.assertGreaterEqual(
                normal["additional_by_one"], disrupted["additional_by_one"]
            )
        self.assertGreater(
            scenarios["monthly"]["additional_by_one"],
            scenarios["quarterly"]["additional_by_one"],
        )
        cancelled = [m for m in months if int(m["cancelled_visits"])]
        self.assertEqual(
            {m["district_code"] for m in cancelled}, {"XS-0303", "XS-0201"}
        )
        self.assertEqual({m["circuit"] for m in cancelled}, {"outer-island"})
        self.assertEqual({int(m["month"]) for m in cancelled}, {2, 11})

    def test_island_access_and_reach_sensitivity(self):
        result = model.build(REFERENCE, self.out, CONTROLS)
        scenarios = result["scenarios"]
        for policy in ("quarterly", "monthly"):
            low = scenarios[policy + "_low_reach"]
            self.assertEqual(low["contactable"], 582)
            self.assertEqual(low["slots"], scenarios[policy]["slots"])
            self.assertLess(
                low["additional_by_one"], scenarios[policy]["additional_by_one"]
            )
        self.assertEqual(result["ferries"]["FR-02"]["residents"], 10218)
        self.assertEqual(result["ferries"]["FR-02"]["places"], 8)
        self.assertEqual(result["ferries"]["FR-01"]["residents"], 8376)
        self.assertEqual(result["ferries"]["FR-01"]["places"], 4)
        rows = read(self.out / "registration/queue.csv")
        for ferry, code, lost in (("FR-01", "XS-0201", 7), ("FR-02", "XS-0303", 10)):
            by_plan = {}
            for name in (
                "quarterly",
                "quarterly_disrupted",
                "monthly",
                "monthly_disrupted",
            ):
                selected = [
                    r for r in rows if r["ferry_id"] == ferry and r["scenario"] == name
                ]
                self.assertEqual({r["district_code"] for r in selected}, {code})
                self.assertEqual(len(selected), 12)
                by_plan[name] = sum(int(r["additional_by_one"]) for r in selected)
            self.assertEqual(by_plan["monthly"], by_plan["monthly_disrupted"])
            self.assertEqual(
                by_plan["quarterly"] - by_plan["quarterly_disrupted"], lost
            )

        # A mixed programme combines independent queues without pooling slots.
        for suffix, held in (("", 72), ("_disrupted", 68)):
            mixed = [
                r
                for r in rows
                if r["scenario"]
                == ("monthly" if r["ferry_id"] else "quarterly") + suffix
            ]
            self.assertEqual(sum(int(r["scheduled_visits"]) for r in mixed), 72)
            self.assertEqual(sum(int(r["held_visits"]) for r in mixed), held)
            self.assertEqual(sum(int(r["additional_by_one"]) for r in mixed), 329)

    def test_decimal_profile_changes_without_intermediate_percentage_rounding(self):
        controls = load()
        controls["zones"]["metropolitan"]["registered_by_one"] = 0.965
        summary = model.build(REFERENCE, self.out, controls)
        places = read(self.out / "registration/places.csv")
        expected = sum(
            int(p["births"])
            * round(1000 * controls["zones"][p["zone"]]["registered_by_one"])
            for p in places
        )
        self.assertEqual(summary["registered_by_one"], (expected + 500) // 1000)
        self.assertLess(summary["registered_by_one"], 21402)

    def test_permutation_and_input_guards(self):
        model.build(REFERENCE, self.out, CONTROLS)
        folder = self.out / "registration"
        expected = {p.name: p.read_bytes() for p in folder.iterdir()}
        with self.assertRaises(FileExistsError):
            model.build(REFERENCE, self.out, CONTROLS)
        self.assertEqual(expected, {p.name: p.read_bytes() for p in folder.iterdir()})
        shuffled = self.out / "shuffled"
        shuffled.mkdir()
        path = shuffled / "places.csv"
        header, *rows = (self.out / "places.csv").read_text().splitlines()
        path.write_text("\n".join([header, *reversed(rows)]) + "\n")
        model.build(REFERENCE, shuffled, CONTROLS)
        self.assertEqual(
            expected,
            {p.name: p.read_bytes() for p in (shuffled / "registration").iterdir()},
        )
        invalid = self.out / "invalid"
        invalid.mkdir()
        fixture(invalid, self.rows)
        with (invalid / "places.csv").open("a") as stream:
            stream.write(rows[0] + "\n")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            model.build(REFERENCE, invalid, CONTROLS)
        fixture(invalid, self.rows[:-1])
        with self.assertRaisesRegex(ValueError, "places"):
            model.build(REFERENCE, invalid, CONTROLS)
        self.assertFalse((invalid / "registration").exists())


if __name__ == "__main__":
    unittest.main()
