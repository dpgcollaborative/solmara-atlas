"""Check the G2 service scope and the exact A4 to M2 entrance handoff."""

from collections import defaultdict
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mobility_n_data  # noqa: E402
import service_journey_sites as destinations  # noqa: E402


class ServiceSites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = destinations.sites(ROOT / "data/reference")
        cls.by_id = {r["site_id"]: r for r in cls.rows}

    def test_only_explicit_offers(self):
        ids = [r["id"] for r in self.rows]
        self.assertEqual(ids, sorted(set(ids)))
        groups = defaultdict(set)
        for r in self.rows:
            self.assertEqual(r["id"], f"{r['category']}:{r['site_id']}")
            self.assertEqual(r["source"], "authored")
            self.assertTrue(all(isinstance(v, str) for v in r.values()))
            self.assertTrue(r["name"] and r["note"] and r["access"])
            self.assertEqual((r["days"], r["opens"], r["closes"]), ("", "", ""))
            groups[r["category"]].add(r["site_id"])
        self.assertEqual(
            groups,
            {
                "health": set(
                    "HC-001 HC-002 HF-005 HF-006 HF-007 HF-009 HF-013".split()
                ),
                "market": {"MK-001"},
                "payment": {"AT-001", "AT-002", "BK-006", "MM-001", "MM-002"},
                "shelter": {"SC-006"},
            },
        )
        self.assertEqual(self.by_id["BK-006"]["kind"], "bank-branch")
        self.assertIn("pension without an account", self.by_id["BK-006"]["note"])
        self.assertEqual(self.by_id["MM-001"]["kind"], "agent-shop")

    def test_payment_requires_explicit_withdrawals(self):
        for offer in ("Mobile money deposits and transfers", None):
            with (
                self.subTest(offer=offer),
                self.assertRaisesRegex(ValueError, "MM-002"),
            ):
                destinations._validate([dict(self.by_id["MM-002"], services=offer)])

    def test_co_located_services_have_distinct_entrances(self):
        hall, machine = self.by_id["MK-001"], self.by_id["AT-002"]
        self.assertEqual(hall["building_id"], machine["building_id"])
        self.assertEqual(
            (hall["door_id"], machine["door_id"]), ("D-0516-10948", "D-0516-10948X")
        )
        self.assertNotEqual(hall["address_id"], machine["address_id"])
        shelter = self.by_id["SC-006"]
        self.assertEqual(shelter["door_id"], "D-0271-07654X")
        self.assertEqual(shelter["access_point"], "shelter")
        self.assertIn("cyclone", shelter["note"])

    def test_every_entrance_is_in_the_correct_m2_settlement(self):
        grouped = defaultdict(list)
        for r in self.rows:
            grouped[r["place_id"]].append(r)
        for key, rows in grouped.items():
            place = mobility_n_data.load(ROOT / "data/mobility-national", key)
            doors = {d[1]: d[5] for d in place["doors"]}
            for row in rows:
                self.assertEqual(doors[row["door_id"]], row["building_id"])

    def test_join_must_be_unique_and_complete(self):
        site = self.by_id["MK-001"]
        with self.assertRaisesRegex(ValueError, "MK-001"):
            destinations._validate([site, site])
        for key in ("address_id", "door_id", "building_id"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "MK-001"):
                destinations._validate([dict(site, **{key: None})])


if __name__ == "__main__":
    unittest.main()
