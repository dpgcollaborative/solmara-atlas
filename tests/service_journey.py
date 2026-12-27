"""Regression tests for real M2 journeys and arrival conditions."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import service_journey as sj  # noqa: E402
import service_journey_build as build  # noqa: E402
import service_journey_regional as regional  # noqa: E402


class Journey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m2 = ROOT / "data/mobility-national"
        ref = ROOT / "data/reference"
        cls.network = regional.build(ref)
        cls.sites = build.inventory(ref, inventory)
        cls.base = dict(folder=cls.m2, network=cls.network, sites=cls.sites)

    def trip(self, site, place="ST-0516", door="D-0516-10584", **args):
        return sj.journey(**self.base, place=place, door=door, site_id=site, **args)

    def test_inventory(self):
        self.assertEqual(len(self.sites), 1288)
        self.assertEqual(len({s["site_id"] for s in self.sites}), 1288)
        self.assertEqual(sum(not s["door_id"] for s in self.sites), 138)
        self.assertEqual(sum(s["category"] == "shelter" for s in self.sites), 1)

    def test_market(self):
        t = self.trip("MK-001", profile="chair")
        self.assertEqual(t["status"], "blocked")
        self.assertIsNone(t["seconds"])
        self.assertIsNone(sj.feature(t)["geometry"])
        t = self.trip("MK-001", profile="chair", proposal=True)
        self.assertEqual(t["status"], "assistance")
        self.assertAlmostEqual(t["seconds"], 746.2165, places=3)
        self.assertEqual(t["destination_door"], "D-0516-10948")
        self.assertEqual(self.trip("AT-002")["destination_door"], "D-0516-10948X")
        self.assertEqual(len(t["legs"]), 1)

    def test_centre(self):
        s = self.trip("I1-MK-ST-0012")
        self.assertEqual(s["status"], "unknown")
        self.assertIsNone(s["seconds"])
        self.assertGreater(s["mapped_seconds"], 0)
        self.assertFalse(s["destination_door"])
        self.assertIsNone(sj.feature(s)["geometry"])

    def test_shelter(self):
        t = self.trip("SC-006")
        self.assertEqual(t["destination_door"], "D-0271-07654X")
        self.assertEqual(t["window"], "activation_unknown")
        self.assertEqual([r["kind"] for r in t["legs"]], ["local", "regional", "local"])
        self.assertEqual(t["status"], "unknown")

    def test_temporary_site(self):
        from service_journey_shelter import shelters

        camps = shelters(ROOT / "data/reference", self.m2)
        t = sj.journey(
            self.m2, self.network, camps, "ST-0904", "D-0904-100702", "SITE-ST-0904"
        )
        self.assertEqual(t["status"], "unknown")
        self.assertEqual(t["legs"][-1]["kind"], "approach")
        self.assertIsNone(t["seconds"])
        self.assertTrue(t["mapped_seconds"] > 0)
        self.assertIsNone(sj.feature(t)["geometry"])
        self.assertIsInstance(t["legs"][0]["target_label"], str)
        for back in (False, True):
            remote = sj.journey(
                self.m2,
                self.network,
                camps,
                "ST-0516",
                "D-0516-10584",
                "SITE-ST-0904",
                back=back,
            )
            segment = remote["legs"][1 if back else -2]
            self.assertEqual(segment["door_id"], "")
            self.assertEqual(
                segment["direction"], "junction_to_stop" if back else "stop_to_junction"
            )
            self.assertEqual(
                segment["junction_node"],
                next(c["node"] for c in camps if c["site_id"] == "SITE-ST-0904"),
            )

    def test_island(self):
        args = ("HC-001", "ST-0739", "D-0739-16145")
        for kw in [
            dict(mode="walk"),
            dict(weather="storm"),
            dict(closed=["FR-02", "FR-01"]),
        ]:
            t = self.trip(*args, **kw)
            self.assertEqual(t["status"], "disconnected")
            self.assertIsNone(t["seconds"])
        t = self.trip(*args)
        self.assertTrue(t["legs"][1]["ferries"])
        self.assertEqual(t["status"], "unknown")

    def test_direction(self):
        a = self.trip("HC-001")
        b = self.trip("HC-001", back=True)
        self.assertEqual(a["status"], b["status"])
        self.assertEqual(a["legs"][0]["xy"][0], b["legs"][0]["xy"][-1])
        self.assertNotEqual(a["seconds"], b["seconds"])
        self.assertEqual(b["window"], "return")
        self.assertEqual(self.trip("HC-001", door="D-0516-10749")["seconds"], 0)

    def test_calendar(self):
        site = dict(category="market", days="1", opens="08:00", closes="12:00")
        self.assertEqual(sj.window(site, 7, 1439, 8 * 3600 + 60), "in_session")
        self.assertEqual(sj.window(site, 1, 11 * 60, 3600), "outside_session")
        self.assertEqual(
            sj.window(dict(site, special_hours="early_ferry_days"), 1, 420, 300),
            "early_opening_unknown",
        )
        self.assertEqual(sj.window(site, 1, 11 * 60, None), "no_arrival")
        with self.assertRaises(ValueError):
            self.trip("BK-001")
        with self.assertRaises(ValueError):
            self.trip("AT-002", door="missing")


if __name__ == "__main__":
    inventory = Path(sys.argv.pop(1))
    unittest.main()
