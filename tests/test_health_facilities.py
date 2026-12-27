"""Check the full health network against the district totals and the map."""

import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_locations import contains, metres, point, rows

ROOT = Path(__file__).resolve().parents[1]
COUNTS = {
    "hospitals": {"referral-hospital", "district-hospital"},
    "healthCentres": {"health-centre"},
    "nursingStations": {"nursing-station"},
}
HOSPITALS = COUNTS["hospitals"]


class HealthFacilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows("health/facilities.csv")
        cls.facilities = {r["id"]: r for r in cls.rows}
        cls.catchments = rows("health/catchments.csv")
        cls.places = {
            r["place_id"]: r for r in rows("administrative/solmara-gazetteer.csv")
        }

    def test_counts_match_every_district(self):
        self.assertEqual(len(self.rows), 261)
        self.assertEqual(
            Counter(r["level"] for r in self.rows),
            {
                "referral-hospital": 1,
                "district-hospital": 13,
                "health-centre": 102,
                "nursing-station": 145,
            },
        )
        for district in rows("country/districts.csv"):
            levels = Counter(
                r["level"]
                for r in self.rows
                if r["districtCode"] == district["districtCode"]
            )
            for field, included in COUNTS.items():
                self.assertEqual(
                    sum(levels[k] for k in included),
                    int(district[field]),
                    (district["district"], field),
                )

    def test_ids_and_names_are_unique(self):
        self.assertEqual(len(self.facilities), len(self.rows))
        names = [r["name"] for r in self.rows]
        self.assertEqual(len(set(names)), len(names))
        # A new site must not take the name of a school, office or shop.
        others = {
            r["name"]
            for r in rows("country/sites.csv") + rows("context/facilities.csv")
            if r["id"] not in self.facilities
        }
        self.assertTrue(others.isdisjoint(names))
        new = sorted(set(self.facilities) - self.published().keys())
        self.assertEqual(new, [f"HF-{n:03}" for n in range(14, 260)])

    def published(self):
        """The 15 permanent health facilities named before this list existed."""
        locations = {r["id"]: r for r in rows("country/locations.csv")}
        known = {}
        for r in rows("context/facilities.csv"):
            if r["id"].startswith("HF-"):
                known[r["id"]] = {
                    k: r[k]
                    for k in (
                        "name",
                        "settlementId",
                        "districtCode",
                        "level",
                        "services",
                    )
                } | {"refersTo": r["refersTo"]}
        for r in rows("country/sites.csv"):
            if r["kind"] == "health-centre":
                known[r["id"]] = {
                    "name": r["name"],
                    "settlementId": r["settlementId"],
                    "level": r["kind"],
                }
        for key, row in known.items():
            row["longitude"] = locations[key]["longitude"]
            row["latitude"] = locations[key]["latitude"]
        self.assertEqual(len(known), 15)
        return known

    def test_existing_facilities_are_unchanged(self):
        for key, expected in self.published().items():
            actual = {field: self.facilities[key][field] for field in expected}
            self.assertEqual(actual, expected, key)
        # The visiting clinic is an outreach stop, outside the permanent count.
        self.assertNotIn("HC-003", self.facilities)
        # HC-002 publishes antenatal and outpatient care, without immunisation.
        self.assertEqual(self.facilities["HC-002"]["services"], "antenatal,outpatient")

    def test_references(self):
        for r in self.rows:
            with self.subTest(id=r["id"]):
                place = self.places[r["settlementId"]]
                self.assertEqual(r["settlementName"], place["name"])
                self.assertEqual(r["communeCode"], place["commune_code"])
                self.assertEqual(r["districtCode"], place["district_code"])
                self.assertTrue(1950 <= int(r["openingYear"]) <= 2025)
                self.assertTrue(all(r["services"].split(",")))
                if r["level"] == "referral-hospital":
                    self.assertEqual(r["refersTo"], "")
                    continue
                target = self.facilities[r["refersTo"]]
                self.assertNotEqual(target["id"], r["id"])
                if r["level"] != "nursing-station":
                    self.assertIn(target["level"], HOSPITALS)
                else:
                    self.assertNotEqual(target["level"], "nursing-station")

    def test_every_referral_chain_ends_at_the_national_hospital(self):
        for key in self.facilities:
            seen = [key]
            while self.facilities[seen[-1]]["refersTo"]:
                seen.append(self.facilities[seen[-1]]["refersTo"])
                self.assertLess(len(seen), 6, seen)
            self.assertEqual(seen[-1], "HF-001")

    def test_points_are_in_their_commune_and_settlement(self):
        script = (ROOT / "assets/atlas-data.js").read_text(encoding="utf-8")
        atlas = json.loads(script.split("=", 1)[1].strip().removesuffix(";"))["atlas"]
        communes = {
            f["properties"]["code"]: f["geometry"]
            for f in atlas["communes"]["features"]
        }
        built = defaultdict(list)
        for f in json.loads(
            (ROOT / "data/country/built-up.geojson").read_text(encoding="utf-8")
        )["features"]:
            built[f["properties"]["settlementId"]].append(f["geometry"])
        published = self.published()
        for r in self.rows:
            with self.subTest(id=r["id"]):
                here = point(r)
                self.assertTrue(contains(communes[r["communeCode"]], here))
                self.assertTrue(
                    any(
                        contains(f["geometry"], here) for f in atlas["land"]["features"]
                    )
                )
                self.assertFalse(
                    any(
                        contains(f["geometry"], here)
                        for f in atlas["lakes"]["features"]
                    )
                )
                if r["id"] not in published:
                    self.assertTrue(
                        any(contains(g, here) for g in built[r["settlementId"]])
                    )
                # Navaro stretches several kilometres from its centre.
                place = self.places[r["settlementId"]]
                limit = {"port-city": 6000, "town": 3000, "market-town": 3000}
                self.assertLess(
                    metres(here, point(place)), limit.get(place["place_type"], 800)
                )
        for a, b in combinations(self.rows, 2):
            self.assertGreater(metres(point(a), point(b)), 35, (a["id"], b["id"]))
        for site in rows("country/locations.csv"):
            for r in self.rows:
                if site["id"] != r["id"]:
                    self.assertGreater(metres(point(site), point(r)), 35, r["id"])

    def test_catchments_cover_everyone_once(self):
        served, homes = Counter(), Counter()
        for r in self.catchments:
            self.assertGreater(int(r["residents"]), 0)
            self.assertIn(
                self.facilities[r["facilityId"]]["level"],
                {"health-centre", "nursing-station"},
            )
            served[r["facilityId"]] += int(r["residents"])
            homes[r["placeId"]] += int(r["residents"])
        keys = [(r["placeId"], r["facilityId"]) for r in self.catchments]
        self.assertEqual(len(set(keys)), len(keys))
        self.assertEqual(
            homes, {k: int(p["residents"]) for k, p in self.places.items()}
        )
        for r in self.rows:
            self.assertEqual(int(r["catchmentPopulation"]), served[r["id"]], r["id"])
            if r["level"] not in HOSPITALS:
                self.assertGreater(served[r["id"]], 0, r["id"])
        self.assertEqual(sum(served.values()), 1318200)

    def test_catchments_stay_inside_the_commune(self):
        # Arnyr has a visiting clinic and no permanent facility. A team from the
        # nearest facility in Vestrel district serves its residents.
        without = {p["commune_code"] for p in self.places.values()} - {
            r["communeCode"] for r in self.rows if r["level"] not in HOSPITALS
        }
        self.assertEqual(without, {"XS-040305"})
        for r in self.catchments:
            place = self.places[r["placeId"]]
            facility = self.facilities[r["facilityId"]]
            self.assertEqual(place["district_code"], facility["districtCode"])
            if place["commune_code"] not in without:
                self.assertEqual(place["commune_code"], facility["communeCode"])

    def test_catchment_sizes_suit_the_kind_of_facility(self):
        for r in self.rows:
            people = int(r["catchmentPopulation"])
            if r["id"] == "HF-010":
                # Ridgegate has 8,100 residents and only this published station.
                self.assertTrue(8100 < people < 12000, people)
            elif r["level"] == "nursing-station":
                self.assertLess(people, 7000, r["id"])
            elif r["level"] == "health-centre":
                self.assertTrue(2000 < people < 20000, (r["id"], people))

    def test_generator_repeats_the_published_files(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "scripts/build_health_facilities.py"),
                    "--output",
                    temp,
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            for name in ("facilities.csv", "catchments.csv", "staffing.csv", "infrastructure.csv"):
                self.assertEqual(
                    (Path(temp) / name).read_bytes(),
                    (ROOT / "data/health" / name).read_bytes(),
                    name,
                )


if __name__ == "__main__":
    unittest.main()
