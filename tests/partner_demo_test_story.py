"""What can each office show at this stop?"""

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import partner_demo_story as lesson  # noqa: E402
from infrastructure_history_model import read  # noqa: E402


class Offices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = [
            row
            for name in ("country", "health")
            for row in read(ROOT / "data/reconciled/registers" / name / "timeline.csv")
        ]
        cls.views = {v["date"]: v for v in lesson.checkpoints(cls.rows)}

    def test_future_actions_and_identity(self):
        for day in ("2026-01-01", "2026-02-03"):
            first = self.views[day]
            for banned in ("NELA-01", "BIRTH-01", "E-014", "E-012", "Nela"):
                self.assertNotIn(banned, json.dumps(first))
        self.assertEqual(
            self.views["2026-02-03"]["dhis2"]["events"][0]["subject"], "P-001"
        )
        for day in ("2026-03-12", "2026-03-16"):
            birth = self.views[day]
            self.assertEqual(birth["dhis2"]["births"], 1)
            self.assertEqual(
                birth["dhis2"]["events"][-1]["sources"], ["E-012", "E-159"]
            )
            self.assertEqual(birth["opencrvs"]["notification"], "sent")
            self.assertIsNone(birth["opencrvs"]["receipt"])
            self.assertIsNone(birth["opencrvs"]["registered"])
            self.assertNotIn("NELA-01", json.dumps(birth["openspp"]))
        self.assertEqual(
            self.views["2026-03-17"]["opencrvs"]["registered"], "2026-03-17"
        )
        self.assertIsNone(self.views["2026-03-17"]["opencrvs"]["registration_number"])
        child = self.views["2026-04-23"]["dhis2"]["events"][-1]
        self.assertEqual((child["subject"], child["sources"]), ("NELA-01", ["E-165"]))

    def test_draft_only_at_social_intake(self):
        for d, stage in self.views.items():
            spp = stage["openspp"]
            after = d >= "2026-03-24"
            self.assertEqual(
                (spp["people"], spp["members"], spp["drafts"]),
                (24 + after, 4 + after, int(after)),
            )
            for key in ["payments", "entitlements", "awards"]:
                self.assertEqual(spp[key], 0)
            for x in [
                "vaccin",
                "HF-",
                "Clinic",
                "antenatal",
                "income",
                "PS-",
                "E-165",
                "E-159",
            ]:
                self.assertNotIn(x, json.dumps(spp))
            self.assertEqual(stage["dhis2"]["births"], int(d >= "2026-03-12"))

    def test_missing_duplicate_or_misattributed_source_stops_generation(self):
        for bad in (None, "P-024", "duplicate"):
            altered = copy.deepcopy(self.rows)
            event = next(e for e in altered if e["id"] == "E-159")
            if bad is None:
                altered.remove(event)
            elif bad == "duplicate":
                altered.append(event)
            else:
                event["personId"] = bad
            with self.assertRaises(ValueError):
                lesson.checkpoints(altered)
        self.assertEqual(lesson.checkpoints(self.rows[::-1]), list(self.views.values()))

    def test_limited_answer_cannot_authorise_a_payment(self):
        checks = lesson.answers()
        allowed = checks["matched"]
        self.assertEqual(allowed["under_five"], True)
        self.assertEqual(allowed["registered"], True)
        self.assertFalse(checks["fifth_birthday"]["under_five"])
        for condition in ("unavailable", "unmatched", "refused"):
            self.assertNotIn("registered", checks[condition])
            self.assertNotIn("under_five", checks[condition])
        for r in checks.values():
            self.assertFalse(
                set(r)
                & {
                    "name",
                    "birthDate",
                    "household",
                    "personId",
                    "benefit",
                    "award",
                    "clinical",
                    "score",
                }
            )
