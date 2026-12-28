"""Verify school, visiting and payment scenarios for a complete P2 stage."""

from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from population_households import read_csv  # noqa: E402
import reconcile_population_services as services  # noqa: E402


class Planning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if CREATE:
            services.build(COUNTRY, ROOT / "data/reference", P1, STAGE)
        cls.areas = {r["code"]: r for r in read_csv(STAGE / "area_services.csv")}

    def test_area_joins(self):
        self.assertEqual(len(self.areas), 83)
        for r in read_csv(STAGE / "areas.csv"):
            self.assertEqual(r.items() - self.areas[r["code"]].items(), set())
        for r in read_csv(COUNTRY / "registration-coverage.csv"):
            area = self.areas[r["areaCode"]]
            self.assertEqual(r["estimatedBirths"], area["births"])
            self.assertEqual(r["registeredWithinOneYear"], area["registered_by_one"])
            self.assertEqual(r["under5Registered"], area["under5_registered"])
        for r in read_csv(COUNTRY / "districts.csv"):
            area = self.areas[r["districtCode"]]
            self.assertEqual(r["primarySchools"], area["primary_offerings"])
            self.assertEqual(r["secondarySchools"], area["secondary_offerings"])
        national = self.areas["XS"]
        self.assertEqual(
            (national["primary_demand"], national["secondary_demand"]),
            ("138815", "113779"),
        )
        self.assertEqual(national["missed_by_one"], "2326")

    def test_school_ages_and_routes(self):
        places = {r["place_id"]: r for r in read_csv(STAGE / "places.csv")}
        schools = {r["place_id"]: r for r in read_csv(STAGE / "schools/places.csv")}
        self.assertEqual(set(places), set(schools))
        totals = Counter()
        for k, p in places.items():
            s = schools[k]
            for age, band in [
                ("age6_11", "primary"),
                ("age12_14", "lower"),
                ("age15_17", "upper"),
            ]:
                self.assertEqual(s[age], p[age])
                self.assertLessEqual(int(s[band + "_demand"]), int(p[age]))
            for level in ["primary", "secondary"]:
                for col in ["demand", "offerings", "named"]:
                    field = level + "_" + col
                    for code in [
                        "XS",
                        p["commune_code"],
                        p["district_code"],
                        p["province_code"],
                    ]:
                        totals[code, field] += int(s[field])
        for (code, field), value in totals.items():
            self.assertEqual(int(self.areas[code][field]), value)
        self.assertEqual(
            (STAGE / "schools/named.csv").read_bytes(),
            (P1 / "schools/named.csv").read_bytes(),
        )
        signatures = set()
        for row in read_csv(STAGE / "schools/access.csv"):
            p, band = row["place_id"], row["band"]
            self.assertEqual(row["demand"], schools[p][band + "_demand"])
            signatures.add((p, band, row["season"], row["layout"]))
        self.assertEqual(len(signatures), 415 * 3 * 2 * 3)

    def test_operations_use_the_new_queue(self):
        cases = Counter()
        for r in read_csv(STAGE / "registration/queue.csv"):
            pct = {"quarterly": "50", "quarterly_low_reach": "25"}.get(r["scenario"])
            if pct:
                cases[pct, r["district_code"], r["ferry_id"]] += int(r["new_cases"])
        sums = Counter()
        rows = list(read_csv(STAGE / "operations/calendar.csv"))
        self.assertEqual(len(rows), 14 * 16 * 4 * 2)
        measures = (
            "attempts",
            "held",
            "cancelled",
            "contactable",
            "completed",
            "expired",
            "age_months",
        )
        for r in rows:
            self.assertEqual(
                int(r["contactable"]),
                cases[r["reach_pct"], r["district_code"], r["ferry_id"]],
            )
            self.assertEqual(
                int(r["contactable"]), int(r["completed"]) + int(r["expired"])
            )
            for measure in measures:
                sums[r["cancel_months"], r["plan"], r["reach_pct"], measure] += int(
                    r[measure]
                )
        results = list(read_csv(STAGE / "operations/totals.csv"))
        self.assertEqual(len(results), 128)
        for r in results:
            for measure in measures:
                self.assertEqual(
                    sums.pop((r["cancel_months"], r["plan"], r["reach_pct"], measure)),
                    int(r[measure]),
                )
            self.assertEqual(int(r["missing_by_one"]) + int(r["completed"]), 2326)
        self.assertFalse(sums)
        self.assertEqual(
            (STAGE / "operations/payments.csv").read_bytes(),
            (P1 / "operations/payments.csv").read_bytes(),
        )
        self.assertNotEqual(
            (STAGE / "operations/calendar.csv").read_bytes(),
            (P1 / "operations/calendar.csv").read_bytes(),
        )

    def test_new_stage_only(self):
        with self.assertRaises(FileExistsError):
            services.build(COUNTRY, ROOT / "data/reference", P1, STAGE)


if __name__ == "__main__":
    COUNTRY = ROOT / "data/country"
    P1 = ROOT / "data/population"
    STAGE = Path(sys.argv.pop(1)).resolve()
    CREATE = "--build" in sys.argv
    if CREATE:
        sys.argv.remove("--build")
    unittest.main()
