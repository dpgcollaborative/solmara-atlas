"""Exercise one fixed caseload, independently of the presentation."""

import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import emergency_build as build  # noqa: E402
import emergency_model as model  # noqa: E402


class Cyclone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((ROOT / "data/emergency/incident.json").read_text())
        cls.batches = cls.spec["batches"]

    def play(self, code, **changes):
        return model.play({**self.spec, **changes}, code)

    def test_town_and_field(self):
        town = self.play("00000")["totals"]
        field = self.play("11111")["totals"]
        self.assertEqual(town["packs"], 60)
        self.assertEqual(field["packs"], 60)
        self.assertEqual(town["packs_unregistered"], 0)
        self.assertEqual(field["packs_unregistered"], 26)
        self.assertEqual(town["clinic_slots"], 36)
        self.assertEqual(field["clinic_slots"], 12)
        self.assertEqual(field["heard"] - town["heard"], 64)
        self.assertEqual(town["corrected"], 26)
        self.assertEqual(field["corrected"], 21)
        self.assertEqual(town["sent"], 70)
        self.assertEqual(town["hosted_paid"], 10)
        self.assertEqual(field["sent"], 153)
        self.assertEqual(field["confirmed"], 79)
        self.assertEqual(field["usable_week"], 64)
        self.assertEqual(field["usable"], 153)
        self.assertEqual(field["roof_kits"], 0)
        self.assertEqual(town["roof_kits"], 40)

    def test_food_is_distinct_from_payment_and_gap_is_not_double_counted(self):
        town, staged = [self.play(code)["totals"] for code in ("00000", "10000")]
        self.assertEqual(town["neither"], 215)
        self.assertEqual(staged["neither"], 155)
        self.assertEqual(self.play("11111")["totals"]["neither"], 106)
        for i in range(32):
            run = self.play(f"{i:05b}")
            gap = 0
            for b, r in zip(self.batches, run["ledger"], strict=True):
                # All overlaps in the delivered scenario are unambiguous.
                self.assertTrue(
                    min(r["packs"], r["usable"]) == 0
                    or max(r["packs"], r["usable"]) == b["count"]
                )
                gap += max(0, b["count"] - r["packs"] - r["usable"])
            self.assertEqual(run["totals"]["neither"], gap)

    def test_fixed_freight_changes_no_payment(self):
        kits, trade = [self.play(code)["totals"] for code in ("11110", "11111")]
        self.assertEqual(kits["usable"], 82)
        self.assertEqual(kits["sent"], trade["sent"])
        self.assertEqual(trade["usable"] - kits["usable"], 71)

    def test_correction_needs_a_file_and_a_private_review(self):
        self.assertEqual(self.play("00100")["totals"]["corrected"], 0)
        self.assertEqual(self.play("01100")["totals"]["corrected"], 21)
        self.assertEqual(self.play("01000")["totals"]["corrected"], 26)

    def test_no_declaration_no_payment_even_for_hosted_applicants(self):
        east = self.play("00000", declared=["XS-040101"])
        self.assertEqual(east["totals"]["hosted_paid"], 0)
        self.assertEqual(east["totals"]["sent"], 60)
        none = self.play("11111", declared=[])
        self.assertEqual(none["totals"]["sent"], 0)
        self.assertEqual(none["totals"]["packs"], 60)

    def test_event_headroom_and_channel_limit(self):
        last = self.play("11111", already_committed=14999)["totals"]
        self.assertEqual((last["sent"], last["xsl"]), (1, 6000))
        self.assertEqual(
            self.play("11111", already_committed=15000)["totals"]["sent"], 0
        )
        self.assertEqual(self.play("01011")["totals"]["sent"], 154)
        with self.assertRaises(ValueError):
            self.play("11111", already_committed=-1)

    def test_malformed_inputs(self):
        for code in ["0", "01200", "000000"]:
            with self.assertRaises(ValueError):
                self.play(code)
        for key, value in [
            ("count", -2),
            ("count", 1.5),
            ("review", "default"),
            ("home", "XX"),
        ]:
            with self.assertRaises(ValueError, msg=key):
                self.play("11111", batches=[{**self.batches[0], key: value}])
        with self.assertRaises(ValueError):
            self.play("00000", batches=self.batches * 2)

    def test_all_paths_balance(self):
        for i in range(32):
            result = self.play(f"{i:05b}")
            t = result["totals"]
            self.assertEqual(t["households"], sum(b["count"] for b in self.batches))
            self.assertEqual(
                t["households"],
                t["approved"] + t["outstanding"] + t["no_registry"] + t["declined"],
            )
            self.assertEqual(
                t["appeals"], t["corrected"] + t["upheld"] + t["open_appeals"]
            )
            self.assertEqual(t["approved"], t["sent"] + t["waiting"])
            self.assertEqual(t["xsl"], 6000 * t["sent"])
            self.assertLessEqual(t["usable_week"], t["confirmed"])
            self.assertLessEqual(t["confirmed"], t["sent"])
            self.assertLessEqual(t["usable_week"], t["usable"])
            self.assertLessEqual(t["usable"], t["sent"])
            for row, batch in zip(result["ledger"], self.batches, strict=True):
                self.assertEqual(row["id"], batch["id"])
                self.assertTrue(0 <= row["sent"] <= batch["count"])
                if row["sent"]:
                    self.assertEqual(row["decision"], "approved")
                    self.assertNotEqual(batch["review"], "absent")
                self.assertLessEqual(row["packs"], batch["count"])
                self.assertLessEqual(row["roof_kits"], batch["roof_need"])


class Delivery(unittest.TestCase):
    def test_rebuild_matches_portable_copy(self):
        products = build.render()
        for path, content in products.items():
            self.assertEqual((ROOT / path).read_bytes(), content, str(path))
        data = ROOT / "data/emergency"
        with (data / "comparisons.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r["run"] for r in rows], [f"{i:05b}" for i in range(32)])
        self.assertEqual([int(rows[i]["packs_at_route_gap"]) for i in (0, 16)], [0, 60])
        self.assertEqual(rows[0]["sent"], rows[16]["sent"])
        self.assertEqual(rows[0]["packs"], rows[16]["packs"])
        self.assertEqual(rows[30]["kits_without_carriers"], "28")
        self.assertEqual(rows[31]["kits_without_carriers"], "0")
        geo = json.loads((data / "geography.json").read_text())
        approach = geo["approaches"]["LC-040105-03"]
        self.assertFalse(approach["rainy_vehicle"])
        self.assertAlmostEqual(approach["length_m"], 2665.67, places=2)
        self.assertIn(
            approach["id"], {f["properties"]["id"] for f in geo["map"]["features"]}
        )
        html = (ROOT / "emergency/index.html").read_text()
        self.assertNotIn("<script src", html)
        self.assertNotIn("fetch(", html)
        self.assertIn("155a704f2e835e3c", html)


if __name__ == "__main__":
    unittest.main()
