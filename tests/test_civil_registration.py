"""Check the population tables, registration network, staff and formats."""

import csv
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/country"
NATIONAL = 1318200


def rows(name):
    with (DATA / name).open(encoding="utf-8", newline="") as source:
        found = list(csv.DictReader(source, strict=True))
    assert found, name
    return found


class CivilRegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.areas = {
            r["admin_code"]: r
            for r in rows("../administrative/solmara-administrative-areas.csv")
        }
        cls.places = {
            r["place_id"]: r for r in rows("../administrative/solmara-gazetteer.csv")
        }
        cls.sites = {r["id"]: r for r in rows("services.csv")}
        cls.offices = {r["id"]: r for r in rows("registration-offices.csv")}
        cls.staff = {r["id"]: r for r in rows("registration-staff.csv")}

    def assertNested(self, values):
        """Each area equals the sum of its children, for every key."""
        children = defaultdict(int)
        for (area, *rest), value in values.items():
            children[(self.areas[area]["parent_code"], *rest)] += value
        for (area, *rest), value in values.items():
            if self.areas[area]["adm_level"] != "3":
                self.assertEqual(value, children[(area, *rest)], (area, rest))

    def test_population_by_age_and_sex(self):
        table = {
            (r["areaCode"], r["sex"], r["ageBand"]): int(r["residents"])
            for r in rows("population-by-age.csv")
        }
        self.assertEqual({k[0] for k in table}, set(self.areas))
        self.assertEqual(len(table), 83 * 2 * 17)
        self.assertGreaterEqual(min(table.values()), 0)
        self.assertNested(table)
        for area, row in self.areas.items():
            total = sum(v for k, v in table.items() if k[0] == area)
            self.assertEqual(total, int(row["residents"]), area)
        national = defaultdict(int)
        for (area, sex, band), value in table.items():
            if area == "XS":
                national[sex] += value
                national[band] += value
        self.assertEqual((national["male"], national["female"]), (655696, 662504))
        self.assertEqual(national["0-4"], 116312)
        self.assertEqual(
            sum(national[b] for b in ("65-69", "70-74", "75-79", "80+")), 91283
        )
        # COUNTRY.md assumes even ages inside each band.
        minors = sum(national[b] for b in ("0-4", "5-9", "10-14"))
        self.assertEqual(round(minors + national["15-19"] * 3 / 5), 425397)

    def test_yearly_population(self):
        found = rows("population-by-year.csv")
        self.assertEqual(len(found), 83 * 20)
        values, births = {}, {}
        for r in found:
            key = (r["areaCode"], int(r["year"]))
            self.assertEqual(int(r["male"]) + int(r["female"]), int(r["residents"]))
            births[key] = int(r["estimatedBirths"])
            self.assertAlmostEqual(
                float(r["birthsPer1000"]),
                births[key] * 1000 / int(r["residents"]),
                delta=0.006,
            )
            for sex in ("male", "female"):
                values[(*key, sex)] = int(r[sex])
        self.assertNested(values)
        self.assertNested(births)
        by_age = defaultdict(int)
        for r in rows("population-by-age.csv"):
            by_age[r["areaCode"], 2026, r["sex"]] += int(r["residents"])
        self.assertEqual(by_age, {k: v for k, v in values.items() if k[1] == 2026})
        self.assertEqual(births["XS", 2026], 23728)
        totals = [sum(values["XS", y, s] for s in ("male", "female")) for y in range(2007, 2027)]
        for before, after in zip(totals, totals[1:]):
            self.assertAlmostEqual(after / before, 1.011, places=4)

    def test_registration_coverage(self):
        found = {r["areaCode"]: r for r in rows("registration-coverage.csv")}
        self.assertEqual(set(found), set(self.areas))
        for field in ("estimatedBirths", "registeredWithinOneYear", "under5", "under5Registered"):
            self.assertNested({(k,): int(r[field]) for k, r in found.items()})
        for area, r in found.items():
            births, registered = int(r["estimatedBirths"]), int(r["registeredWithinOneYear"])
            self.assertLessEqual(registered, births)
            self.assertLessEqual(int(r["under5Registered"]), int(r["under5"]))
            self.assertAlmostEqual(
                float(r["withinOneYearPercent"]), registered * 100 / births, delta=0.06
            )
            self.assertAlmostEqual(
                float(r["under5Percent"]),
                int(r["under5Registered"]) * 100 / int(r["under5"]),
                delta=0.06,
            )
        self.assertEqual(int(found["XS"]["estimatedBirths"]), 23728)
        self.assertEqual(int(found["XS"]["under5Registered"]), 105844)
        self.assertEqual(found["XS"]["under5Percent"], "91.0")

    def test_office_network_matches_district_counts(self):
        self.assertTrue(self.offices.keys().isdisjoint(self.sites))
        operators = {r["code"] for r in rows("institutions.csv")}
        counts = Counter()
        for site in self.sites.values():
            if site["kind"] in {"cr-office", "civil-registration-office"}:
                counts[site["districtCode"]] += 1
        names = {s["name"] for s in self.sites.values()}
        for key, office in self.offices.items():
            self.assertRegex(key, r"^CR-[0-9]{3}$")
            self.assertIn(office["operator"], operators)
            self.assertNotIn(office["name"], names)
            names.add(office["name"])
            self.assertIn(office["responsibleArea"], self.areas)
            if office["kind"] == "embassy-desk":
                self.assertFalse(office["settlementId"] or office["communeCode"])
                continue
            place = self.places[office["settlementId"]]
            self.assertEqual(office["communeCode"], place["commune_code"])
            self.assertEqual(office["longitude"], place["longitude"])
            self.assertEqual(office["latitude"], place["latitude"])
            if office["kind"] == "civil-registration-office":
                counts[place["district_code"]] += 1
                self.assertEqual(office["responsibleArea"], place["district_code"])
        for district in rows("districts.csv"):
            self.assertEqual(
                counts[district["districtCode"]],
                int(district["civilOffices"]),
                district["district"],
            )
        kinds = Counter(o["kind"] for o in self.offices.values())
        self.assertEqual(kinds["headquarters"], 1)
        provinces = {
            o["responsibleArea"]
            for o in self.offices.values()
            if o["kind"] == "provincial-office"
        }
        self.assertEqual(provinces, {"XS-01", "XS-02", "XS-03", "XS-04"})

    def test_staff(self):
        people = {r["id"]: r for r in rows("people.csv")}
        known = {r["id"] for r in rows("staff.csv")}
        self.assertTrue(self.staff.keys().isdisjoint(known))
        workplaces = self.sites.keys() | self.offices.keys()
        operators = {r["code"] for r in rows("institutions.csv")}
        taken = {p["givenName"] + " " + p["familyName"] for p in people.values()}
        taken |= {r["name"] for r in rows("staff.csv")}
        for key, person in self.staff.items():
            self.assertRegex(key, r"^STF-[0-9]{2,3}$")
            self.assertIn(person["siteId"], workplaces)
            self.assertIn(person["officeCode"], operators)
            if person["reportsTo"]:
                self.assertIn(person["reportsTo"], self.staff)
                self.assertNotEqual(person["reportsTo"], key)
            name = person["givenName"] + " " + person["familyName"]
            if person["personId"]:
                resident = people[person["personId"]]
                self.assertEqual(name, resident["givenName"] + " " + resident["familyName"])
                self.assertEqual(person["siteId"], resident["siteId"])
            else:
                self.assertNotIn(name, taken)
            taken.add(name)
        registrars = {p["siteId"] for p in self.staff.values() if p["role"] == "Registrar"}
        permanent = {
            k
            for k, s in {**self.sites, **self.offices}.items()
            if s["kind"] in {"cr-office", "civil-registration-office"}
        }
        self.assertEqual(registrars, permanent)

    def test_formats(self):
        found = {r["id"]: r for r in rows("formats.csv")}
        for r in found.values():
            pattern = re.compile(r["pattern"])
            for field in ("example", "secondExample"):
                self.assertTrue(pattern.fullmatch(r[field]), (r["id"], field))
            self.assertFalse(pattern.fullmatch(r["invalidExample"]), r["id"])
        facts = {r["id"]: r["value"] for r in rows("facts.csv")}
        self.assertEqual((facts["alpha2"], facts["alpha3"]), ("XS", "XSM"))
        self.assertTrue(found["mobile-phone"]["example"].startswith(facts["calling-code"]))
        self.assertLessEqual(
            {
                "mobile-phone", "landline", "national-id",
                "population-number", "birth-registration-number", "postcode",
            },
            found.keys(),
        )

    def test_symbols_are_marked_as_proposed(self):
        for name in ("solmara-flag.svg", "solmara-emblem.svg"):
            root = ET.parse(ROOT / "assets/symbols" / name).getroot()
            text = " ".join(root.itertext())
            self.assertIn("Proposed", text)
            self.assertFalse(root.findall(".//{http://www.w3.org/2000/svg}image"))

    def test_population_tables_rebuild_unchanged(self):
        done = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/build_population.py"), "--check"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
