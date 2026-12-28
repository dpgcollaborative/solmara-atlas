"""Reconcile the Orvan exercise against G2 and an independent 90-night count."""

from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import emergency_slope as slope  # noqa: E402


class Orvan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((ROOT / "data/emergency/slope/incident.json").read_text())

    def run_case(self, code):
        return slope.play(self.spec, code)

    def test_buildings_and_garden_cases_match_the_selected_geography(self):
        data = ROOT / "data"
        pointer = json.loads((data / "atlas.json").read_text())
        self.assertEqual(pointer["current"], "2026.8-G2")
        base = data / pointer["root"]
        path = base / "addresses/addresses.gpkg"
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            occupied = dict(
                db.execute("""
                SELECT s.id, count(*) FROM structures s
                JOIN doors d ON d.building_id=s.id
                JOIN address_units u ON u.door_id=d.id
                JOIN occupancy o ON o.unit_id=u.id
                WHERE s.place_id='ST-0904' AND o.valid_to IS NULL
                GROUP BY s.id""")
            )
        self.assertEqual((len(occupied), sum(occupied.values())), (185, 189))
        cases = self.spec["batches"]
        for key in self.spec["buildings"]:
            self.assertEqual(
                sum(b.get("building") == key for b in cases), occupied[key]
            )
        self.assertEqual(sum(n == 2 for n in occupied.values()), 4)
        with (base / "orvan-gardens.csv").open() as stream:
            plots = {
                r["plot"]: r["record_status"]
                for r in csv.DictReader(stream)
                if r["season"] == "2026" and r["scenario_use"] == "cultivated"
            }
        self.assertEqual(plots, {"EX-B": "no entry", "EX-C": "recorded"})
        self.assertEqual({b["plot"] for b in cases if "plot" in b}, set(plots))

    def test_same_funds_different_time_horizons(self):
        rent, repair = (self.run_case(c)["totals"] for c in ("00001", "00011"))
        for t in (rent, repair):
            self.assertEqual(t["xsl"], 36000)
        # Six leases for 60 nights against four returns for 45 nights
        # and two returns after a later inspection for 30 nights.
        self.assertEqual((rent["gap_nights"], repair["gap_nights"]), (406, 526))
        self.assertEqual((rent["returns"], repair["returns"]), (2, 8))
        self.assertEqual((rent["repairs"], repair["repairs"]), (0, 3))
        self.assertEqual(self.run_case("00010")["totals"]["returns"], 5)

    def test_same_gap_different_households_and_expiry(self):
        for code, waiting in (
            ("00001", {"A1", "A2", "B1", "B2"}),
            ("00011", {"D1", "D2", "G", "H"}),
        ):
            result = self.run_case(code)
            self.assertEqual(result["totals"]["no_place"], 4)
            self.assertEqual(
                {r["id"] for r in result["ledger"] if r["follow_up"] == "Find a place"},
                waiting,
            )
        self.assertEqual(self.run_case("00010")["totals"]["gap_nights"], 526)
        for code, expected in (("00011", (61, 61)), ("01011", (61, 0))):
            ledger = self.run_case(code)["ledger"]
            nights = {r["id"]: r["return_night"] for r in ledger}
            self.assertEqual((nights["C1"], nights["C2"]), expected)

    def test_shelter_and_claims_are_independent(self):
        heard = self.run_case("00011")
        gardens = self.run_case("01011")
        self.assertEqual(heard["totals"]["open_claims"], 1)
        self.assertEqual(gardens["totals"]["open_claims"], 4)
        self.assertEqual(gardens["totals"]["referrals"], 2)
        self.assertEqual(gardens["totals"]["returns"], 5)
        self.assertEqual(gardens["totals"]["gap_nights"], 646)
        self.assertEqual(self.run_case("01000")["totals"]["gap_nights"], 346)
        self.assertEqual(self.run_case("10000")["totals"]["gap_nights"], 355)
        self.assertEqual(self.run_case("00100")["totals"]["gap_nights"], 369)

    def test_paths_reconcile_without_revealing_later_decisions(self):
        receipts = {}
        for i in range(32):
            code = f"{i:05b}"
            result = self.run_case(code)
            t = result["totals"]
            self.assertEqual(result["run"], code)
            self.assertEqual(set(t), set(self.spec["metrics"]))
            self.assertEqual(len(result["receipts"]), 4)
            for j, text in enumerate(result["receipts"], 1):
                self.assertEqual(receipts.setdefault(code[:j], text), text)
            self.assertEqual(len(result["ledger"]), 14)
            self.assertEqual(t["xsl"], 36000)
            self.assertEqual(
                t["no_place"]
                + t["returns"]
                + t["leases"]
                + sum(r["reserve"] for r in result["ledger"]),
                12,
            )
            for b, r in zip(self.spec["batches"], result["ledger"], strict=True):
                self.assertEqual(b["id"], r["id"])
                self.assertTrue(set(self.spec["columns"]) <= r.keys())
                if "plot" in b:
                    self.assertEqual((r["gap_nights"], r["return_night"]), (0, 0))
                    continue
                self.assertGreaterEqual(r["gap_nights"], 0)
                self.assertLessEqual(
                    r["lease"] + r["reserve"] + bool(r["return_night"]), 1
                )
                self.assertEqual(
                    sum(
                        r[k]
                        for k in (
                            "gap_nights",
                            "host_nights",
                            "room_nights",
                            "home_nights",
                        )
                    ),
                    90,
                )
                if r["return_night"]:
                    self.assertEqual(r["home_nights"], 91 - r["return_night"])
                    self.assertNotEqual(r["claim"], "open")
                    self.assertNotEqual(self.spec["buildings"][b["building"]], "closed")
            for key in ("gap_nights", "host_nights", "room_nights", "home_nights"):
                self.assertEqual(t[key], sum(r[key] for r in result["ledger"]))
            self.assertEqual(
                t["gap_nights"]
                + t["host_nights"]
                + t["room_nights"]
                + t["home_nights"],
                1080,
            )

    def test_reject_ambiguous_replays(self):
        for bad in ("", "1010", "01200", "100001", None):
            with self.assertRaises(ValueError):
                self.run_case(bad)
        for change in ({"count": 2}, {"building": "missing"}, {"id": "A2"}):
            first, *rest = self.spec["batches"]
            with self.assertRaises(ValueError):
                slope.play(
                    {**self.spec, "batches": [{**first, **change}, *rest]}, "00000"
                )
        with self.assertRaises(ValueError):
            slope.play({**self.spec, "batches": self.spec["batches"][:-1]}, "00000")
        # A fourth repair would silently overspend the fixed works allocation.
        buildings = {**self.spec["buildings"], "B-0904-100277": "repair"}
        with self.assertRaises(ValueError):
            slope.play({**self.spec, "buildings": buildings}, "00011")


if __name__ == "__main__":
    unittest.main()
