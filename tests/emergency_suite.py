"""Cross-check the four demos, the shared timeline and the geography behind each one."""

import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import emergency_build as build  # noqa: E402
from emergency_geography import verified_root, exercise_geography  # noqa: E402

DATA = ROOT / "data/emergency"
PLACE_IDS = {
    "ash": ["ST-0271", "ST-0739"],
    "slope": ["ST-0904", "LC-030311-03", "ST-0271"],
    "drought": ["ST-0516", "ST-0692", "LC-020207-01", "LC-020207-02"],
}


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class Maps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = verified_root()

    def extract(self, slug, services):
        return exercise_geography(
            self.root, dict(id=slug, places=PLACE_IDS[slug], services=services)
        )

    def test_pyr_ferry_and_walking_transfer(self):
        geo = self.extract("ash", ["TR-001", "HF-012"])
        lines = {f["properties"]["id"]: f for f in geo["map"]["features"]}
        ferry = lines["NE-5103ecd993d25040"]
        self.assertEqual(ferry["properties"]["ferry_id"], "FR-02")
        self.assertAlmostEqual(ferry["properties"]["length_m"], 45547.89, places=2)
        trail = lines["NE-6c4b9f21449e4007"]
        self.assertIn(
            ferry["geometry"]["coordinates"][-1], trail["geometry"]["coordinates"]
        )
        self.assertFalse(trail["properties"]["rainy_vehicle"])
        self.assertEqual(geo["places"][1]["mobile"], "none")
        self.assertEqual(geo["services"][0]["place_id"], "ST-0271")

    def test_water_and_elevation(self):
        geo = self.extract("drought", ["MK-001", "AG-002"])
        self.assertEqual(geo["places"][0]["dry_mm"], 184.128)
        self.assertEqual(geo["places"][2]["water"], "local-source")
        names = {f["properties"]["name"] for f in geo["map"]["features"]}
        self.assertTrue({"Marindi River", "Lake Indara"} <= names)
        hills = self.extract("slope", ["HF-004"])
        self.assertEqual(
            [p["elevation_m"] for p in hills["places"]], [831.8, 375.3, 4.9]
        )
        self.assertIn(
            "Orvan trail", {f["properties"]["name"] for f in hills["map"]["features"]}
        )

    def test_no_dangling_service(self):
        with self.assertRaises(ValueError):
            self.extract("slope", ["MK-001"])
        with self.assertRaises(ValueError):
            self.extract("ash", ["unknown"])


class Exports(unittest.TestCase):
    def test_decisions_have_reusable_evidence(self):
        catalog = json.loads((DATA / "catalog.json").read_text())
        evidence = rows(DATA / catalog["evidence"])
        for slug, entry in catalog["exercises"].items():
            spec = json.loads((DATA / entry["files"]["incident"]).read_text())
            found = [r for r in evidence if r["exercise"] == slug]
            self.assertEqual(
                {r["label"] for r in found}, {r["label"] for r in spec["rounds"]}
            )
            self.assertEqual(
                {r["url"] for r in found}, {s["url"] for s in spec["sources"]}
            )
            for r in found:
                self.assertEqual(
                    spec["rounds"][int(r["round"]) - 1]["label"], r["label"]
                )
                self.assertTrue(r["lesson"] and r["title"])

    def test_catalogue_and_timelines(self):
        catalog = json.loads((DATA / "catalog.json").read_text())
        self.assertEqual(set(catalog["exercises"]), {"cyclone", *PLACE_IDS})
        for slug, entry in catalog["exercises"].items():
            files = {k: DATA / v for k, v in entry["files"].items()}
            spec = json.loads(files["incident"].read_text())
            geo = json.loads(files["geography"].read_text())
            if slug in PLACE_IDS:
                self.assertEqual({p["id"] for p in geo["places"]}, set(PLACE_IDS[slug]))
            self.assertEqual(geo["manifest_sha256"], catalog["manifest_sha256"])
            comparisons = rows(files["comparisons"])
            codes = [f"{i:05b}" for i in range(32)]
            self.assertEqual([r["run"] for r in comparisons], codes)
            ledger = rows(files["ledger"])
            self.assertEqual(
                [(r["run"], r["id"]) for r in ledger],
                [(code, b["id"]) for code in codes for b in spec["batches"]],
            )
            seen = {}
            timeline = rows(files["timeline"])
            self.assertEqual(len(timeline), 160)
            for i, r in enumerate(timeline):
                j = i % 5
                prefix = codes[i // 5][: j + 1]
                self.assertEqual(r["run"], codes[i // 5])
                self.assertEqual(r["time"], spec["rounds"][j]["time"])
                self.assertEqual(
                    r["reveal"], spec["rounds"][j + 1]["time"] if j < 4 else "Debrief"
                )
                self.assertEqual(
                    r["action"], spec["rounds"][j]["choices"][int(prefix[-1])][0]
                )
                self.assertEqual(seen.setdefault(prefix, r["update"]), r["update"])
                self.assertTrue(r["update"])
            self.assertEqual(len(seen), 62)

    def test_no_future_information_at_an_earlier_decision(self):
        results = [
            dict(run="00000", receipts=["a", "b", "c", "d"], summary="one"),
            dict(run="00001", receipts=["a", "b", "c", "leaked"], summary="two"),
        ]
        with self.assertRaisesRegex(ValueError, "future"):
            list(
                build.timeline(
                    {"rounds": [dict(time="t", choices=[["a"], ["b"]])] * 5}, results
                )
            )


if __name__ == "__main__":
    unittest.main()
