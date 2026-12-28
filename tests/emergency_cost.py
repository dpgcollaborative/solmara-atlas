"""Cross-check the access, affordability and service exercise boundaries."""

import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/emergency"
sys.path.insert(0, str(ROOT / "scripts"))
import emergency_cost as cost  # noqa: E402


class Affordability(unittest.TestCase):
    def test_two_constraints_and_a_missing_cost(self):
        complete = {"need": 150, "total": 500}
        for cash, margin, status in [
            (150, 500, "fits"),
            (149, 500, "cash"),
            (150, 499, "month"),
            (149, 499, "both"),
        ]:
            result = cost.assess(
                complete,
                dict(cash=cash, opening=600, income=6500, spending=7100 - margin),
            )
            self.assertEqual(result["test"], status)
        self.assertEqual(
            cost.assess(None, {}), dict(test="unpriced", gap=None, balance=None)
        )

    def test_wrong_outward_route_rejected(self):
        trip = {
            "status": "unknown",
            "arrival": 123,
            "seconds": 120,
            "window": "in_session",
            "legs": [],
        }
        with self.assertRaisesRegex(ValueError, "outward"):
            cost.check_outward(trip, dict(trip, arrival=124))

    def test_wrong_release_rejected(self):
        with self.assertRaisesRegex(ValueError, "manifest"):
            cost.verify_package(ROOT / "data/regional-access")


class Examples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((DATA / "affordability.json").read_text())
        cls.cases = cls.data["cases"]
        cls.budgets = {b["id"]: b for b in cls.data["budgets"]}

    def route(
        self, slug, stage="response", variant="base", target="service", profile="walk"
    ):
        return self.cases[slug]["/".join((target, stage, profile, variant))]

    def test_every_journey_and_alternative(self):
        self.assertEqual(set(self.cases), {"cyclone", "drought", "ash", "slope"})
        self.assertEqual(self.data["manifest_sha256"], cost.K1)
        self.assertEqual(self.data["access_sha256"], cost.digest(DATA / "access.json"))
        counts = {}
        for slug, cases in self.cases.items():
            self.assertEqual(len(cases), 32 if slug == "slope" else 16)
            for key, trip in cases.items():
                if key.startswith("service/"):
                    counts[trip["status"]] = counts.get(trip["status"], 0) + 1
                if trip["status"] != "complete":
                    self.assertIsNone(trip["plans"])
                    continue
                for party, plans in trip["plans"].items():
                    base = plans["none"]
                    refund, voucher = plans["refund"], plans["voucher"]
                    self.assertEqual(refund["need"], base["need"])
                    self.assertEqual(refund["net"], voucher["net"])
                    self.assertEqual(
                        voucher["relief"] * (2 if party == "pair" else 1), base["fares"]
                    )
                    for plan in plans.values():
                        self.assertEqual(plan["total"], plan["net"] + plan["lost"])
                        self.assertEqual(
                            plan["net"],
                            plan["fares"]
                            - plan["relief"]
                            + sum(plan[k] for k in ("food", "lodging", "fees", "care")),
                        )
                        running = peak = 0
                        for e in plan["events"]:
                            running += e["amount"]
                            peak = max(peak, running)
                        self.assertEqual((peak, running), (plan["need"], plan["net"]))
        self.assertEqual(
            counts, dict(complete=22, outbound_unavailable=40, activation_unknown=2)
        )

    def test_clinic_needs_a_full_session(self):
        a = self.route("cyclone")
        b = self.route("cyclone", variant="alt")
        self.assertEqual([a["nights"], b["nights"]], [1, 0])
        self.assertEqual(
            [v["plans"]["solo"]["none"]["need"] for v in (a, b)], [380, 130]
        )
        self.assertEqual(a["plans"]["solo"]["host"]["need"], 130)
        self.assertIsNone(self.route("cyclone", "shock")["plans"])

    def test_market_no_fare_still_costs_work(self):
        self.assertTrue(self.route("drought", "works", profile="chair")["local_help"])
        self.assertIsNone(self.route("drought", profile="chair")["local_help"])
        arm = self.route("drought", "shock")["plans"]["solo"]
        self.assertEqual(
            [arm["none"][k] for k in ("fares", "need", "total")], [0, 0, 300]
        )
        self.assertEqual(arm["leave"]["total"], 0)
        self.assertEqual(arm["voucher"]["total"], 300)
        self.assertEqual(self.route("drought", variant="alt")["nights"], 1)
        self.assertEqual(
            self.route("drought", profile="chair")["status"], "outbound_unavailable"
        )

    def test_refund_cannot_finance_boarding(self):
        trip = self.route("ash")
        costs = trip["plans"]["solo"]
        results = [
            cost.assess(costs[k], self.budgets["limited"])
            for k in ("none", "voucher", "refund")
        ]
        self.assertEqual([r["gap"] for r in results], [290, 0, 290])
        self.assertEqual([r["balance"] for r in results], [360, 720, 720])
        self.assertEqual(trip["plans"]["pair"]["voucher"]["need"], 580)
        self.assertEqual(self.route("ash", variant="alt")["nights"], 1)
        self.assertIsNone(self.route("ash", "shock")["outward"])

    def test_stop_cannot_stand_in_for_shelter(self):
        hall = self.route("slope", variant="alt")
        self.assertEqual(hall["status"], "activation_unknown")
        self.assertEqual(hall["outward"], 10)
        self.assertIsNone(hall["plans"])
        stop = self.route("slope", variant="alt", target="stop")
        self.assertEqual(stop["plans"]["solo"]["none"]["need"], 380)
        self.assertEqual(stop["nights"], 1)
        self.assertIsNone(self.route("slope", target="stop")["plans"])

    def test_csv_has_unique_complete_keys_and_blank_unknown_costs(self):
        catalog = json.loads((DATA / "catalog.json").read_text())
        with (DATA / catalog["affordability"]["comparisons"]).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 80 * 2 * 5 * 4)
        keys = set()
        for row in rows:
            if row["exercise"] == "ash" and row["status"] == "complete":
                self.assertEqual(
                    row["outward"], "360" if row["party"] == "pair" else "180"
                )
            if row["status"] == "activation_unknown":
                self.assertEqual(
                    row["outward"], "20" if row["party"] == "pair" else "10"
                )
            keys.add(
                tuple(
                    row[k]
                    for k in (
                        "exercise",
                        "target",
                        "stage",
                        "profile",
                        "variant",
                        "party",
                        "policy",
                        "budget",
                    )
                )
            )
            if row["status"] != "complete":
                self.assertEqual(row["test"], "unpriced")
                self.assertTrue(
                    all(not row[k] for k in ["total", "need", "gap", "balance"])
                )
        self.assertEqual(len(keys), len(rows))
