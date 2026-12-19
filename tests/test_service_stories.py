"""A demo follows the same people, premises and decisions across agencies."""

import csv
import json
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/country"
TABLES = {
    "businesses": "businesses",
    "businessRoles": "business-roles",
    "premises": "premises",
    "rules": "rules",
    "staff": "staff",
    "scenarios": "scenarios",
    "caseSteps": "case-steps",
}


def rows(name):
    with (DATA / f"{name}.csv").open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source, strict=True))


class ServiceStories(unittest.TestCase):
    def table(self, name, key="id", optional=()):
        records = {}
        for row in rows(name):
            self.assertNotIn(None, row)
            for field, value in row.items():
                self.assertIsNotNone(value, (name, field))
                if field not in optional:
                    self.assertTrue(value.strip(), (name, field))
            self.assertNotIn(row[key], records)
            records[row[key]] = row
        self.assertTrue(records)
        return records

    def setUp(self):
        self.people = {p["id"]: p for p in rows("people")}
        self.offices = {o["code"] for o in rows("institutions")}
        self.events = {e["id"]: e for e in rows("timeline")}
        self.firms = self.table("businesses")
        self.roles = self.table("business-roles", optional=("fromEventId",))
        self.staff = self.table("staff", optional=("reportsTo",))
        self.premises = self.table("premises", optional=("siteId", "unit"))
        self.rules = self.table("rules")
        self.scenarios = self.table("scenarios", optional=("businessId", "startsAfter"))
        self.steps = self.table("case-steps", "eventId", optional=("staffId",))

    def test_addresses_and_roles(self):
        places = {p["place_id"] for p in rows("../administrative/solmara-gazetteer")}
        sites = {s["id"]: s for s in rows("services")}
        for premise in self.premises.values():
            self.assertIn(premise["settlementId"], places)
            if site := premise["siteId"]:
                self.assertEqual(sites[site]["settlementId"], premise["settlementId"])
        for firm in self.firms.values():
            self.assertIn(firm["premisesId"], self.premises)
            self.assertIn(
                "owner",
                {
                    r["role"]
                    for r in self.roles.values()
                    if r["businessId"] == firm["id"]
                },
            )
        for role in self.roles.values():
            self.assertIn(role["personId"], self.people)
            self.assertIn(role["businessId"], self.firms)
            if event := role["fromEventId"]:
                case = self.scenarios[self.steps[event]["scenarioId"]]
                self.assertEqual(case["businessId"], role["businessId"])
        for worker in self.staff.values():
            self.assertIn(worker["workplaceId"], self.premises)
            self.assertIn(worker["officeCode"], self.offices)
            seen = {worker["id"]}
            manager = worker["reportsTo"]
            while manager:
                self.assertNotIn(manager, seen)
                seen.add(manager)
                self.assertEqual(
                    worker["officeCode"], self.staff[manager]["officeCode"]
                )
                manager = self.staff[manager]["reportsTo"]

    def test_case_sequence_and_responsibility(self):
        dates = [date.fromisoformat(event["date"]) for event in self.events.values()]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(
            set(self.scenarios), {s["scenarioId"] for s in self.steps.values()}
        )
        self.assertEqual(
            set(self.rules), {s["ruleId"] for s in self.scenarios.values()}
        )
        for rule in self.rules.values():
            self.assertRegex(rule["feeXsl"], r"^(0|[1-9][0-9]*)$")
            self.assertIn(rule["officeCode"], self.offices)
        for case in self.scenarios.values():
            self.assertIn(case["personId"], self.people)
            self.assertIn(case["premisesId"], self.premises)
            if firm := case["businessId"]:
                self.assertIn(firm, self.firms)
            steps = self.sequence(case["id"])
            self.assertTrue(steps)
            start = case["startsAfter"]
            if start:
                event_ids = list(self.events)
                self.assertLess(
                    event_ids.index(start), event_ids.index(steps[0]["eventId"])
                )
            for step in steps:
                event = self.events[step["eventId"]]
                self.assertEqual(event["phase"], "scenario")
                self.assertEqual(event["personId"], case["personId"])
                if officer := step["staffId"]:
                    self.assertEqual(
                        self.staff[officer]["officeCode"],
                        self.rules[case["ruleId"]]["officeCode"],
                    )
            self.assertEqual(
                [s["eventId"] for s in steps],
                [
                    e
                    for e in self.events
                    if e in self.steps and self.steps[e]["scenarioId"] == case["id"]
                ],
            )

    def sequence(self, case):
        return [step for step in self.steps.values() if step["scenarioId"] == case]

    def test_different_people_trade_register_and_license(self):
        def journey(key, person, business):
            scene = self.scenarios[key]
            self.assertEqual(scene["personId"], person)
            self.assertEqual(self.firms[scene["businessId"]]["name"], business)
            return [s["action"] for s in self.sequence(key)]

        self.assertEqual(
            journey("SCN-01", "P-001", "Corgan Produce"), ["submit", "issue"]
        )
        self.assertEqual(
            journey("SCN-04", "P-012", "Santos Lunch Counter Ltd"),
            ["submit", "question", "reply", "register", "appoint", "save"],
        )
        self.assertEqual(
            journey("SCN-05", "P-012", "Santos Lunch Counter Ltd"),
            ["share", "submit", "grant"],
        )
        self.assertEqual(
            journey("SCN-08", "P-023", "Venn Health Supplies Ltd"),
            ["submit", "check", "inspect", "propose", "issue"],
        )
        self.assertEqual(
            self.scenarios["SCN-02"]["startsAfter"],
            self.sequence("SCN-01")[-1]["eventId"],
        )
        self.assertEqual(
            self.scenarios["SCN-05"]["startsAfter"],
            self.sequence("SCN-04")[-1]["eventId"],
        )
        self.assertEqual(
            self.premises[self.scenarios["SCN-05"]["premisesId"]]["siteId"], "MK-001"
        )
        self.assertEqual(
            self.premises[self.scenarios["SCN-08"]["premisesId"]]["settlementId"],
            "ST-0238",
        )
        pharmacy = self.sequence("SCN-08")
        self.assertEqual(len({s["staffId"] for s in pharmacy[2:]}), 3)
        self.assertTrue(all(s["staffId"] for s in pharmacy[2:]))

    def test_outreach_includes_the_nursing_station_and_both_id_offices(self):
        case = self.scenarios["SCN-10"]
        first = self.premises[case["premisesId"]]["siteId"]
        stops = {self.events[s["eventId"]]["siteId"] for s in self.sequence(case["id"])}
        self.assertEqual(first, "HF-012")
        self.assertEqual(stops, {"ID-004", "ID-003"})

    def test_future_grant_and_separate_paid_request(self):
        day = self.scenarios["SCN-05"]
        evening = self.scenarios["SCN-06"]
        self.assertEqual(day["businessId"], evening["businessId"])
        self.assertEqual(day["premisesId"], evening["premisesId"])
        self.assertEqual(self.rules[day["ruleId"]]["feeXsl"], "0")
        self.assertEqual(self.rules[evening["ruleId"]]["feeXsl"], "1200")
        self.assertEqual(
            [s["action"] for s in self.sequence("SCN-06")],
            ["submit", "pay", "refuse"],
        )
        for case in (day, evening):
            decision = self.sequence(case["id"])[-1]["eventId"]
            self.assertIn("2027", self.events[decision]["event"])

    def test_source_and_web_payload_agree(self):
        country = json.loads((DATA / "map.json").read_text())
        payload = (ROOT / "assets/country-data.js").read_text().split(" = ", 1)[1]
        web = json.loads(payload.strip().removesuffix(";"))
        for key, name in TABLES.items():
            self.assertEqual(country[key], rows(name))
            self.assertEqual(web[key], country[key])
        for case in self.scenarios.values():
            for field in ("title", "initialState"):
                self.assertEqual(
                    set(web["translations"][case[field]]), {"eo", "fr", "ar"}
                )
