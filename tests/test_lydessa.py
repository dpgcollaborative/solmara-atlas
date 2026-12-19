"""Keep the Venn household's January earnings separate from the planned pharmacy."""

import unittest
from datetime import date

from scripts.build_country import build, read


class LydessaHousehold(unittest.TestCase):
    def test_siblings_receive_two_salaries_before_opening(self):
        home = "HH-0000009"
        residents = [p for p in read("people.csv") if p["householdId"] == home]
        self.assertCountEqual(
            [(p["id"], p["givenName"], p["familyName"], p["role"]) for p in residents],
            [
                ("P-023", "Mirela", "Venn", "Company owner and director"),
                ("P-024", "Ivo", "Venn", "Registered pharmacist"),
            ],
        )
        for person in residents:
            self.assertLessEqual(
                date.fromisoformat(person["birthDate"]), date(2008, 1, 1)
            )
        jobs = [j for j in read("livelihoods.csv") if j["householdId"] == home]
        self.assertCountEqual(
            [(j["personId"], j["source"], int(j["receipts"])) for j in jobs],
            [("P-023", "salary", 16000), ("P-024", "salary", 15000)],
        )
        country = build({p["id"]: p for p in read("locations.csv")})
        household = next(h for h in country["homes"] if h["id"] == home)
        self.assertEqual(household["settlementId"], "ST-0238")
        self.assertEqual(household["income"], 31000)
        self.assertEqual(household["spending"], 18000)
        self.assertEqual(household["closingFunds"], 49000)
        self.assertNotIn("Lydessa Hill Pharmacy", {s["name"] for s in country["sites"]})
