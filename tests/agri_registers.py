"""Exercise the agriculture release on the actual land extract and modified inputs."""

import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import agri_registers as ag  # noqa: E402

LAND = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else ROOT / "data/agriculture/land"


class Registers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = ag.sources(ROOT / "data", ROOT / "agriculture", LAND)
        cls.result = ag.prepare(cls.src)

    def test_paddy_joint_and_fallow(self):
        rows = {r["statement"]: r for r in self.result["ledger"]}
        self.assertEqual(
            len(
                [
                    r
                    for r in rows.values()
                    if r["season"] == "dry-2025" and r["field"] == "MV-0373"
                ]
            ),
            1,
        )
        self.assertEqual(rows["S01"]["operators"], "F01|F02")
        self.assertEqual(rows["S01"]["unharvested_m2"], 4200)
        self.assertEqual(rows["S01"]["estimate_kg"], 2640)
        self.assertEqual(rows["S03"]["state"], "fallow")
        self.assertEqual(rows["S03"]["estimate_kg"], "")
        self.assertEqual(rows["S03"]["sown_m2"], 0)
        self.assertEqual(rows["S04"]["estimate_kg"], "")
        self.assertEqual(rows["S04"]["unharvested_m2"], "")
        self.assertEqual(rows["S04"]["operators"], "F03")
        self.assertEqual(rows["S08"]["operators"], "F04")

    def test_queue_and_native_exclusion(self):
        cases = {r["statement"]: r["reason"] for r in self.result["review"]}
        self.assertEqual(
            cases,
            {
                "S05": "overlapping-claims",
                "S06": "extent-over-parcel",
                "S07": "superseded",
            },
        )
        published = {
            r["statementId"] for r in self.result["native"]["cultivation"]["statement"]
        }
        self.assertEqual(published, {"S01", "S02", "S03", "S04", "S08", "S09"})
        self.assertTrue(
            all(r["field"] != "NAGDI-PARCEL-000006" for r in self.result["ledger"])
        )
        self.assertFalse(any("B-002" in str(r) for r in self.result["interests"]))
        self.assertEqual(
            [r["id"] for r in self.result["beans"]], ["E-015", "E-048", "E-016"]
        )
        self.assertEqual(self.result["beans"][-1]["siteId"], "MK-001")

    def test_reject_inconsistent_receipts(self):
        for table, ident, alter, message in [
            ("statements", "S01", dict(net_m2="8001"), "harvest"),
            ("statements", "S01", dict(recorded="2025-01-01"), "dates"),
            ("statements", "S03", dict(sown_m2="1"), "fallow"),
            ("statements", "S01", dict(field="NAGDI-PARCEL-000006"), "unknown field"),
            ("statements", "S09", dict(replaces="S03"), "correction"),
            ("claims", "C01", dict(producer="B-002"), "producer"),
            ("claims", "C01", dict(through="2025-01-01"), "dates"),
            ("plots", "MV-0373", dict(kind="non-paddy"), "rice"),
        ]:
            with self.subTest(alter=alter):
                inputs = copy.deepcopy(self.src)
                inputs[table][ident].update(alter)
                with self.assertRaisesRegex(ValueError, message):
                    ag.prepare(inputs)

    def test_holds_are_based_on_evidence(self):
        inputs = copy.deepcopy(self.src)
        inputs["claims"]["C06"]["status"] = "withdrawn"
        self.assertNotIn("S05", [r["statement"] for r in ag.prepare(inputs)["review"]])
        inputs["statements"]["S06"]["prepared_m2"] = "4750"
        self.assertNotIn("S06", [r["statement"] for r in ag.prepare(inputs)["review"]])

    def test_joint_overlaps_only_within_one_holding(self):
        src = copy.deepcopy(self.src)
        src["claims"]["C02"]["holding"] = "H99"
        reasons = {r["statement"]: r["reason"] for r in ag.prepare(src)["review"]}
        self.assertEqual(reasons["S01"], "overlapping-claims")

    def test_reject_duplicate_and_more_than_one_correction(self):
        src = copy.deepcopy(self.src)
        src["statements"]["S10"] = dict(src["statements"]["S09"], statement="S10")
        with self.assertRaisesRegex(ValueError, "correction"):
            ag.prepare(src)

    def test_what_the_officer_knew(self):
        early = ag.prepare(self.src, as_of="2025-12-12")
        self.assertEqual(
            {r["statement"] for r in early["ledger"]},
            {"S01", "S02", "S03", "S04", "S05", "S07", "S08"},
        )
        self.assertEqual(early["review"], [])
        self.assertNotIn("C06", [r["claim"] for r in early["interests"]])
        self.assertEqual(len(early["native"]["producers"]["producer"]), 5)
        self.assertFalse(early["beans"])
        with self.assertRaisesRegex(ValueError, "snapshot"):
            ag.prepare(self.src, as_of="2026-04-15")

    def test_changed_extent(self):
        from unittest.mock import patch

        with patch.object(ag, "field_digest", return_value="wrong", create=True):
            with self.assertRaisesRegex(ValueError, "field inventory"):
                ag.sources(ROOT / "data", ROOT / "agriculture", LAND)

    def test_registration_is_not_tenure(self):
        s = self.result["native"]
        self.assertEqual(len(s["land"]["parcel"]), 6)
        self.assertEqual(len(s["producers"]["producer"]), 6)
        self.assertEqual(
            {
                r["partyKey"]
                for r in s["producers"]["producer"]
                if r["partyAuthority"] == "p2-business"
            },
            {"B-002"},
        )
        self.assertEqual(
            next(r for r in s["land"]["parcel"] if r["fieldId"] == "MV-0373")["areaM2"],
            13176,
        )
        self.assertEqual(
            len([r for r in s["land"]["interest"] if r["relationship"] == "customary"]),
            2,
        )


if __name__ == "__main__":
    unittest.main()
