"""Reconcile Pyr passenger movements and daily stocks across all 32 replays."""

import copy
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import emergency_ash as model  # noqa: E402
import reference_release  # noqa: E402


class PyrFerry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((ROOT / "data/emergency/ash/incident.json").read_text())

    def test_two_ports_and_distinct_service_stops_in_g2(self):
        root = reference_release.resolve()
        with closing(
            sqlite3.connect((root / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
        ) as db:
            ferry = db.execute(
                """SELECT e.ferry_id, a.id, b.id, round(e.length_m)
                   FROM net_edges e
                   JOIN net_stops a ON a.node_id = e.from_node
                   JOIN net_stops b ON b.node_id = e.to_node
                   WHERE e.id = ?""",
                (self.spec["ferry"]["edge"],),
            ).fetchall()
            self.assertEqual(ferry, [("FR-02", "PT-0271", "PT-0739", 45548)])
            for key, port in (("harbour", "PT-0271"), ("landing", "PT-0739")):
                self.assertEqual(self.spec["ferry"][key], port)
            self.assertEqual(set(self.spec["places"]), {"ST-0271", "ST-0739"})
            self.assertEqual(
                set(self.spec["services"]), {"TR-001", "HF-012", "SC-005", "ID-004"}
            )
            for site in self.spec["services"]:
                (place,) = db.execute(
                    "SELECT settlementId FROM services WHERE id = ?", (site,)
                ).fetchone()
                self.assertEqual(place, "ST-0271" if site == "TR-001" else "ST-0739")

    def test_each_leg_counts_people_once_and_keeps_pairs_together(self):
        original = copy.deepcopy(self.spec)
        for i in range(32):
            code = f"{i:05b}"
            result = model.play(self.spec, code)
            with self.subTest(code=code):
                self.assertEqual(result["run"], code)
                self.assertEqual(list(result["totals"]), list(self.spec["metrics"]))
                totals = result["totals"]
                rows = result["ledger"]
                self.assertEqual(totals["travellers"], 96)
                self.assertEqual(totals["bookings"], 76)
                self.assertEqual(
                    totals["bookings"] - totals["repeats"] + totals["unlisted"], 96
                )
                self.assertEqual(
                    totals["waiting"], totals["waiting_pyr"] + totals["waiting_harbour"]
                )
                self.assertEqual(
                    totals["first"] + totals["second"] + totals["waiting"], 96
                )
                self.assertEqual(totals["stock_days"] + totals["gap_days"], 10)
                self.assertEqual(
                    totals["stock_days"] + totals["reserve_days"],
                    (4 if code[0] == "0" else 2)
                    + (5 if code[2] == "0" else 3)
                    + (4 if code[4] == "0" else 0),
                )
                self.assertEqual(totals["lodged"], 24 if code[0] == "1" else 0)
                self.assertEqual(totals["second"] > 0, code[4] == "1")
                self.assertEqual(totals["held"], 6 if code[1] == "1" else 0)
                self.assertEqual(sum(r["pairs"] for r in rows), 17)
                self.assertEqual(
                    sum(r["waiting"] // 2 for r in rows if r["pairs"]),
                    totals["pairs_waiting"],
                )
                for col in ("bookings", "lodged", "first", "second", "waiting"):
                    self.assertEqual(sum(r[col] for r in rows), totals[col])
                for batch, row in zip(self.spec["batches"], rows, strict=True):
                    self.assertEqual(row["id"], batch["id"])
                    self.assertEqual(set(row), {"id", *self.spec["columns"]})
                    self.assertEqual(
                        row["first"] + row["second"] + row["waiting"], batch["count"]
                    )
                    for col in ("first", "second", "waiting"):
                        self.assertGreaterEqual(row[col], 0)
                        if batch["paired"]:
                            self.assertEqual(row[col] % 2, 0)
                    if code[1] == "0" and not batch["listed"]:
                        self.assertEqual(row["first"], 0)
                for stop in self.spec["places"]:
                    leg = [
                        (b, r)
                        for b, r in zip(self.spec["batches"], rows)
                        if b["at"] == stop
                    ]
                    holds = 0 if code[1] == "0" else sum(b["repeat"] for b, _ in leg)
                    self.assertLessEqual(
                        sum(r["first"] for _, r in leg) + holds,
                        32 if code[3] == "0" else 24,
                    )
                    self.assertLessEqual(sum(r["second"] for _, r in leg), 12)
                    for trip, capacity in (
                        ("first", 2 if code[3] == "0" else 6),
                        ("second", 2),
                    ):
                        pairs = sum(r[trip] // 2 for b, r in leg if b["paired"])
                        self.assertLessEqual(pairs, capacity + 4 * int(code[2]))
        self.assertEqual(self.spec, original)

    def test_later_supplies_cannot_erase_an_earlier_gap(self):
        island = model.play(self.spec, "00000")["totals"]
        beds = model.play(self.spec, "10000")["totals"]
        self.assertEqual((island["stock_days"], island["reserve_days"]), (10, 3))
        self.assertEqual((beds["stock_days"], beds["reserve_days"]), (9, 2))
        self.assertEqual(beds["lodged"] - island["lodged"], 24)

    def test_equipment_changes_who_boards_even_with_same_headcount(self):
        food = model.play(self.spec, "01000")["totals"]
        gear = model.play(self.spec, "01100")["totals"]
        self.assertEqual((food["first"], gear["first"]), (58, 58))
        self.assertEqual((food["pairs_waiting"], gear["pairs_waiting"]), (13, 5))
        self.assertEqual((food["stock_days"], gear["stock_days"]), (10, 9))
        extra = model.play(self.spec, "01101")["totals"]
        self.assertEqual((extra["waiting"], extra["pairs_waiting"]), (18, 0))
        self.assertEqual(extra["stock_days"], 7)

    def test_correcting_lists_and_visiting_hosts_reach_different_people(self):
        clear = model.play(self.spec, "00000")["totals"]
        visit = model.play(self.spec, "01000")["totals"]
        self.assertEqual((clear["waiting_harbour"], clear["waiting_pyr"]), (26, 14))
        self.assertEqual((visit["waiting_harbour"], visit["waiting_pyr"]), (30, 8))
        self.assertEqual((clear["unlisted_first"], visit["unlisted_first"]), (0, 12))

    def test_longer_transfers_trade_places_for_assisted_crossings(self):
        longer = model.play(self.spec, "01110")["totals"]
        self.assertEqual((longer["first"], longer["pairs_waiting"]), (42, 1))

    def test_receipts_never_depend_on_a_future_choice(self):
        receipts = {}
        for i in range(32):
            code = f"{i:05b}"
            result = model.play(self.spec, code)
            self.assertEqual(len(result["receipts"]), 4)
            for step, text in enumerate(result["receipts"], 1):
                self.assertEqual(receipts.setdefault(code[:step], text), text)

    def test_reject_inconsistent_manifests(self):
        for change in (
            {"count": 11},
            {"count": True},
            {"at": "ST-0739"},
            {"listed": False},
            {"repeat": -1},
            {"repeat": 14},
            {"beds": 14},
            {"paired": "yes"},
            {"id": "B"},
        ):
            spec = copy.deepcopy(self.spec)
            spec["batches"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                model.play(spec, "00000")
        for code in ("1000", "0111x", "000000"):
            with self.assertRaises(ValueError):
                model.play(self.spec, code)


if __name__ == "__main__":
    unittest.main()
