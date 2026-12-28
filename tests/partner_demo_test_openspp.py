"""An OpenSPP edition must preserve the story and intake boundary."""

import csv
from io import StringIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import partner_demo_openspp as module  # noqa: E402


class OpenSPP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ROOT / "data"
        cls.files = module.build(cls.data)
        cls.rows = {
            name: list(csv.DictReader(StringIO(payload.decode())))
            for name, payload in cls.files.items()
        }

    def test_wizard_projection_and_membership(self):
        self.assertEqual(
            {name: len(rows) for name, rows in self.rows.items()},
            {
                "households.csv": 9,
                "people.csv": 24,
                "solmara-gazetteer.csv": 6,
                "timeline.csv": 4,
            },
        )
        people = self.rows["people.csv"]
        self.assertEqual([r["givenName"] for r in people[-2:]], ["Mirela", "Ivo"])
        self.assertNotIn("Nela", [r["givenName"] for r in people])
        self.assertEqual(
            len([r for r in people if r["householdId"] == "HH-0000001"]), 4
        )
        self.assertEqual(
            {r["householdId"] for r in people},
            {h["id"] for h in self.rows["households.csv"]},
        )
        self.assertEqual(
            set(people[0]),
            {
                "id",
                "householdId",
                "givenName",
                "familyName",
                "birthDate",
                "preferredLanguage",
            },
        )
        for payload in self.files.values():
            self.assertNotIn(b"\r", payload)
            self.assertNotIn(b"vaccin", payload)

    def test_timeline_retains_mother_not_newborn(self):
        self.assertEqual(
            [
                (r["id"], r["date"], r["personId"], r["siteId"])
                for r in self.rows["timeline.csv"]
            ],
            [
                ("E-008", "2026-02-03", "P-001", "HC-001"),
                ("E-012", "2026-03-12", "P-001", "HF-002"),
                ("E-013", "2026-03-17", "P-001", "PS-002"),
                ("E-014", "2026-03-24", "P-001", "SW-001"),
            ],
        )

    def test_unknown_household_and_wrong_office_stop_the_load(self):
        original = module.read
        for file, key in [("people.csv", "householdId"), ("timeline.csv", "siteId")]:

            def bad(path):
                rows = original(path)
                if path.name == file:
                    for row in rows:
                        if row["id"] in {"P-024", "E-014"}:
                            row[key] = "wrong"
                return rows

            with (
                patch.object(module, "read", side_effect=bad),
                self.assertRaises(ValueError),
            ):
                module.build(self.data)
