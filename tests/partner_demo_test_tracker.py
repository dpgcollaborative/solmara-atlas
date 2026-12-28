"""Rehearse the optional Tracker sequence without a server."""

import csv
from io import StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import partner_demo_dhis2 as aggregate  # noqa: E402
import partner_demo_tracker as tracker  # noqa: E402

DATA = ROOT / "data"


class Tracker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = tracker.build(DATA)
        cls.meta = json.loads(cls.files["tracker-metadata.json"])
        cls.rows = list(
            csv.DictReader(StringIO(cls.files["tracker-readback.csv"].decode()))
        )
        cls.payloads = [json.loads(cls.files[row["file"]]) for row in cls.rows]

    def test_program_uses_existing_sites_without_scheduling_future_events(self):
        existing = json.loads(aggregate.build(DATA)["metadata.json"])
        old = {obj["id"] for group in existing.values() for obj in group}
        new = [obj["id"] for group in self.meta.values() for obj in group]
        self.assertEqual(len(new), len(set(new)))
        self.assertTrue(old.isdisjoint(new))
        (program,) = self.meta["programs"]
        (te_type,) = self.meta["trackedEntityTypes"]
        (field,) = self.meta["dataElements"]
        self.assertEqual(program["programType"], "WITH_REGISTRATION")
        self.assertEqual(program["trackedEntityType"]["id"], te_type["id"])
        self.assertEqual(field["domainType"], "TRACKER")
        self.assertEqual(
            {r["id"] for r in program["organisationUnits"]},
            {aggregate.uid("HC-001"), aggregate.uid("HF-002")},
        )
        self.assertEqual(len(self.meta["programStages"]), 3)
        for stage, payload in zip(
            self.meta["programStages"], self.payloads, strict=True
        ):
            self.assertFalse(stage["autoGenerateEvent"])
            self.assertEqual(stage["program"]["id"], program["id"])
            self.assertEqual(
                stage["programStageDataElements"][0]["dataElement"]["id"], field["id"]
            )
            (event,) = payload["events"]
            self.assertEqual(event["programStage"], stage["id"])
            self.assertEqual(
                event["dataValues"],
                [
                    {
                        "dataElement": field["id"],
                        "value": self.rows[stage["sortOrder"] - 1]["reference"],
                    }
                ],
            )

    def test_staged_import_and_readback(self):
        self.assertEqual(tracker.build(DATA), self.files)
        self.assertEqual(
            [r["source_ids"] for r in self.rows], ["E-008", "E-012|E-159", "E-165"]
        )
        self.assertEqual(
            [r["reference"] for r in self.rows], ["E-008", "BIRTH-01", "E-165"]
        )
        self.assertEqual(
            [r["subject"] for r in self.rows], ["P-001", "P-001", "NELA-01"]
        )
        first, birth, visit = self.payloads
        self.assertEqual(set(visit), {"events"})
        self.assertEqual(len(first["trackedEntities"]), 1)
        self.assertEqual(len(birth["trackedEntities"]), 1)
        child = birth["trackedEntities"][0]["trackedEntity"]
        self.assertNotEqual(child, first["trackedEntities"][0]["trackedEntity"])
        self.assertNotIn(child, json.dumps(first))
        self.assertEqual(self.rows[1]["child_at_birth"], child)
        self.assertEqual(self.rows[2]["trackedEntity"], child)
        entities, enrollments, events = set(), {}, set()
        for row, payload, day, site in zip(
            self.rows,
            self.payloads,
            ["2026-02-03", "2026-03-12", "2026-04-23"],
            ["HC-001", "HF-002", "HC-001"],
            strict=True,
        ):
            for te in payload.get("trackedEntities", []):
                self.assertEqual(te["orgUnit"], aggregate.uid(site))
                self.assertNotIn("attributes", te)
                entities.add(te["trackedEntity"])
            for en in payload.get("enrollments", []):
                self.assertIn(en["trackedEntity"], entities)
                self.assertEqual(en["enrolledAt"][:10], day)
                self.assertEqual(en["program"], self.meta["programs"][0]["id"])
                enrollments[en["enrollment"]] = en["trackedEntity"]
            (event,) = payload["events"]
            self.assertEqual(event["occurredAt"][:10], day)
            self.assertEqual(event["orgUnit"], aggregate.uid(site))
            self.assertEqual(enrollments[event["enrollment"]], row["trackedEntity"])
            for key in ("event", "enrollment", "orgUnit", "programStage", "occurredAt"):
                self.assertEqual(event[key], row[key])
            events.add(event["event"])
            self.assertNotRegex(
                json.dumps(payload),
                r"Elvessa|Corgan|registered|support|benefit|E-013|E-014",
            )
        self.assertEqual((len(entities), len(enrollments), len(events)), (2, 2, 3))
        for uid in entities | set(enrollments) | events:
            self.assertRegex(uid, r"^[A-Za-z][A-Za-z0-9]{10}$")

    def test_readback_example_and_child_stage(self):
        self.assertIn("vaccination", self.meta["programStages"][2]["name"])
        self.assertIn(
            "GET /api/tracker/events/" + self.rows[1]["event"],
            self.files["tracker-guide.md"].decode(),
        )

    def test_refuse_missing_duplicate_or_misattributed_birth(self):
        source = DATA / "reconciled"
        country, health = [tracker.read(source / path) for path in tracker.P2_FILES]
        birth = next(r for r in health if r["id"] == "E-159")
        others = [r for r in health if r["id"] != "E-159"]
        for wrong in [
            others,
            health + [birth],
            others + [dict(birth, personId="NELA-01")],
            others + [dict(birth, date="2026-03-13")],
        ]:
            with patch.object(tracker, "read", side_effect=[country, wrong]):
                with self.assertRaisesRegex(ValueError, "E-159"):
                    tracker.build(DATA)
