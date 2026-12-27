"""Exercise the agriculture coverage join without running the GIS build."""

import csv
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import agri_coverage as coverage  # noqa: E402

FIELD = dict(
    field_id="f1",
    place_id="ST-0692",
    place_name="Odrena",
    zone="irrigated-farming",
    commune_code="XS-020207",
    district_code="XS-0202",
    area_ha="0.24000001",
    candidate="1",
    flags="",
)


class Coverage(unittest.TestCase):
    def test_two_outlines_one_place_and_a_place_without_geometry(self):
        places = {"ST-0692": dict(FIELD, name="Odrena"), "other": {}}
        second = dict(FIELD, field_id="f2", area_ha="0.13", candidate="0", flags="road")
        coverage.attach_fields(places, [second, FIELD])
        self.assertEqual(places["ST-0692"]["area_ha"], "0.37000001")
        self.assertEqual(places["ST-0692"]["fields"], 2)
        self.assertEqual(places["ST-0692"]["candidates"], 1)
        self.assertEqual(places["ST-0692"]["coverage"], "mapped-context")
        self.assertEqual(places["other"]["fields"], 0)
        self.assertEqual(places["other"]["coverage"], "no-mapped-field")

    def test_invalid_assignments_cannot_inflate_coverage(self):
        for change in (
            {},
            {"commune_code": "other"},
            {"place_id": "missing"},
            {"zone": "wrong"},
            {"area_ha": "NaN"},
            {"area_ha": "-1"},
            {"candidate": "2"},
            {"flags": "road"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                coverage.attach_fields(
                    {"ST-0692": dict(FIELD, name="Odrena")},
                    [FIELD, dict(FIELD, field_id="f2", **change) if change else FIELD],
                )

    def test_real_population_with_one_synthetic_outline(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
            stage = Path(directory)
            (stage / "land").mkdir()
            with (stage / "land/fields.csv").open(
                "x", encoding="utf-8", newline=""
            ) as fp:
                writer = csv.DictWriter(fp, fieldnames=FIELD)
                writer.writeheader()
                writer.writerow(FIELD)
            coverage.build(ROOT / "data", stage)
            out = stage / "coverage"
            info = json.loads((out / "summary.json").read_text())
            with (out / "places.csv").open(encoding="utf-8", newline="") as fp:
                rows = list(csv.DictReader(fp))
            self.assertEqual(len(rows), len({r["place_id"] for r in rows}))
            self.assertEqual(len(rows), 415)
            self.assertEqual(sum(int(r["residents"]) for r in rows), 1318200)
            self.assertEqual(sum(int(r["households"]) for r in rows), 313233)
            self.assertEqual(len({r["i1_profile"] for r in rows}), 21)
            self.assertEqual(info["i1_evidence"], {"example": 21, "candidate": 1588})
            self.assertEqual(info["mapped_places"], 1)
            self.assertEqual(info["unmapped_places"], 414)
            self.assertEqual(info["area_ha"], 0.24000001)
            osnor = next(r for r in rows if r["place_id"] == "ST-0325")
            self.assertIn("example:beans", osnor["i1_activities"])
            self.assertIn("candidate:garden", osnor["i1_activities"])
            self.assertEqual(osnor["coverage"], "no-mapped-field")
            self.assertEqual(len(info["sha256"]["land/fields.csv"]), 64)
            with self.assertRaises(FileExistsError):
                coverage.build(ROOT / "data", stage)


if __name__ == "__main__":
    unittest.main()
