"""Run against a fresh stage or check an already built P2 directory."""

from collections import Counter
from contextlib import closing
from datetime import date
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_households as ph  # noqa: E402
import reconcile_population as rp  # noqa: E402


class Margins(unittest.TestCase):
    def test_no_duplicate_or_negative_age_controls(self):
        places = {
            "ST-1": dict(
                province_code="XS-01", district_code="XS-0101", commune_code="XS-010101"
            )
        }
        controls = {"age_sex": {"bands": ["0-4"]}}
        row = dict(
            areaCode="XS", admLevel="0", sex="male", ageBand="0-4", residents="4"
        )
        for rows in (
            [row, row],
            [row | {"residents": "-1"}],
            [row | {"admLevel": "3"}],
        ):
            with patch.object(ph, "read_csv", return_value=rows):
                with self.assertRaisesRegex(ValueError, "Invalid age control"):
                    rp.controls_by_area(COUNTRY, controls, places)

    def test_registration_mismatch(self):
        area = dict(
            code="XS", level="country", age0_4=10, male=21, female=20, residents=41
        )
        annual = dict(
            areaCode="XS",
            admLevel="0",
            year="2026",
            male="21",
            female="20",
            residents="41",
        )
        for total, registered in ((11, 9), (10, 11)):
            coverage = dict(
                areaCode="XS",
                admLevel="0",
                under5=str(total),
                under5Registered=str(registered),
            )
            with patch.object(ph, "read_csv", side_effect=[[annual], [coverage]]):
                with self.assertRaisesRegex(ValueError, "Under-five"):
                    rp.check_areas(COUNTRY, [area])

    def test_negative_reservations(self):
        with self.assertRaisesRegex(ValueError, "reserved"):
            rp.partition([1], [1], [[-1]])

    def test_reserved(self):
        self.assertEqual(
            rp.partition([1, 1, 3], [2, 3], [[1, 0, 0], [0, 1, 0]]),
            [[1, 0, 1], [0, 1, 2]],
        )
        with self.assertRaisesRegex(ValueError, "reserved"):
            rp.partition([1, 1], [1, 1], [[2, 0], [0, 0]])
        with self.assertRaisesRegex(ValueError, "margin"):
            rp.partition([1, 1], [3], [[0, 0]])

    def test_integer_rounding(self):
        result = rp.partition([11, 8, 6, 3], [11, 12, 5], [[0] * 4 for _ in range(3)])
        self.assertEqual(list(map(sum, result)), [11, 12, 5])
        self.assertEqual(list(map(sum, zip(*result))), [11, 8, 6, 3])
        self.assertEqual(rp.partition([0], [0], [[0]]), [[0]])


