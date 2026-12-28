"""Exercise the three-week Marindi drought without the browser."""

from collections import Counter
import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.emergency_drought import play  # noqa: E402


class Drought(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads(
            (ROOT / "data/emergency/drought/incident.json").read_text()
        )
        cls.batches = cls.spec["batches"]

    def test_reference_stops_and_water_systems(self):
        def read(name, key):
            with (ROOT / "data/reference" / name).open(
                newline="", encoding="utf-8"
            ) as f:
                return {row[key]: row for row in csv.DictReader(f)}

        climate = read("climate/places.csv", "place_id")
        water = read("current_places.csv", "id")
        services = read("climate/service_sites.csv", "service_id")
        counts = Counter()
        for b in self.batches:
            counts[b["home"]] += b["count"]
        for stop, ref in self.spec["baseline"].items():
            self.assertEqual(ref["dry_mm"], float(climate[stop]["dry_mm"]))
            self.assertEqual(ref["water"], water[stop]["water"])
            self.assertEqual(ref["name"], climate[stop]["name"])
            self.assertLessEqual(counts[stop], int(climate[stop]["households"]))
        self.assertEqual(set(self.spec["baseline"]), set(self.spec["places"]))
        for site in self.spec["services"]:
            self.assertIn(services[site]["place_id"], self.spec["places"])

    def test_late_delivery_cannot_reopen_a_closed_window(self):
        water, seeds = [play(self.spec, code) for code in ("10110", "10111")]
        self.assertEqual(water["totals"]["service_days"], 1808)
        self.assertEqual(seeds["totals"]["service_days"], 1664)
        self.assertEqual(water["totals"]["timely"], 24)
        self.assertEqual(seeds["totals"]["timely"], 36)
        self.assertEqual(seeds["totals"]["tenant_timely"], 14)
        self.assertEqual(seeds["totals"]["issued"], 46)
        self.assertEqual(seeds["ledger"][0]["expired"], 10)
        self.assertEqual(seeds["ledger"][2]["retry"], 12)
        self.assertEqual(seeds["totals"]["open_tenants"], 16)

    def test_omission_review_stock_and_access_are_distinct(self):
        limited = play(self.spec, "00110")["totals"]
        self.assertEqual(limited["service_days"], 2008)
        self.assertEqual(limited["timely"], 14)
        self.assertEqual(limited["unfunded"], 10)
        counter = play(self.spec, "10100")["totals"]
        self.assertEqual(counter["tenant_timely"], 0)
        self.assertEqual(counter["open_tenants"], 16)
        other = play(self.spec, "10000")
        self.assertEqual(other["totals"]["tenant_timely"], 8)
        self.assertEqual(other["totals"]["open_tenants"], 22)
        self.assertEqual(other["ledger"][4]["status"], "Evidence due")
        self.assertEqual(other["ledger"][5]["status"], "Awaiting review")
        self.assertEqual(other["totals"]["unused"], 6)

    def test_all_paths_balance_and_receipts_hide_future_choices(self):
        prefixes = {}
        for i in range(32):
            code = f"{i:05b}"
            result = play(self.spec, code)
            totals = result["totals"]
            self.assertEqual(result["run"], code)
            self.assertEqual(set(totals), set(self.spec["metrics"]))
            self.assertTrue(all(type(v) is int and v >= 0 for v in totals.values()))
            self.assertEqual(len(result["receipts"]), 4)
            for n, note in enumerate(result["receipts"], 1):
                self.assertEqual(prefixes.setdefault(code[:n], note), note)
            self.assertEqual(totals["service_days"] + totals["gap_days"], 120 * 21)
            self.assertEqual(totals["open_tenants"] + totals["approved"], 62)
            self.assertEqual(totals["issued"] + totals["unfunded"], totals["approved"])
            self.assertEqual(totals["unused"] + totals["issued"], totals["stock"])
            self.assertEqual(totals["timely"] + totals["expired"], totals["issued"])
            days = timely = retries = 0
            for b, row in zip(self.batches, result["ledger"], strict=True):
                self.assertEqual(set(row), {"id", *self.spec["columns"]})
                self.assertEqual(row["id"], b["id"])
                self.assertTrue(0 <= row["days"] <= 21)
                days += row["days"] * b["count"]
                self.assertEqual(
                    row["first"] + row["retry"] + row["expired"], row["issued"]
                )
                self.assertLessEqual(row["issued"], b["count"])
                if row["status"] != "Approved":
                    self.assertEqual(row["issued"], 0)
                timely += row["first"] + row["retry"]
                retries += row["retry"]
            self.assertEqual(totals["service_days"], days)
            self.assertEqual(totals["timely"], timely)
            self.assertLessEqual(retries, 12 if code[-1] == "1" else 0)

    def test_queue_and_service_constraints_apply_before_choices(self):
        batches = [self.batches[3], *self.batches[:3], *self.batches[4:]]
        with self.assertRaisesRegex(ValueError, "queue"):
            play({**self.spec, "batches": batches}, "00000")
        schedule = self.spec["schedule"].copy()
        casaro = self.batches[0]["home"]
        schedule[casaro] = {"days": [3, 5, 5], "deadline": 18}
        with self.assertRaisesRegex(ValueError, "service days"):
            play({**self.spec, "schedule": schedule}, "11111")

    def test_return_includes_the_last_day_of_the_window(self):
        schedule = self.spec["schedule"].copy()
        casaro = self.batches[0]["home"]
        schedule[casaro] = {**schedule[casaro], "deadline": 20}
        run = play({**self.spec, "schedule": schedule}, "10111")
        self.assertEqual(run["ledger"][0]["retry"], 10)
        self.assertEqual(run["ledger"][2]["retry"], 2)

    def test_bad_inputs(self):
        for code in ("", "00001x", "0000x"):
            with self.assertRaisesRegex(ValueError, "round"):
                play(self.spec, code)
        for changes in (
            {"count": -1},
            {"count": True},
            {"at": "?"},
            {"id": "B"},
            {"case": "?"},
        ):
            batches = [{**self.batches[0], **changes}, *self.batches[1:]]
            with self.assertRaisesRegex(ValueError, "batch"):
                play({**self.spec, "batches": batches}, "00000")


if __name__ == "__main__":
    unittest.main()
