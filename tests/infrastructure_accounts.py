"""Cross-check January income, G2 homes, P1 events and independent I1 stress replays."""

from contextlib import closing
import csv
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_accounts as accounts  # noqa: E402

G2 = ROOT / "data/reference"
P1 = Path(os.environ.get("SOLMARA_POPULATION", ROOT / "data/population"))
COUNTRY = ROOT / "data/country"


def read(path, key):
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    data = {r[key]: r for r in rows}
    if len(data) != len(rows):
        raise ValueError(f"Duplicate {key}")
    return data


class Controls(unittest.TestCase):
    def test_whole_money_and_zero_are_distinct_from_missing_values(self):
        self.assertEqual(accounts.amount("0"), 0)
        self.assertEqual(accounts.amount("105"), 105)
        for text in ("", "1.5", "-1", "1,000", " 12"):
            with self.assertRaises(ValueError):
                accounts.amount(text)

    def test_a_household_member_cannot_substitute_for_the_named_beneficiary_or_director(
        self,
    ):
        data, _ = accounts.inputs(G2, P1)
        homes = accounts.residences(G2, data["people"])
        companies = {r["business_id"]: r for r in accounts.businesses(data)}
        for key, person in (("L-005", "P-005"), ("L-015", "P-024"), ("L-001", "P-002")):
            with self.subTest(key=key):
                source = data["livelihoods"][key]
                changed = data | {"livelihoods": {key: source | {"personId": person}}}
                with self.assertRaisesRegex(ValueError, key):
                    list(accounts.ledger(changed, homes, companies))

    def test_reject_inconsistent_budgets_even_when_the_total_balances(self):
        data, _ = accounts.inputs(G2, P1)
        homes = accounts.residences(G2, data["people"])
        companies = {r["business_id"]: r for r in accounts.businesses(data)}
        lines = {r["livelihood_id"]: r for r in accounts.ledger(data, homes, companies)}
        data["budgets"]["HH-0000001"]["closingFunds"] = "1699"
        data["budgets"]["HH-0000002"]["closingFunds"] = "591"
        with self.assertRaisesRegex(ValueError, "Closing funds differ for HH-0000001"):
            list(accounts.accounts(homes, data, lines))


