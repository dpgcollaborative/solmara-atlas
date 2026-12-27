"""Replay the fictional service stories against the sealed G2 reference."""

from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data/reference"
sys.path.insert(0, str(ROOT / "scripts"))
import population_events as model  # noqa: E402


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class SourceLinks(unittest.TestCase):
    def test_refuse_broken_links_before_projection(self):
        for table, key, field, wrong, message in (
            ("timeline", "E-008", "phase", "history", "phase"),
            ("timeline", "E-012", "personId", "P-004", "subject"),
            ("timeline", "E-011", "siteId", "ID-004", "endpoint"),
            ("timeline", "E-018", "date", "20260504", "date"),
            ("timeline", "E-019", "date", "2026-03-10", "order"),
            ("timeline", "E-047", "date", "2026-08-12", "order"),
            ("case-steps", "E-035", "scenarioId", "SCN-10", "scenario"),
            ("case-steps", "E-039", "scenarioId", "SCN-05", "scenario"),
            ("case-steps", "E-046", "staffId", "", "independent"),
            ("case-steps", "E-047", "staffId", "STF-10", "independent"),
            ("scenarios", "SCN-05", "startsAfter", "E-036", "prerequisite"),
            ("scenarios", "SCN-02", "startsAfter", "E-021", "locker"),
            ("timeline", "E-025", "date", "2027-01-01", "locker"),
            ("business-roles", "BR-008", "fromEventId", "E-032", "business"),
            ("business-roles", "BR-005", "fromEventId", "E-029", "business"),
            ("people", "P-001", "householdId", "HH-unknown", "household"),
            ("staff", "STF-07", "workplaceId", "PR-X", "workplace"),
        ):
            with self.subTest(table=table, key=key):
                records = model.source()
                records[table][key][field] = wrong
                with self.assertRaisesRegex(ValueError, message):
                    model.check_links(records)

    def test_require_the_whole_path_from_evidence_to_review(self):
        data = model.source()
        del data["case-steps"]["E-035"]
        with self.assertRaisesRegex(ValueError, "scenario"):
            model.check_links(data)

    def test_reject_duplicate_and_missing_ids(self):
        for rows in ([{"id": ""}], [{"id": "E-001"}, {"id": "E-001"}]):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                model.index(rows, "id")