class Population(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if CREATE:
            rp.build(COUNTRY, ROOT / "data/reference", P1, STAGE)
        cls.places = {r["place_id"]: r for r in ph.read_csv(STAGE / "places.csv")}
        cls.areas = {r["code"]: r for r in ph.read_csv(STAGE / "areas.csv")}

    def test_age_sex_all_locations(self):
        published = list(ph.read_csv(COUNTRY / "population-by-age.csv"))
        self.assertEqual(list(ph.read_csv(STAGE / "area_age_sex.csv")), published)
        bands = [r["ageBand"] for r in ph.read_csv(COUNTRY / "age-bands.csv")]
        observed = Counter()
        national = Counter()
        hist = {}
        for r in ph.read_csv(STAGE / "ages.csv"):
            key, age, n = r["place_id"], int(r["age_years"]), int(r["residents"])
            self.assertNotIn((key, age), hist)
            hist[key, age] = n
            national[age] += n
            self.assertEqual(n, int(r["male"]) + int(r["female"]))
            p = self.places[key]
            for sex in ("male", "female"):
                self.assertGreaterEqual(int(r[sex]), 0)
                for code in [
                    "XS",
                    p["province_code"],
                    p["district_code"],
                    p["commune_code"],
                ]:
                    observed[code, sex, bands[min(age // 5, 16)]] += int(r[sex])
        self.assertEqual(len(hist), 415 * 101)
        self.assertEqual(len(observed), 2822)
        for r in published:
            self.assertEqual(
                observed[r["areaCode"], r["sex"], r["ageBand"]], int(r["residents"])
            )
        self.assertEqual(
            [national[i] for i in range(101)],
            json.loads((P1 / "controls.json").read_text())["age_targets"],
        )
        with closing(ph.open_db(STAGE / "people.sqlite")) as db:
            for key, age, n in db.execute("""SELECT place_id, age_years, count(*)
                FROM households JOIN members USING(household_id) GROUP BY 1,2"""):
                self.assertEqual(hist.pop((key, age)), n)
        self.assertEqual(sum(hist.values()), 0)

    def test_every_area(self):
        self.assertEqual(len(self.areas), 83)
        self.assertEqual(len(self.places), 415)
        for r in ph.read_csv(COUNTRY / "population-by-year.csv"):
            if r["year"] == "2026":
                for k in ("residents", "male", "female"):
                    self.assertEqual(self.areas[r["areaCode"]][k], r[k])
        for r in ph.read_csv(COUNTRY / "registration-coverage.csv"):
            self.assertEqual(self.areas[r["areaCode"]]["age0_4"], r["under5"])
            self.assertLessEqual(int(r["under5Registered"]), int(r["under5"]))
        navaro = next(
            r
            for r in self.areas.values()
            if r["level"] == "commune" and r["name"] == "Navaro"
        )
        self.assertEqual(int(navaro["age0_4"]), 19884)
        before = next(
            r for r in ph.read_csv(P1 / "areas.csv") if r["code"] == navaro["code"]
        )
        self.assertEqual(int(before["age0_4"]), 19143)
        rows = list(ph.read_csv(STAGE / "discrepancies.csv"))
        self.assertEqual(len(rows), 83 * 17)
        self.assertTrue(all(r["reconciled"] == r["published"] for r in rows))
        self.assertTrue(any(r["p1"] != r["published"] for r in rows))

    def test_all_cohorts(self):
        groups = dict(
            age0_4=(0, 5),
            age6_11=(6, 12),
            age12_14=(12, 15),
            age15_17=(15, 18),
            age12_17=(12, 18),
            age0_17=(0, 18),
            age18_plus=(18, 101),
            age65_plus=(65, 101),
        )
        cells = Counter()
        for r in ph.read_csv(STAGE / "ages.csv"):
            key = r["place_id"]
            for field, (lo, hi) in groups.items():
                if lo <= int(r["age_years"]) < hi:
                    cells[key, field] += int(r["residents"])
            for field in ("male", "female", "residents"):
                cells[key, field] += int(r[field])
        rollup = Counter()
        for key, p in self.places.items():
            for field in (*groups, "male", "female", "residents"):
                self.assertEqual(cells[key, field], int(p[field]))
                for code in (
                    "XS",
                    p["province_code"],
                    p["district_code"],
                    p["commune_code"],
                ):
                    rollup[code, field] += int(p[field])
        for (code, field), n in rollup.items():
            self.assertEqual(int(self.areas[code][field]), n)
        self.assertEqual(rollup["XS", "age6_11"], 143108)
        self.assertEqual(rollup["XS", "age12_17"], 142224)

    def test_residence_and_stories(self):
        with closing(ph.open_db(STAGE / "people.sqlite")) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            db.execute(
                "ATTACH DATABASE ? AS old",
                ((P1 / "people.sqlite").as_uri() + "?mode=ro",),
            )
            self.assertEqual(
                db.execute("SELECT edition FROM scenario").fetchone(), ("2026.8-P2",)
            )
            for table in ["places", "households", "doors", "members"]:
                fields = (
                    "household_id,member_no,story_id" if table == "members" else "*"
                )
                if table == "doors" and (STAGE / "access/summary.json").is_file():
                    # The full hospital network changes the two destinations
                    # and their travel times. The access suite verifies them.
                    travel = {
                        f"{season}_{field}"
                        for season in ("dry", "rainy")
                        for field in (
                            "site",
                            "hospital_min",
                            "foot_min",
                            "suspended_min",
                        )
                    }
                    old = [r[1] for r in db.execute("PRAGMA old.table_info(doors)")]
                    self.assertEqual(
                        old, [r[1] for r in db.execute("PRAGMA main.table_info(doors)")]
                    )
                    fields = ",".join(col for col in old if col not in travel)
                for a, b in [("main", "old"), ("old", "main")]:
                    self.assertIsNone(
                        db.execute(
                            f"SELECT {fields} FROM {a}.{table} EXCEPT SELECT {fields} FROM {b}.{table} LIMIT 1"
                        ).fetchone()
                    )
            stories = {
                k: (h, a)
                for k, h, a in db.execute(
                    "SELECT story_id,household_id,age_years FROM members WHERE story_id IS NOT NULL"
                )
            }
            self.assertEqual(len(stories), 24)
            self.assertEqual(
                stories,
                {
                    r["id"]: (
                        r["householdId"],
                        ph.attained(date.fromisoformat(r["birthDate"])),
                    )
                    for r in ph.read_csv(COUNTRY / "people.csv")
                },
            )
            self.assertIsNone(
                db.execute("""SELECT household_id FROM members GROUP BY 1
                HAVING max(age_years) < max(18,coalesce(max(case when age_years < 18 then age_years end),0)+16) LIMIT 1""").fetchone()
            )
            self.assertNotIn(
                "sex", [r[1] for r in db.execute("PRAGMA table_info(members)")]
            )

    def test_do_not_overwrite(self):
        with self.assertRaises(FileExistsError):
            rp.build(COUNTRY, ROOT / "data/reference", P1, STAGE)


if __name__ == "__main__":
    P1 = ROOT / "data/population"
    COUNTRY = Path(sys.argv.pop(1)).resolve()
    STAGE = Path(sys.argv.pop(1)).resolve()
    CREATE = "--build" in sys.argv
    if CREATE:
        sys.argv.remove("--build")
    unittest.main()
