"""Exercise the joins a partner uses when importing the fictional country."""

import csv
import json
import unittest
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
BASELINE = date(2026, 1, 1)


class CountryTests(unittest.TestCase):
    def table(self, path, key="id", optional=()):
        rows = {}
        with (DATA / (path + ".csv")).open(encoding="utf-8", newline="") as source:
            for row in csv.DictReader(source, strict=True):
                self.assertNotIn(None, row, row)
                self.assertNotIn(None, row.values(), row)
                for field, value in row.items():
                    if field not in optional:
                        self.assertTrue(value.strip(), (path, field, row))
                self.assertNotIn(row[key], rows, (path, row[key]))
                rows[row[key]] = row
        self.assertTrue(rows, path)
        return rows

    def setUp(self):
        self.places = self.table("administrative/solmara-gazetteer", "place_id")
        self.facilities = self.table(
            "context/facilities", optional=("refersTo", "responsibleOfficeId")
        )

    def test_service_sites(self):
        sites = self.table("country/sites")
        self.assertTrue(sites.keys().isdisjoint(self.facilities))
        districts = set()
        for site in (self.facilities | sites).values():
            districts.add(self.places[site["settlementId"]]["district_code"])
        self.assertEqual(districts, {p["district_code"] for p in self.places.values()})
        operators = self.table("country/institutions", "code")
        for site in sites.values():
            self.assertIn(site["operator"], operators)
            self.assertRegex(site["kind"], r"^[a-z]+(-[a-z]+)*$")

    def test_residents(self):
        households = self.table("country/households")
        people = self.table("country/people", optional=("siteId",))
        self.assertEqual(set(households), {p["householdId"] for p in people.values()})
        for family in households.values():
            self.assertIn(family["settlementId"], self.places)
        sites = self.facilities | self.table("country/sites")
        for person in people.values():
            self.assertLessEqual(date.fromisoformat(person["birthDate"]), BASELINE)
            if person["siteId"]:
                self.assertIn(person["siteId"], sites)

    def test_district_totals(self):
        districts = self.table("country/districts", "districtCode")
        self.assertEqual(
            set(districts), {p["district_code"] for p in self.places.values()}
        )
        for code, district in districts.items():
            places = [p for p in self.places.values() if p["district_code"] == code]
            self.assertEqual(
                {p["district_name"] for p in places}, {district["district"]}
            )
            for field in ("residents", "households"):
                self.assertEqual(
                    int(district[field]), sum(int(p[field]) for p in places)
                )
            urban = sum(
                int(p["residents"])
                for p in places
                if p["place_type"] in {"town", "market-town", "port-city"}
            )
            self.assertEqual(int(district["urbanResidents"]), urban)
        totals = {
            "residents": 1318200,
            "households": 313233,
            "urbanResidents": 630600,
            "primarySchools": 620,
            "secondarySchools": 242,
            "hospitals": 14,
            "healthCentres": 102,
            "nursingStations": 145,
            "idCentres": 30,
            "bankBranches": 113,
            "atms": 398,
            "moneyAgents": 636,
            "civilOffices": 22,
            "welfareOffices": 12,
        }
        for field, total in totals.items():
            counts = [int(row[field]) for row in districts.values()]
            self.assertGreaterEqual(min(counts), 0, field)
            self.assertEqual(sum(counts), total, field)

    def test_published_exposure_and_household_walks_match_the_tables(self):
        country = (DATA.parent / "COUNTRY.md").read_text(encoding="utf-8")
        indicators = json.loads((DATA / "country/indicators.json").read_text())
        exposed = sum(
            int(place["households"]) for place in self.places.values()
            if place["district_code"] in indicators["cycloneDistricts"]
        )
        self.assertIn(f"{exposed:,} households", country)
        with (DATA / "country/facility-travel.csv").open(newline="", encoding="utf-8") as source:
            walks = {
                (r["siteId"], r["season"]): r for r in csv.DictReader(source)
                if r["originId"] == "HH-0000001" and r["mode"] == "foot"
            }
        for site, name in (("SC-001", "Marindi Primary"), ("HF-002", "Marindi District Hospital"),
                           ("MK-001", "Marindi Market Hall")):
            cells = []
            for season in ("dry", "rainy"):
                walk = walks[site, season]
                metres = int(walk["metres"])
                distance = f"{metres} m" if metres < 1000 else f"{metres / 1000:.2f} km"
                cells.append(f"{distance}, {walk['minutes']} min")
            row = next(line for line in country.splitlines() if f"to {name} |" in line)
            self.assertIn(" | ".join(cells), row, site)

    def test_published_seasonal_examples_use_regional_trip_times(self):
        country = (DATA.parent / "COUNTRY.md").read_text(encoding="utf-8")
        trips = self.table(
            "context/travel-times", "travelId",
            optional=("minutes", "destinationId", "destinationName", "distanceKm",
                      "ferryRouteId", "ferryWaitMinutes"),
        )
        for origin, destination, mode in (("ST-0739", "office", "ferry"), ("ST-0904", "hospital", "foot")):
            for season in ("dry", "rainy"):
                trip = trips[f"{origin}/{destination}/{season}/{mode}"]
                paragraph = next(p for p in country.splitlines() if f"**{trip['settlementName']}**" in p)
                hours, minutes = divmod(int(trip["minutes"]), 60)
                self.assertIn(f"{hours} h {minutes} min", paragraph)

    def test_named_services_fit_district_network(self):
        districts = self.table("country/districts", "districtCode")
        sites = self.table("country/sites")
        services = {
            "primarySchools": {"primary-school", "combined-school"},
            "secondarySchools": {"secondary-school", "combined-school"},
            "hospitals": {"district-hospital", "referral-hospital"},
            "healthCentres": {"health-centre"},
            "nursingStations": {"nursing-station"},
            "idCentres": {"id-centre"},
            "civilOffices": {"cr-office", "civil-registration-office"},
            "welfareOffices": {"welfare-office"},
            "bankBranches": {"bank-branch"},
            "atms": {"atm"},
            "moneyAgents": {"agent-shop"},
        }
        for code, district in districts.items():
            kinds = [
                row.get("kind", row.get("level"))
                for row in (self.facilities | sites).values()
                if self.places[row["settlementId"]]["district_code"] == code
            ]
            for field, included in services.items():
                named = sum(kind in included for kind in kinds)
                self.assertLessEqual(named, int(district[field]), (code, field))

    def test_story_dates_and_links(self):
        people = self.table("country/people", optional=("siteId",))
        sites = self.facilities | self.table("country/sites")
        events = self.table("country/timeline", optional=("personId", "siteId"))
        for event in events.values():
            when = date.fromisoformat(event["date"])
            self.assertEqual(
                event["phase"], "history" if when < BASELINE else "scenario"
            )
            if person := event["personId"]:
                self.assertLessEqual(
                    date.fromisoformat(people[person]["birthDate"]), when
                )
            if site := event["siteId"]:
                self.assertIn(site, sites)
        birth = [e for e in events.values() if e["story"] == "Marindi birth"]
        self.assertEqual(
            [e["siteId"] for e in birth], ["HC-001", "HF-002", "PS-002", "SW-001"]
        )
        self.assertEqual({e["personId"] for e in birth}, {"P-001"})
        self.assertEqual([e["date"] for e in birth], sorted(e["date"] for e in birth))

    def test_shared_institution_types(self):
        institutions = self.table("country/institutions", "code")
        for code, kind in (
            ("CO", "agency"),
            ("MMC", "local-authority"),
            ("SSO", "agency"),
        ):
            self.assertEqual(institutions[code]["kind"], kind, code)

    def test_pyr_outreach(self):
        sites = self.table("country/sites")
        events = self.table("country/timeline", optional=("personId", "siteId"))
        island = [
            e["siteId"] for e in events.values() if e["story"] == "Island identity"
        ]
        self.assertEqual(island, ["ID-004", "ID-004", "ID-003"])
        for site in set(island):
            self.assertIn("replacement", sites[site]["services"])
        self.assertEqual(sites["ID-004"]["settlementId"], "ST-0739")
        self.assertEqual(sites["ID-003"]["settlementId"], "ST-0271")

    def test_pension_starts_with_welfare_and_reaches_the_bank(self):
        events = self.table("country/timeline", optional=("personId", "siteId"))
        pension = [e for e in events.values() if e["story"] == "First pension"]
        self.assertEqual([e["siteId"] for e in pension], ["SW-001", "BK-001", "AT-002"])
        self.assertEqual({e["personId"] for e in pension}, {"P-004"})
        self.assertIn("1,600 stelo", pension[1]["event"])

    def test_january_livelihoods(self):
        households = self.table("country/households")
        people = self.table("country/people", optional=("siteId",))
        livelihoods = self.table("country/livelihoods", optional=("personId",))
        for row in livelihoods.values():
            home, person, source = row["householdId"], row["personId"], row["source"]
            self.assertIn(home, households)
            self.assertIn(
                source, {"salary", "casual", "enterprise", "pension", "grant"}
            )
            if person:
                self.assertEqual(people[person]["householdId"], home, row)
            else:
                self.assertEqual(source, "enterprise", row)
            for field in ("receipts", "workCosts"):
                self.assertRegex(row[field], r"^[0-9]+$", row)
            if source != "enterprise":
                self.assertEqual(int(row["workCosts"]), 0, row)

        benefits = [
            (row["personId"], row["source"], int(row["receipts"]))
            for row in livelihoods.values()
            if row["source"] in {"grant", "pension"}
        ]
        self.assertCountEqual(
            benefits, [("P-009", "grant", 600), ("P-010", "pension", 1600)]
        )

    def test_island_cash_collection(self):
        sites = self.table("country/sites")
        counter = sites["BK-006"]
        self.assertEqual(counter["settlementId"], sites["TR-001"]["settlementId"])
        self.assertEqual(counter["operator"], "SNB")
        self.assertIn("pension", counter["services"])
        budgets = self.table("country/budgets", "householdId")
        island = budgets["HH-0000003"]
        self.assertEqual(int(island["transport"]), 2 * 180)
        # If neither payment is collected, the household saves the fare.
        without_ferry = (
            int(island["closingFunds"])
            + int(island["transport"])
            - int(island["received"])
            - 1600
        )
        self.assertEqual(without_ferry, -2260)

    def test_january_cash_balances(self):
        budgets = self.table("country/budgets", "householdId")
        self.assertEqual(budgets.keys(), self.table("country/households").keys())
        livelihoods = self.table("country/livelihoods", optional=("personId",))
        expenses = (
            "food",
            "rent",
            "utilities",
            "transport",
            "school",
            "health",
            "other",
            "loanPayments",
        )
        for home, row in budgets.items():
            amounts = {}
            for field in (
                "openingFunds",
                "received",
                "sent",
                *expenses,
                "ownFood",
                "closingFunds",
            ):
                self.assertRegex(row[field], r"^[0-9]+$", (home, field))
                amounts[field] = int(row[field])
            self.assertEqual(amounts["sent"], 1800 if home == "HH-0000006" else 0, home)
            self.assertEqual(
                amounts["received"], 1800 if home == "HH-0000003" else 0, home
            )
            income = sum(
                int(job["receipts"]) - int(job["workCosts"])
                for job in livelihoods.values()
                if job["householdId"] == home
            )
            self.assertEqual(
                amounts["closingFunds"],
                amounts["openingFunds"]
                + income
                + amounts["received"]
                - amounts["sent"]
                - sum(amounts[field] for field in expenses),
                home,
            )

    def test_household_resources_match_january_budgets(self):
        resources = self.table(
            "country/resources",
            "householdId",
            optional=("bank", "wallet", "loanPurpose"),
        )
        budgets = self.table("country/budgets", "householdId")
        institutions = self.table("country/institutions", "code")
        self.assertEqual(resources.keys(), budgets.keys())
        for home, row in resources.items():
            budget = budgets[home]
            for field in ("cash", "bankFunds", "walletFunds"):
                self.assertRegex(row[field], r"^[0-9]+$", row)
            total = int(row["cash"]) + int(row["bankFunds"]) + int(row["walletFunds"])
            self.assertEqual(total, int(budget["openingFunds"]), home)
            self.assertEqual(row["tenure"] == "rent", int(budget["rent"]) > 0, home)
            self.assertEqual(
                bool(row["loanPurpose"]), int(budget["loanPayments"]) > 0, home
            )
            if row["bank"]:
                self.assertIn(
                    institutions[row["bank"]]["kind"],
                    {"commercial-bank", "community-bank"},
                )
            else:
                self.assertEqual(int(row["bankFunds"]), 0, home)
            if row["wallet"]:
                self.assertEqual(
                    institutions[row["wallet"]]["kind"], "mobile-money-provider"
                )
            else:
                self.assertEqual(int(row["walletFunds"]), 0, home)
