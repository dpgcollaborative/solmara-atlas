"""Exercise I1 settlement allocation and compare its offers with P1 and G2."""

from collections import Counter
from contextlib import closing
import csv
import json
import os
import shutil
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data/reference"
POPULATION = Path(os.environ.get("SOLMARA_POPULATION", ROOT / "data/population"))
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_banks as banks  # noqa: E402


def rows(path):
    with path.open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src))


class Operations(unittest.TestCase):
    def test_hours_use_local_iso_days_and_exclusive_close(self):
        shop = dict(days="123456", opens="07:00", closes="18:00")
        self.assertFalse(banks.is_open(shop, 1, "06:59"))
        self.assertTrue(banks.is_open(shop, 6, "07:00"))
        self.assertFalse(banks.is_open(shop, 6, "18:00"))
        self.assertFalse(banks.is_open(shop, 7, "12:00"))

    def test_failed_float_and_failed_cash_are_opposite_constraints(self):
        agent = dict(service="moneyAgents", cash_in=1, cash_out=1)
        self.assertEqual(banks.functions(agent, "empty_till"), (True, False))
        self.assertEqual(banks.functions(agent, "empty_float"), (False, True))
        self.assertEqual(banks.functions(agent, "mobile_loss"), (False, False))
        atm = dict(service="atms", cash_out=1, cash_in="")
        self.assertEqual(banks.functions(atm, "empty_atm"), (False, False))
        self.assertEqual(banks.functions(atm, "empty_till"), (False, True))

    def test_even_an_extension_needs_a_spare_shop(self):
        place = dict(shops=1, power="grid", mobile="reliable-4g", outdoor="stronger")
        self.assertFalse(banks.eligible(place, "moneyAgents", "extension"))
        place.update(shops=2, mobile="unknown")
        self.assertFalse(banks.eligible(place, "moneyAgents", "balanced"))
        self.assertTrue(banks.eligible(place, "moneyAgents", "extension"))
        place.update(mobile="patchy-4g", power="local-solar")
        self.assertTrue(banks.eligible(place, "moneyAgents", "balanced"))
        self.assertFalse(banks.eligible(place, "atms", "balanced"))

    def test_a_missing_host_cannot_be_filled_from_another_district(self):
        with self.assertRaisesRegex(ValueError, "XS-0101.*bankBranches"):
            banks.allocate("XS-0101", {}, {"bankBranches": 1}, [], "balanced")


class SettlementBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir=os.environ.get("AGENT_SCRATCH"))
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.folder = cls.root / "banks"
        banks.build(REFERENCE, POPULATION, cls.root)
        cls.summary = json.loads((cls.folder / "summary.json").read_text())
        cls.sites = rows(cls.folder / "sites.csv")
        cls.index = {r["site_id"]: r for r in cls.sites}
        cls.places = rows(cls.folder / "places.csv")
        cls.screens = {
            (r["plan"], r["screen"]): r for r in rows(cls.folder / "comparisons.csv")
        }
        cls.quota = {
            (r["district_code"], r["service"]): int(r["planned"])
            for r in rows(POPULATION / "inventory/district_supply.csv")
            if r["service"] in ("atms", "bankBranches", "moneyAgents")
        }

    def test_every_quota_includes_examples(self):
        self.assertEqual(len(self.sites), 1147)
        self.assertEqual(len(self.index), len(self.sites))
        self.assertEqual(len(self.quota), 36)
        self.assertEqual(
            Counter((r["district_code"], r["service"]) for r in self.sites),
            self.quota,
        )
        expected = {
            r["site_id"]: r
            for r in rows(POPULATION / "inventory/sites.csv")
            if r["category"] == "finance"
        }
        self.assertEqual(
            {r["site_id"] for r in self.sites if r["source"] == "authored"},
            set(expected),
        )
        self.assertEqual(len(expected), 11)
        for key, example in expected.items():
            for field in (
                "place_id",
                "name",
                "kind",
                "operator",
                "services",
                "access",
                "address_id",
                "building_id",
            ):
                self.assertEqual(self.index[key][field], example[field])

    def test_keep_market_pension_and_partial_functions_distinct(self):
        self.assertEqual(self.index["BK-006"]["counter_pension"], "1")
        self.assertEqual(sum(bool(r["counter_pension"]) for r in self.sites), 1)
        self.assertTrue(banks.is_open(self.index["AT-002"], 6, "10:00"))
        self.assertEqual(self.index["AT-002"]["cash_out"], "1")
        self.assertEqual(self.index["AT-002"]["cash_in"], "")
        self.assertEqual(self.index["MM-002"]["cash_in"], "")
        self.assertEqual(self.index["MM-003"]["cash_out"], "")
        self.assertEqual(self.index["MM-003"]["transfer"], "1")
        self.assertEqual(self.index["BK-001"]["cash_in"], "")
        for key in ("BK-001", "BK-006"):
            self.assertTrue(self.index[key]["special_hours"])

    def test_wallet_payout_uses_only_withdrawal_agents_in_the_open_window(self):
        cashiers = [
            s
            for s in self.sites
            if s["service"] == "moneyAgents"
            and s["cash_out"] == "1"
            and banks.is_open(s, 2, "09:00")
        ]
        self.assertEqual(len(cashiers), 635)
        self.assertEqual(
            {s["site_id"] for s in cashiers if s["operator"] == "NMM"},
            {"MM-001", "MM-002"},
        )
        for s in cashiers:
            self.assertEqual(
                set(s["requires"].split("|")),
                {"staff", "charged_device", "mobile_link", "wallet"},
            )
            self.assertEqual(s["cash_out_requires"], "cash")
            self.assertEqual(s["cash_in_requires"], "e_float" if s["cash_in"] else "")

    def test_co_locations_have_one_parent_and_count_once_for_capacity(self):
        shared = set()
        counts = Counter()
        for row in self.sites:
            self.assertRegex(row["days"], r"^12345(6(7)?)?$")
            self.assertLess(row["opens"], row["closes"])
            if row["source"] == "authored":
                continue
            self.assertRegex(row["site_id"], r"^I1-(AT|BK|MM)-\d{4}-\d{3}$")
            self.assertFalse(row["address_id"] or row["building_id"] or row["operator"])
            if row["host_site_id"]:
                host = self.index[row["host_site_id"]]
                self.assertEqual((row["kind"], row["host_type"]), ("atm", "branch"))
                self.assertEqual(
                    (host["source"], host["kind"]), ("scenario", "bank-branch")
                )
                self.assertEqual(host["place_id"], row["place_id"])
                self.assertNotIn(host["site_id"], shared)
                shared.add(host["site_id"])
            else:
                counts[row["place_id"]] += 1
        self.assertEqual(len(shared), 107)
        with closing(
            sqlite3.connect(
                f"file:{REFERENCE}/addresses/addresses.gpkg?mode=ro", uri=True
            )
        ) as db:
            shops = dict(
                db.execute("""
                SELECT d.place_id,count(distinct d.id)
                FROM doors d JOIN address_units u ON d.id=u.door_id
                WHERE u.kind='shop' AND d.use='mixed' AND d.site_id IS NULL
                  AND d.id NOT IN (SELECT door_id FROM address_units
                       WHERE id IN (SELECT unit_id FROM occupancy WHERE source='story'
                                    UNION SELECT unit_id FROM premises))
                GROUP BY 1
            """)
            )
        self.assertEqual(sum(shops.values()), 10360)
        self.assertEqual(
            {r["place_id"]: int(r["shops"]) for r in self.places if int(r["shops"])},
            shops,
        )
        for place, n in counts.items():
            self.assertLess(n, shops[place])
        self.assertEqual(self.summary["new_hosts"], sum(counts.values()))

    def test_the_same_road_door_cannot_host_two_bank_counters(self):
        used = Counter(
            r["place_id"]
            for r in self.sites
            if r["source"] == "scenario"
            and r["service"] != "moneyAgents"
            and not r["host_site_id"]
        )
        self.assertEqual(sum(used.values()), 396)
        with closing(
            sqlite3.connect(f"file:{REFERENCE}/solmara.gpkg?mode=ro", uri=True)
        ) as db:
            db.execute(
                "ATTACH DATABASE ? AS a",
                ((REFERENCE / "addresses/addresses.gpkg").as_uri() + "?mode=ro",),
            )
            supply = {
                k: (dry, rain)
                for k, dry, rain in db.execute("""
                    SELECT d.place_id, count(distinct d.id),
                           count(distinct d.id) FILTER (WHERE e.rainy_vehicle=1)
                    FROM a.doors d JOIN a.address_units u ON d.id=u.door_id
                    JOIN a.walks w ON w.door_id=d.id JOIN net_edges e ON w.edge_id=e.id
                    WHERE d.use='mixed' AND u.kind='shop' AND d.site_id IS NULL
                      AND e.dry_vehicle=1 AND w.distance_m<=150
                      AND u.id NOT IN (SELECT unit_id FROM a.premises)
                    GROUP BY 1
                """)
            }
        shortfalls = {k: n for k, n in used.items() if n > supply.get(k, (0, 0))[0]}
        self.assertFalse(shortfalls)
        for r in self.places:
            key = r["place_id"]
            n = int(r["new_road_hosts"])
            if r["plan"] == "balanced":
                self.assertEqual(n, used[key])
            dry, rain = supply.get(key, (0, 0))
            self.assertEqual((int(r["dry_shop"]), int(r["rainy_shop"])), (dry, rain))
            self.assertLessEqual(n, dry)
            self.assertEqual(int(r["rainy_shortfall"]), max(0, n - rain))

    def test_settlement_alternatives_preserve_supply_and_show_unknowns(self):
        assigned = Counter((r["place_id"], r["service"]) for r in self.sites)
        for plan in ("balanced", "hubs", "spread", "extension"):
            totals = Counter()
            subset = [r for r in self.places if r["plan"] == plan]
            self.assertEqual(len(subset), 415)
            self.assertEqual(len({r["place_id"] for r in subset}), 415)
            for place in subset:
                self.assertLessEqual(
                    int(place["new_hosts"]), max(int(place["shops"]) - 1, 0)
                )
                for service in ("bankBranches", "atms", "moneyAgents"):
                    n = int(place[service])
                    totals[place["district_code"], service] += n
                    if plan == "balanced":
                        self.assertEqual(assigned[place["place_id"], service], n)
                    if plan != "extension" and place["zone"] in (
                        "remote-highland",
                        "outer-island",
                    ):
                        self.assertEqual(n, 0)
            self.assertEqual(totals, self.quota)

        def local(plan):
            return int(self.screens[plan, "weekday"]["cash_out_places"])

        self.assertLess(local("hubs"), local("balanced"))
        self.assertLess(local("balanced"), local("spread"))
        self.assertLess(local("spread"), local("extension"))
        self.assertGreater(
            int(self.screens["extension", "weekday"]["remote_cash_out_residents"]), 0
        )

    def test_site_loss_and_function_loss_have_different_effects(self):
        def n(screen, field):
            return int(self.screens["balanced", screen][field])

        self.assertEqual(n("weekday", "open_sites"), 1147)
        self.assertEqual(n("weekday", "two_way_sites"), 741)
        self.assertEqual(n("weekday", "cash_out_hosts"), 1034)
        self.assertGreater(n("weekday", "one_host_places"), 0)
        self.assertLess(
            n("strong_mobile", "cash_out_places"), n("weekday", "cash_out_places")
        )
        self.assertEqual(
            int(
                self.screens["extension", "no_extension_links"][
                    "remote_cash_out_residents"
                ]
            ),
            0,
        )
        self.assertEqual(n("empty_till", "open_sites"), 1147)
        self.assertEqual(
            n("weekday", "cash_out_sites") - n("empty_till", "cash_out_sites"), 635
        )
        self.assertEqual(
            n("weekday", "cash_in_sites") - n("empty_float", "cash_in_sites"), 635
        )
        self.assertEqual(
            n("weekday", "cash_out_sites") - n("empty_atm", "cash_out_sites"), 398
        )
        self.assertGreater(
            n("weekday", "cash_out_residents"), n("empty_till", "cash_out_residents")
        )
        self.assertLess(n("sunday", "open_sites"), n("weekday", "open_sites"))

    def test_refuse_unmatched_population_before_writing(self):
        test = self.root / "mismatch"
        pop = test / "population"
        (pop / "inventory").mkdir(parents=True)
        for name in (
            "population.json",
            "inventory/sites.csv",
            "inventory/district_supply.csv",
            "places.csv",
        ):
            shutil.copyfile(POPULATION / name, pop / name)
        (pop / "SHA256SUMS").write_text("", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "P1 input"):
            banks.build(REFERENCE, pop, test)
        self.assertFalse((test / "banks").exists())

    def test_deterministic_replay_and_refuse_overwrite(self):
        with self.assertRaises(FileExistsError):
            banks.build(REFERENCE, POPULATION, self.root)
        second = self.root / "again"
        second.mkdir()
        replay = subprocess.run(
            [
                sys.executable,
                "-B",
                ROOT / "scripts/infrastructure_banks.py",
                REFERENCE,
                POPULATION,
                second,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(replay.stderr, "")
        self.assertIn("1147", replay.stdout)
        for path in self.folder.iterdir():
            self.assertEqual(
                path.read_bytes(), (second / "banks" / path.name).read_bytes()
            )


if __name__ == "__main__":
    unittest.main()