class Stories(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.folder = cls.root / "events"
        cls.summary = model.build(REFERENCE, cls.root)
        cls.events = {row["event_id"]: row for row in read(cls.folder / "timeline.csv")}
        cls.people = read(cls.folder / "people.csv")

    def snapshot(self, day, through=None):
        return model.as_of(self.folder, day, through=through)

    def test_calendar_keeps_every_authored_row_in_order(self):
        source = read(ROOT / "data/country/timeline.csv")
        self.assertEqual(len(self.events), 48)
        self.assertEqual(
            [(r["date"], r["event_id"], r["event"]) for r in self.events.values()],
            sorted((r["date"], r["id"], r["event"]) for r in source),
        )
        self.assertEqual(
            self.summary, json.loads((self.folder / "summary.json").read_text())
        )
        self.assertEqual(self.summary["history"], 6)
        self.assertEqual(self.summary["scenario"], 42)
        self.assertEqual(self.summary["scenarios"], 10)
        self.assertEqual(self.summary["case_steps"], 32)
        self.assertEqual(self.events["E-001"]["household_id"], "")
        self.assertEqual(self.events["E-002"]["site_id"], "ID-003")
        self.assertEqual(self.events["E-015"]["scenario_id"], "SCN-09")
        self.assertEqual(self.events["E-048"]["scenario_id"], "SCN-09")
        self.assertEqual(self.events["E-016"]["scenario_id"], "")
        self.assertEqual(len(self.snapshot("2026-01-01")["events"]), 6)
        self.assertEqual(len(self.snapshot("2026-08-18")["events"]), 48)

    def test_notification_declaration_and_pending_support_are_separate(self):
        self.assertEqual(len(self.people), 24)
        self.assertEqual(len({r["household_id"] for r in self.people}), 9)
        self.assertEqual(sum(r["household_id"] == "HH-0000001" for r in self.people), 4)
        self.assertFalse(any("Nela" in r["person"] for r in self.people))
        self.assertNotIn("Nela Corgan", json.dumps(self.snapshot("2026-03-11")))
        born = self.snapshot("2026-03-12")["facts"]
        self.assertEqual(born["birth"]["event_id"], "E-012")
        self.assertEqual(born["notification"]["event_id"], "E-012")
        self.assertNotIn("registration", born)
        self.assertEqual(self.events["E-012"]["person_id"], "P-001")
        registered = self.snapshot("2026-03-17")["facts"]
        self.assertEqual(registered["registration"]["event_id"], "E-013")
        self.assertEqual(registered["declaration_check"]["event_id"], "E-013")
        self.assertNotIn("child_support", registered)
        for day in ("2026-03-24", "2026-08-18"):
            support = self.snapshot(day)["facts"]["child_support"]
            self.assertEqual(support["state"], "pending")
            self.assertFalse(support["amount_xsl"])

    def test_pension_credit_and_cash_transfer_are_distinct(self):
        self.assertNotIn("pension_decision", self.snapshot("2026-05-03")["facts"])
        approved = self.snapshot("2026-05-04")["facts"]
        self.assertEqual(approved["pension_decision"]["state"], "approved")
        self.assertNotIn("pension_credit", approved)
        paid = self.snapshot("2026-05-29")["facts"]
        self.assertEqual(paid["pension_credit"]["amount_xsl"], 1600)
        self.assertNotIn("cash_withdrawal", paid)
        next_day = self.snapshot("2026-05-30")["facts"]
        self.assertEqual(next_day["pension_credit"], paid["pension_credit"])
        self.assertEqual(next_day["cash_withdrawal"]["amount_xsl"], 400)
        self.assertEqual(self.events["E-020"]["site_id"], "AT-002")

    def test_offline_intake_is_not_a_decision_or_a_network_failure(self):
        self.assertNotIn("replacement", self.snapshot("2026-02-09")["facts"])
        self.assertEqual(
            self.snapshot("2026-02-16")["facts"]["replacement"]["state"],
            "received_offline",
        )
        facts = self.snapshot("2026-08-18")["facts"]
        self.assertEqual(facts["replacement"]["state"], "submitted")
        self.assertNotIn("outage", facts)
        self.assertEqual(self.events["E-011"]["place_id"], "ST-0739")
        self.assertEqual(self.events["E-011"]["site_place_id"], "ST-0271")
        self.assertEqual(self.events["E-011"]["staff_id"], "STF-11")
        cautions = {r["event_id"]: r for r in read(self.folder / "conflicts.csv")}
        self.assertIn("HF-012", cautions["E-009"]["note"])
        self.assertIn("ID-004", cautions["E-009"]["note"])
        self.assertIn("E-011", cautions)

    def test_declared_address_has_its_own_clock(self):
        for day, expected in (
            ("04", "submitted"),
            ("05", "refused"),
            ("09", "recorded"),
        ):
            state = self.snapshot("2026-02-" + day)["facts"]["residence_declaration"]
            self.assertEqual(state["state"], expected)
        self.assertEqual(self.events["E-026"]["target_door_id"], "")
        self.assertEqual(self.events["E-027"]["target_door_id"], "")
        self.assertEqual(self.events["E-028"]["target_door_id"], "D-0516-10571")
        self.assertEqual(self.events["E-028"]["site_id"], "")
        self.assertEqual(self.events["E-028"]["place_id"], "ST-0516")
        self.assertEqual(self.events["E-026"]["declared_number_state"], "missing")
        self.assertEqual(self.events["E-028"]["declared_number_state"], "assigned")
        by_person = {row["person_id"]: row for row in self.people}
        self.assertEqual(by_person["P-018"]["number_state"], "assigned")
        self.assertEqual(by_person["P-010"]["number_state"], "inapplicable")

    def test_house_number_field_is_not_a_national_eligibility_test(self):
        places = {r["place_id"]: r for r in read(self.folder / "numbering.csv")}
        self.assertEqual(len(places), 415)
        # Independently re-aggregate from active occupancies. A household may
        # share a unit and a door. Summing door counts after this join inflates totals.
        with closing(
            sqlite3.connect(
                (REFERENCE / "addresses/addresses.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            audited = db.execute("""
                SELECT d.place_id,d.number_state,count(distinct d.id),count(distinct o.household_id),sum(o.residents)
                FROM occupancy o JOIN address_units u ON u.id=o.unit_id JOIN doors d ON d.id=u.door_id
                WHERE (o.valid_from IS NULL OR o.valid_from<='2026-01-01')
                  AND (o.valid_to IS NULL OR o.valid_to>'2026-01-01')
                GROUP BY 1,2
            """).fetchall()
        measures = ("doors", "households", "residents")
        for key, state, *values in audited:
            self.assertEqual(
                [int(places[key][f"{state}_{m}"]) for m in measures], values
            )
        for state, expected in (
            ("assigned", [132087, 187360, 746435]),
            ("inapplicable", [115971, 120549, 550572]),
            ("unknown", [3759, 5324, 21193]),
        ):
            self.assertEqual(
                [
                    sum(int(r[f"{state}_{m}"]) for r in places.values())
                    for m in measures
                ],
                expected,
            )
        self.assertEqual(places["ST-0739"]["inapplicable_residents"], "3780")
        self.assertEqual(places["ST-0739"]["unknown_residents"], "0")
        self.assertEqual(places["ST-0516"]["unknown_residents"], "1404")
        self.assertEqual(sum(r["assigned_doors"] == "0" for r in places.values()), 69)
        self.assertEqual(
            self.summary["numbering"]["residents_without_recorded_number"], 571765
        )
        self.assertEqual(
            self.summary["numbering"]["places_without_recorded_number_at_some_homes"],
            412,
        )

    def test_cli_replays_the_export_by_date_and_event(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "scripts/population_events.py"),
                str(self.folder),
                "2026-04-28",
                "--through",
                "E-035",
            ],
            check=True,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            json.loads(result.stdout), self.snapshot("2026-04-28", "E-035")
        )

    def test_same_day_prerequisite_then_consent_then_submission(self):
        shared = self.snapshot("2026-04-28", "E-035")
        self.assertEqual(
            [r["event_id"] for r in shared["events"][-2:]], ["E-034", "E-035"]
        )
        self.assertNotIn("daytime_permit", shared["facts"])
        self.assertEqual(
            self.snapshot("2026-04-28")["facts"]["daytime_permit"]["state"], "submitted"
        )
        with self.assertRaisesRegex(ValueError, "through"):
            self.snapshot("2026-04-28", "E-037")
        with self.assertRaises(ValueError):
            self.snapshot("2026-02-29")

    def test_every_event_can_be_reached_without_leaking_later_steps(self):
        ordered = list(self.events)
        for i, (eid, row) in enumerate(self.events.items()):
            at_step = self.snapshot(row["date"], eid)
            self.assertEqual(
                [r["event_id"] for r in at_step["events"]], ordered[: i + 1]
            )
            self.assertTrue(
                all(
                    fact["event_id"] in ordered[: i + 1]
                    for fact in at_step["facts"].values()
                )
            )
            self.assertTrue(
                all(r["event_id"] in ordered[: i + 1] for r in at_step["cautions"])
            )
            self.assertTrue(
                all(
                    not r["from_event_id"] or r["from_event_id"] in ordered[: i + 1]
                    for r in at_step["roles"]
                )
            )
            self.assertTrue(
                not row["starts_after"] or row["starts_after"] in ordered[:i]
            )

    def test_payment_and_refusal_leave_the_daytime_grant_alone(self):
        waiting = self.snapshot("2026-05-08")["facts"]
        self.assertEqual(waiting["evening_fee"]["amount_xsl"], 1200)
        self.assertEqual(waiting["evening_request"]["state"], "pending")
        result = self.snapshot("2026-05-11")["facts"]
        self.assertEqual(result["evening_request"]["state"], "refused")
        self.assertEqual(result["daytime_permit"], waiting["daytime_permit"])
        self.assertEqual(result["daytime_permit"]["valid_from"], "2027-01-01")
        self.assertEqual(result["daytime_permit"]["valid_to"], "2027-12-31")

    def test_locker_allocation_ends_with_the_trading_permit(self):
        requested = self.snapshot("2026-07-02")["facts"]["locker"]
        self.assertEqual(requested["state"], "requested")
        self.assertEqual(requested["valid_to"], "")
        issued = self.snapshot("2026-07-03")["facts"]
        allocation = issued["locker"]
        self.assertEqual(allocation["valid_from"], "2026-07-03")
        self.assertEqual(allocation["valid_to"], issued["trading_permit"]["valid_to"])
        self.assertEqual(allocation["valid_to"], "2026-12-31")
        self.assertEqual(self.snapshot("2026-12-31")["facts"]["locker"], allocation)
        history = self.snapshot("2027-01-01")["facts"]["locker"]
        self.assertEqual(history, allocation)
        self.assertEqual(history["event_id"], "E-025")
        self.assertEqual(history["state"], "allocated")
        self.assertLess(history["valid_to"], "2027-01-01")

    def test_roles_start_at_the_correct_event(self):
        def roles(day):
            return {r["role_id"] for r in self.snapshot(day)["roles"]}

        self.assertFalse(roles("2025-12-31"))
        self.assertEqual(roles("2026-04-23") - roles("2026-01-01"), {"BR-004"})
        self.assertEqual(roles("2026-04-24") - roles("2026-04-23"), {"BR-005"})
        self.assertEqual(roles("2026-08-04"), roles("2026-04-24"))
        self.assertEqual(
            roles("2026-08-18") - roles("2026-08-17"), {"BR-008", "BR-009"}
        )

    def test_present_day_entrances_and_travel_use_exact_keys(self):
        doors = {r["site_id"]: r for r in read(self.folder / "sites.csv")}
        self.assertEqual(doors["SC-006"]["shelter_door_id"], "D-0271-07654X")
        self.assertNotEqual(
            doors["SC-006"]["door_id"], doors["SC-006"]["shelter_door_id"]
        )
        self.assertNotEqual(doors["MK-001"]["door_id"], doors["AT-002"]["door_id"])
        self.assertEqual(doors["ID-004"]["connection"], "offline")
        self.assertEqual(doors["ID-003"]["connection"], "intermittent")
        premises = {r["premises_id"]: r for r in read(self.folder / "premises.csv")}
        self.assertEqual(len(premises), 17)
        self.assertEqual(premises["PR-016"]["site_id"], "HF-012")
        self.assertEqual(
            premises["PR-001"]["door_id"], premises["SOL-PRM-001"]["door_id"]
        )
        self.assertNotEqual(
            premises["PR-001"]["unit_id"], premises["SOL-PRM-001"]["unit_id"]
        )
        pyr = {
            r["site_id"]: r
            for r in read(self.folder / "trips.csv")
            if r["household_id"] == "HH-0000003"
            and r["season"] == "rainy"
            and r["mode"] == "foot"
        }
        self.assertEqual(pyr["ID-003"]["status"], "unreachable")
        self.assertEqual(pyr["ID-003"]["minutes"], "")
        self.assertEqual(pyr["ID-004"]["minutes"], "15.38217")
        self.assertEqual(pyr["HF-012"]["minutes"], "20.9354")

    def test_never_overwrite_an_existing_projection(self):
        with self.assertRaises(FileExistsError):
            model.build(REFERENCE, self.root)

    def test_optional_population_must_agree_on_member_and_entrance(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            with closing(sqlite3.connect(folder / "people.sqlite")) as db, db:
                db.executescript("""
                    CREATE TABLE households(household_id,place_id,residents,unit_id,door_id,building_id,source);
                    CREATE TABLE members(household_id,member_no,age_years,story_id);
                """)
                for i, person in enumerate(self.people):
                    household = person["household_id"]
                    db.execute(
                        "INSERT INTO members VALUES(?,?,?,?)",
                        (
                            household,
                            i + 1,
                            int(person["age_years"]),
                            person["person_id"],
                        ),
                    )
                    if not db.execute(
                        "SELECT 1 FROM households WHERE household_id=?", (household,)
                    ).fetchone():
                        count = sum(r["household_id"] == household for r in self.people)
                        db.execute(
                            "INSERT INTO households VALUES(?,?,?,?,?,?,'story')",
                            (
                                household,
                                person["place_id"],
                                count,
                                person["unit_id"],
                                person["door_id"],
                                person["building_id"],
                            ),
                        )
            self.assertTrue(model.build(REFERENCE, folder)["population_checked"])
            with closing(sqlite3.connect(folder / "people.sqlite")) as db, db:
                db.execute(
                    "UPDATE households SET door_id='wrong' WHERE household_id='HH-0000001'"
                )
            with self.assertRaisesRegex(ValueError, "population"):
                model.verify_population(folder / "people.sqlite", self.people)
            with closing(sqlite3.connect(folder / "people.sqlite")) as db, db:
                db.execute(
                    "UPDATE households SET door_id='D-0516-10584' WHERE household_id='HH-0000001'"
                )
                db.execute("UPDATE members SET age_years=15 WHERE story_id='P-003'")
            with self.assertRaisesRegex(ValueError, "population"):
                model.verify_population(folder / "people.sqlite", self.people)


if __name__ == "__main__":
    unittest.main()
