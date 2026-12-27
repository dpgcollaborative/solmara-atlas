"""Cross-check the shared register against both independent source families."""

import unittest
from collections import Counter
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import population_households as ph
import infrastructure_sites as ins


class Calendar(unittest.TestCase):
    def test_hours(self):
        shop = dict(days="123456", opens="08:30", closes="15:05")
        self.assertTrue(ins.operating(shop, 6, 510))
        self.assertFalse(ins.operating(shop, 7, 510))
        self.assertFalse(ins.operating(shop, 5, 509.99))
        self.assertFalse(ins.operating(shop, 2, 905))
        self.assertFalse(ins.operating(dict(days="", opens="", closes=""), 2, 600))
        for change in (
            dict(days="20"),
            dict(opens="09:98"),
            dict(closes="08:29"),
            dict(opens="24:00"),
            dict(days="112"),
        ):
            with self.assertRaises(ValueError):
                ins.operating(shop | change, 5, 600)


class Inventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = ph.selected()
        cls.p = ph.ROOT / "data/population"
        cls.rows = list(ph.read_csv(OUT / "sites.csv"))
        cls.sites = {r["site_id"]: r for r in cls.rows}
        cls.offers = list(ph.read_csv(OUT / "offerings.csv"))

    def test_membership(self):
        self.assertEqual(len(self.rows), len(self.sites))
        expected = {
            (r["district_code"], r["service"]): int(r["planned"])
            for r in ph.read_csv(self.p / "inventory/district_supply.csv")
        }
        actual = Counter(
            (self.sites[r["site_id"]]["district_code"], r["service"])
            for r in self.offers
            if r["district_control"] == "1"
        )
        self.assertEqual(Counter(expected), actual)
        self.assertEqual(sum(actual.values()), 2334)
        self.assertEqual(sum(r["service"] == "markets" for r in self.offers), 44)
        self.assertEqual(
            {r["service"] for r in self.offers if r["site_id"] == "SC-005"},
            {"primarySchools", "secondarySchools"},
        )
        self.assertEqual(
            len({(r["site_id"], r["service"]) for r in self.offers}), len(self.offers)
        )
        self.assertEqual(set(self.sites), {r["site_id"] for r in self.offers})

    def test_preserve_profiles(self):
        src = list(ph.read_csv(self.p / "inventory/sites.csv"))
        self.assertEqual(
            {s["site_id"] for s in src},
            {s["site_id"] for s in self.rows if s["source"] == "authored"},
        )
        for r in src:
            s = self.sites[r["site_id"]]
            for k in (
                "place_id",
                "district_code",
                "name",
                "kind",
                "operator",
                "services",
                "address_id",
                "building_id",
                "access",
                "shelter_address_id",
            ):
                self.assertEqual(r[k], s[k], (r["site_id"], k))
            self.assertEqual(s["stop_id"], s["site_id"])
            self.assertEqual(s["position"], "entrance")
        self.assertEqual(
            self.sites["AT-002"]["building_id"], self.sites["MK-001"]["building_id"]
        )
        self.assertNotEqual(
            self.sites["AT-002"]["door_id"], self.sites["MK-001"]["door_id"]
        )
        self.assertTrue(self.sites["SC-006"]["shelter_address_id"])

    def test_proxy_locations(self):
        with closing(ph.open_db(self.g / "addresses/addresses.gpkg")) as db:
            hosts = {
                r[0]: r[1:]
                for r in db.execute("""SELECT d.id,d.place_id,d.use,coalesce(u.id,''),d.site_id,d.elevation_m FROM doors d
              LEFT JOIN address_units u ON d.id=u.door_id AND u.kind='shop' WHERE d.use IN ('mixed','office')""")
            }
            occupied = {
                r[0]
                for r in db.execute("""SELECT distinct u.door_id FROM address_units u LEFT JOIN premises p ON p.unit_id=u.id
                LEFT JOIN occupancy o ON o.unit_id=u.id WHERE p.id is not null or o.source='story'""")
            }
        used = set()
        for r in self.rows:
            if r["source"] == "authored":
                continue
            self.assertFalse(r["address_id"] or r["building_id"])
            if r["position"] == "centre":
                self.assertFalse(r["edge_id"] or r["door_id"] or r["unit_id"])
                self.assertEqual(r["stop_id"], r["place_id"])
                continue
            self.assertIn(r["position"], {"office", "shop"})
            self.assertFalse(r["stop_id"])
            d = r["door_id"]
            self.assertNotIn(d, occupied)
            place, use, u, s, elev = hosts[d]
            self.assertEqual(r["place_id"], place)
            self.assertFalse(s)
            self.assertIsNotNone(elev)
            if use == "mixed":
                self.assertTrue(u)
                self.assertEqual(r["unit_id"], u)
            else:
                self.assertTrue(
                    r["kind"] == "bank-branch"
                    or (r["kind"] == "atm" and r["host_site_id"]),
                    r["site_id"],
                )
            if r["kind"] in ("bank-branch", "atm"):
                self.assertEqual(r["dry_vehicle"], "1")
                self.assertLessEqual(float(r["approach_m"]), 150.01)
            if r["host_site_id"]:
                self.assertEqual(r["kind"], "atm")
                self.assertEqual(d, self.sites[r["host_site_id"]]["door_id"])
            else:
                self.assertNotIn(d, used)
                used.add(d)
        self.assertEqual(len(used), 1029)

    def test_school_stock(self):
        count = Counter()
        for item in self.offers:
            pid = self.sites[item["site_id"]]["place_id"]
            if item["band"]:
                count[pid, "primary" if item["band"] == "primary" else "secondary"] += 1
                count[pid, "upper"] += int(item["band"] == "lower_upper")
        for r in ph.read_csv(self.p / "schools/places.csv"):
            for key in ["primary", "secondary", "upper"]:
                self.assertEqual(count[r["place_id"], key], int(r[key + "_offerings"]))


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
