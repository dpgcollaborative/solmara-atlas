"""Check the authored health assumptions and the stories built on them."""

import csv
import re
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from datetime import date
from itertools import pairwise
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_locations import rows

ROOT = Path(__file__).resolve().parents[1]
YEARS = {"2024", "2025", "2026"}


class HealthProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zones = {p["zone"] for p in rows("administrative/solmara-gazetteer.csv")}
        cls.coverage = {
            (r["indicator"], r["zone"], r["year"]): int(r["percent"])
            for r in rows("health/coverage.csv")
        }
        cls.facilities = {r["id"]: r for r in rows("health/facilities.csv")}

    def test_coverage_is_complete_and_plausible(self):
        indicators = {k[0] for k in self.coverage}
        self.assertEqual(
            set(self.coverage),
            {(i, z, y) for i in indicators for z in self.zones for y in YEARS},
        )
        self.assertEqual(len(rows("health/coverage.csv")), len(self.coverage))
        for zone in self.zones:
            for year in YEARS:
                value = {i: self.coverage[i, zone, year] for i in indicators}
                for low, high in (
                    ("antenatal-four-visits", "antenatal-first-visit"),
                    ("penta-3", "penta-1"),
                    ("measles-1", "penta-1"),
                ):
                    self.assertLess(value[low], value[high], (zone, year))
                self.assertTrue(all(30 <= v < 100 for v in value.values()), value)
            # Coverage improves slowly and never jumps between years.
            for i in indicators:
                steps = [self.coverage[i, zone, y] for y in sorted(YEARS)]
                self.assertTrue(
                    all(0 <= b - a <= 2 for a, b in pairwise(steps)),
                    (i, zone, steps),
                )

    def test_conditions_have_twelve_months_that_average_one(self):
        conditions = {r["id"]: r for r in rows("health/conditions.csv")}
        months = defaultdict(dict)
        for r in rows("health/seasonality.csv"):
            months[r["conditionId"]][int(r["month"])] = float(r["factor"])
        self.assertEqual(set(months), set(conditions))
        for key, factors in months.items():
            self.assertEqual(sorted(factors), list(range(1, 13)), key)
            self.assertAlmostEqual(sum(factors.values()) / 12, 1, places=6, msg=key)
        rates = defaultdict(set)
        for r in rows("health/condition-rates.csv"):
            self.assertIn(r["conditionId"], conditions)
            self.assertGreaterEqual(float(r["casesPer1000"]), 0)
            rates[r["conditionId"]].add(r["zone"])
        self.assertEqual(rates, {k: self.zones for k in conditions})

    def test_reporting_and_supply_cover_each_zone_and_season(self):
        reporting = rows("health/reporting.csv")
        self.assertEqual(
            {(r["zone"], r["season"]) for r in reporting},
            {(z, s) for z in self.zones for s in ("dry", "rainy")},
        )
        for r in reporting:
            total = sum(
                int(r[k]) for k in ("onTimePercent", "latePercent", "missingPercent")
            )
            self.assertEqual(total, 100, r)
        supply = {r["zone"]: r for r in rows("health/vaccine-supply.csv")}
        self.assertEqual(set(supply), self.zones)
        for r in supply.values():
            self.assertLess(int(r["reorderAtWeeks"]), int(r["fullStockWeeks"]))
            self.assertGreaterEqual(
                int(r["missedDeliveryRainyPercent"]), int(r["missedDeliveryDryPercent"])
            )

    def test_staffing_covers_every_facility(self):
        staffing = {r["facilityId"]: r for r in rows("health/staffing.csv")}
        self.assertEqual(set(staffing), set(self.facilities))
        for key, r in staffing.items():
            level = self.facilities[key]["level"]
            self.assertGreaterEqual(int(r["nurses"]), 1, key)
            if "planned-delivery" in self.facilities[key]["services"]:
                self.assertGreaterEqual(int(r["midwives"]), 1, key)
            if level == "nursing-station":
                self.assertLessEqual(int(r["midwives"]), 1, key)
        # Aurela Aldaven works here.
        self.assertGreaterEqual(int(staffing["HC-001"]["midwives"]), 1)

    def test_midwives_can_attend_the_births_they_serve(self):
        staffing = {r["facilityId"]: int(r["midwives"]) for r in rows("health/staffing.csv")}
        served = defaultdict(int)
        communes = defaultdict(int)
        for p in rows("administrative/solmara-gazetteer.csv"):
            communes[p["commune_code"]] += int(p["residents"])
        for f in self.facilities.values():
            key = f["id"]
            while "hospital" not in self.facilities[key]["level"]:
                key = self.facilities[key]["refersTo"]
            served[key] += int(f["catchmentPopulation"])
            if f["level"] == "health-centre" and "planned-delivery" in f["services"]:
                # One midwife cannot always be on call.
                self.assertGreaterEqual(staffing[f["id"]], 2, f["id"])
                served[f["id"]] = communes[f["communeCode"]]
        for key, people in served.items():
            births = people * 23728 / 1318200
            self.assertLess(births / staffing[key], 200, key)

    def test_hospital_nurses_follow_the_beds(self):
        staffing = {r["facilityId"]: int(r["nurses"]) for r in rows("health/staffing.csv")}
        for r in rows("health/infrastructure.csv"):
            if "hospital" in self.facilities[r["facilityId"]]["level"]:
                ratio = staffing[r["facilityId"]] / int(r["beds"])
                self.assertTrue(0.85 <= ratio <= 1.5, (r["facilityId"], ratio))

    def test_infrastructure_covers_every_facility(self):
        table = {r["facilityId"]: r for r in rows("health/infrastructure.csv")}
        self.assertEqual(set(table), set(self.facilities))
        known = {r["id"]: r for r in rows("context/facilities.csv")}
        for key, r in table.items():
            f = self.facilities[key]
            hospital = "hospital" in f["level"]
            self.assertIn(r["power"], {"grid", "grid-backup", "solar-battery"}, key)
            self.assertIn(r["connection"], {"fixed", "intermittent", "offline-radio"}, key)
            self.assertIn(r["water"], {"piped", "borehole", "rainwater", "carried"}, key)
            for column in ("reliablePower", "runningWater"):
                self.assertIn(r[column], {"yes", "no"}, key)
            if r["power"] != "grid":
                self.assertEqual(r["reliablePower"], "yes", key)
            self.assertEqual(r["runningWater"] == "yes", r["water"] in {"piped", "borehole"})
            if key in known:
                for column in ("power", "connection"):
                    self.assertEqual(r[column], known[key][column], key)
            self.assertEqual(int(r["beds"]) > 0, "planned-delivery" in f["services"], key)
            if hospital:
                self.assertEqual(r["power"], "grid-backup", key)
        # The atlas says that Fenyr has no road or mobile signal.
        self.assertEqual(table["HF-055"]["connection"], "offline-radio")

    def test_story_people_and_events(self):
        people = {p["id"]: p for p in rows("country/people.csv")}
        staff = {s["id"]: s for s in rows("health/staff.csv")}
        sites = set(self.facilities) | {s["id"] for s in rows("country/sites.csv")}
        names = {(p["givenName"], p["familyName"]) for p in people.values()}
        existing = {s["name"] for s in rows("country/staff.csv")}
        existing |= {" ".join(n) for n in names}
        for key, s in staff.items():
            self.assertRegex(key, r"^STF-2\d\d$")
            self.assertIn(s["facilityId"] or "HF-001", sites)
            self.assertNotIn(s["name"], existing)
            self.assertTrue(s["reportsTo"] == "" or s["reportsTo"] in staff)
        self.assertEqual(len({s["name"] for s in staff.values()}), len(staff))

        stories = {s["id"]: s for s in rows("health/stories.csv")}
        self.assertGreaterEqual(len(stories), 6)
        taken = {s["id"] for s in rows("country/scenarios.csv")}
        self.assertTrue(taken.isdisjoint(stories))
        published = {e["id"]: e for e in rows("country/timeline.csv")}
        events = {e["id"]: e for e in rows("health/timeline.csv")}
        self.assertTrue(set(events).isdisjoint(published))
        told = set()
        for key, e in events.items():
            self.assertTrue(151 <= int(re.fullmatch(r"E-(\d+)", key)[1]) <= 199)
            day = date.fromisoformat(e["date"])
            self.assertEqual(
                e["phase"], "history" if day < date(2026, 1, 1) else "scenario"
            )
            self.assertIn(e["siteId"] or "HF-001", sites)
            self.assertIn(e["storyId"], stories)
            told.add(e["storyId"])
            if e["personId"]:
                self.assertIn(e["personId"], people)
            if e["staffId"]:
                self.assertIn(e["staffId"], staff)
        self.assertEqual(told, set(stories))
        for s in stories.values():
            self.assertTrue(all(v.strip() for v in s.values()), s["id"])

        # Nela is born on 12 March and is six weeks old at her first visit.
        birth = date.fromisoformat(published["E-012"]["date"])
        visit = next(
            e
            for e in events.values()
            if e["storyId"] == "SCN-31" and e["siteId"] == "HC-001"
        )
        self.assertEqual((date.fromisoformat(visit["date"]) - birth).days, 42)

    def test_no_district_wins_every_measure_for_the_midwife(self):
        staffing = {r["facilityId"]: r for r in rows("health/staffing.csv")}
        births = {"XS-0103": 1140, "XS-0302": 1516, "XS-0303": 1567}
        midwives = dict.fromkeys(births, 0)
        for key, f in self.facilities.items():
            if f["districtCode"] in births:
                midwives[f["districtCode"]] += int(staffing[key]["midwives"])
        load = {d: births[d] / midwives[d] for d in births}
        walk = dict.fromkeys(births, 0)
        places = {
            p["place_id"]: p for p in rows("administrative/solmara-gazetteer.csv")
        }
        for r in rows("health/hospital-access.csv"):
            district = places[r["settlementId"]]["district_code"]
            if district in births and r["season"] == "rainy" and r["minutes"]:
                if r["mode"] == "mixed":
                    walk[district] = max(walk[district], int(r["minutes"]))
        self.assertEqual(max(load, key=load.get), "XS-0103")
        self.assertEqual(max(births, key=births.get), "XS-0303")
        self.assertEqual(max(walk, key=walk.get), "XS-0302")

    def test_hospital_access_covers_every_commune_seat(self):
        access = rows("health/hospital-access.csv")
        self.assertEqual(len(access), 66 * 2 * 2)
        for r in access:
            self.assertEqual(bool(r["minutes"]), bool(r["hospitalId"]))
            if r["hospitalId"]:
                self.assertIn("hospital", self.facilities[r["hospitalId"]]["level"])
        quickest = {
            (r["settlementId"], r["season"], r["mode"]): r["minutes"] for r in access
        }
        self.assertEqual(quickest["ST-0516", "dry", "foot"], "0")
        with tempfile.TemporaryDirectory() as temp:
            script = ROOT / "scripts/build_hospital_access.py"
            subprocess.run(
                [sys.executable, "-B", str(script), "--output", temp],
                check=True,
                capture_output=True,
            )
            self.assertEqual(
                (Path(temp) / "hospital-access.csv").read_bytes(),
                (ROOT / "data/health/hospital-access.csv").read_bytes(),
            )

    def test_guide_links_and_wording(self):
        text = (ROOT / "HEALTH.md").read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#]+)", text):
            if not target.startswith("http"):
                self.assertTrue((ROOT / target).exists(), target)
        self.assertIn("health specialist", text)
        self.assertNotIn("\u2014", text)
        for story in rows("health/stories.csv"):
            self.assertIn(story["id"], text)
        self.assertIn("HEALTH.md", (ROOT / "DATA.md").read_text(encoding="utf-8"))

    def test_every_table_is_well_formed(self):
        for path in (ROOT / "data/health").glob("*.csv"):
            with path.open(encoding="utf-8", newline="") as source:
                for row in csv.DictReader(source, strict=True):
                    self.assertNotIn(None, row, path.name)
                    self.assertNotIn(None, row.values(), path.name)


if __name__ == "__main__":
    unittest.main()