class Accounts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir=os.environ.get("AGENT_SCRATCH"))
        cls.addClassCleanup(temp.cleanup)
        cls.out = Path(temp.name)
        cls.folder = cls.out / "accounts"
        cls.summary = accounts.build(G2, P1, cls.out)
        cls.ledger = read(cls.folder / "ledger.csv", "livelihood_id")
        cls.homes = read(cls.folder / "households.csv", "household_id")
        cls.businesses = read(cls.folder / "businesses.csv", "business_id")
        cls.runs = read(cls.folder / "stress.csv", "scenario")

    def test_story_ledger_and_programme_amounts(self):
        source = read(COUNTRY / "livelihoods.csv", "id")
        payments = read(P1 / "operations/payments.csv", "code")
        self.assertEqual(set(self.ledger), set(source))
        self.assertEqual(len(source), 16)
        for key, row in self.ledger.items():
            src = source[key]
            for a, b in (
                ("person_id", "personId"),
                ("household_id", "householdId"),
                ("source", "source"),
                ("receipts", "receipts"),
                ("work_costs", "workCosts"),
            ):
                self.assertEqual(row[a], src[b])
            self.assertEqual(
                int(row["net_receipts"]), int(src["receipts"]) - int(src["workCosts"])
            )
            self.assertEqual(row["door_id"], self.homes[row["household_id"]]["door_id"])
        self.assertEqual(self.ledger["L-003"]["person_id"], "")
        self.assertEqual(self.ledger["L-003"]["business_id"], "B-002")
        self.assertEqual(self.ledger["L-005"]["person_id"], "P-009")
        self.assertEqual(self.ledger["L-005"]["collector_id"], "P-005")
        for key, code in (("L-005", "CSG"), ("L-006", "OAP")):
            self.assertEqual(self.ledger[key]["receipts"], payments[code]["amount_xsl"])
        self.assertEqual(self.ledger["L-006"]["site_id"], "BK-006")
        for key in ("L-004", "L-007", "L-008", "L-011"):
            self.assertEqual(self.ledger[key]["site_id"], "")

    def test_january_controls_and_non_cash_exclusions(self):
        budgets = read(COUNTRY / "budgets.csv", "householdId")
        self.assertEqual(set(self.homes), set(budgets))
        self.assertEqual(len(self.homes), 9)
        for key, row in self.homes.items():
            budget = budgets[key]
            for src, dst in (
                ("openingFunds", "opening_funds"),
                ("ownFood", "own_food"),
                ("closingFunds", "closing_funds"),
                ("loanPayments", "loan_payments"),
            ):
                self.assertEqual(row[dst], budget[src])
            self.assertEqual(
                sum(int(row[k]) for k in ("cash", "bank_funds", "wallet_funds")),
                int(row["opening_funds"]),
            )
            receipts = sum(
                int(r["net_receipts"])
                for r in self.ledger.values()
                if r["household_id"] == key
            )
            self.assertEqual(receipts + int(budget["received"]), int(row["money_in"]))
            self.assertEqual(
                sum(
                    int(budget[k])
                    for k in (
                        "food",
                        "rent",
                        "utilities",
                        "transport",
                        "school",
                        "health",
                        "other",
                        "sent",
                        "loanPayments",
                    )
                ),
                int(row["money_out"]),
            )
        self.assertEqual(self.homes["HH-0000001"]["money_in"], "11000")
        self.assertEqual(self.homes["HH-0000005"]["net_enterprise"], "3000")
        self.assertEqual(self.homes["HH-0000005"]["own_food"], "800")
        self.assertEqual(sum(int(r["received"]) for r in self.homes.values()), 1800)
        self.assertEqual(sum(int(r["sent"]) for r in self.homes.values()), 1800)

    def test_g2_and_p1_match_each_story_home(self):
        with closing(
            sqlite3.connect((G2 / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
        ) as g:
            links = {
                k: (p, a, o)
                for k, p, a, o in g.execute(
                    "SELECT id,place_id,address_id,origin_id FROM household_links"
                )
            }
        with closing(
            sqlite3.connect(
                (P1 / "people.sqlite").resolve().as_uri() + "?mode=ro", uri=True
            )
        ) as p:
            people = {
                k: (d, b, u, n)
                for k, d, b, u, n in p.execute(
                    "SELECT household_id,door_id,building_id,unit_id,residents FROM households WHERE source='story'"
                )
            }
        self.assertEqual(set(links), set(self.homes))
        self.assertEqual(set(people), set(self.homes))
        for key, row in self.homes.items():
            self.assertEqual(
                links[key], (row["place_id"], row["address_id"], row["origin_id"])
            )
            self.assertEqual(
                people[key],
                (
                    row["door_id"],
                    row["building_id"],
                    row["unit_id"],
                    int(row["residents"]),
                ),
            )

    def test_proposed_business_and_future_hires_add_no_january_sales(self):
        self.assertEqual(len(self.businesses), 4)
        self.assertEqual(self.businesses["B-001"]["unit"], "Stall 12")
        self.assertEqual(self.businesses["B-002"]["owner_ids"], "P-005|P-006")
        proposed = self.businesses["B-003"]
        self.assertEqual(proposed["starting_status"], "proposed")
        self.assertEqual(proposed["owner_ids"], "")
        self.assertEqual(proposed["later_role_events"], "E-032|E-033")
        self.assertEqual(self.ledger["L-007"]["business_id"], "")
        company = self.businesses["B-004"]
        self.assertEqual(company["later_role_events"], "E-047")
        self.assertEqual(self.ledger["L-015"]["business_id"], "B-004")
        self.assertEqual(self.ledger["L-015"]["source"], "salary")
        self.assertEqual(self.ledger["L-016"]["business_id"], "")
        self.assertEqual(company["premises_id"], "PR-004")
        self.assertEqual(company["rule_ids"], "R-07|R-08")

    def test_disruptions_leave_independent_signed_balances(self):
        expected = dict(
            stall_sunk=-1150,
            stall_adjusted=1000,
            farm_late=-1010,
            grant_late=-10,
            transfer_delayed=-1020,
            ferry_cancelled=-2260,
            fish_sunk=3670,
            fish_avoided=7770,
            packing_lost=1850,
            kitchen_lost=12050,
            pharmacy_gap=34000,
        )
        self.assertEqual(
            {k: int(r["closing_funds"]) for k, r in self.runs.items()}, expected
        )
        for k, r in self.runs.items():
            base = self.homes[r["household_id"]]
            self.assertEqual(base["closing_funds"], r["baseline_closing_funds"])
            self.assertEqual(base["net_cash"], r["baseline_net_cash"])
            self.assertEqual(int(r["shortfall"]), max(0, -expected[k]))
            self.assertEqual(int(r["delta"]), expected[k] - int(base["closing_funds"]))
            self.assertEqual(
                int(r["money_in"]) - int(r["money_out"]), int(r["net_cash"])
            )
            self.assertEqual(int(r["opening_funds"]) + int(r["net_cash"]), expected[k])
            self.assertEqual(
                int(r["delta"]),
                -int(r["receipt_loss"])
                + int(r["cost_saved"])
                + int(r["expenses_saved"])
                - int(r["replacement_food"]),
            )
            self.assertEqual(r["loan_payments"], base["loan_payments"])
        for run in ("fish_sunk", "fish_avoided"):
            r = self.runs[run]
            self.assertEqual(
                (r["own_food"], r["food"], r["salary"]), ("0", "4600", "12500")
            )
        self.assertEqual(self.runs["ferry_cancelled"]["transport"], "0")
        self.assertEqual(self.runs["ferry_cancelled"]["own_food"], "800")
        self.assertEqual(self.runs["transfer_delayed"]["in_transit"], "1800")

    def test_cli_build_and_input_protection(self):
        self.assertEqual(
            self.summary, json.loads((self.folder / "summary.json").read_text())
        )
        replay = self.out / "replay"
        replay.mkdir()
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "scripts/infrastructure_accounts.py"),
                str(G2),
                str(P1),
                str(replay),
            ],
            check=True,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.stderr, "")
        for path in self.folder.iterdir():
            self.assertEqual(
                path.read_bytes(), (replay / "accounts" / path.name).read_bytes()
            )
        for dest in (self.out, G2, P1):
            with self.assertRaises(FileExistsError):
                accounts.build(G2, P1, dest)


if __name__ == "__main__":
    unittest.main()
