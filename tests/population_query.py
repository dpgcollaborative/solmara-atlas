"""Exercise the standalone query against a staged P1 folder."""

from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import population_query as pq  # noqa: E402

if __name__ == "__main__":
    STAGE = Path(sys.argv.pop(1)).resolve()


class PlanningQuery(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run(
            # Retain the Python prefix when the interpreter is bundled with QGIS.
            [sys.executable, "-sB", SCRIPTS / "population_query.py", STAGE, *args],
            capture_output=True,
            text=True,
        )

    def test_standalone_national_and_joint_counts(self):
        result = self.cli("--water-cm", "100")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        row = json.loads(result.stdout)
        self.assertEqual(row["edition"], "2026.8-P1")
        self.assertEqual(row["parent"], "2026.8-G2")
        self.assertEqual(row["as_of"], "2026-01-01")
        self.assertEqual(
            row["counts"],
            dict(residents=1318200, within=539177, over=779023, unreachable=0),
        )
        self.assertEqual(
            row["coastal"],
            dict(residents=32943, within=9545, over=23398, unreachable=0),
        )

    def test_ages_and_empty_cohorts(self):
        row = pq.query(STAGE, min_age=65)
        self.assertEqual(row["counts"]["residents"], 91283)
        self.assertEqual(row["counts"]["over"], 51235)
        self.assertIsNone(row["coastal"])
        self.assertIsNone(row["max_age"])
        middle = pq.query(STAGE, min_age=76, max_age=84)
        self.assertEqual(middle["counts"]["residents"], 18801)
        self.assertEqual(pq.query(STAGE, min_age=100)["counts"]["residents"], 80)
        empty = pq.query(STAGE, area="ST-0739", min_age=100, water_cm=300)
        for key in ("counts", "coastal"):
            self.assertEqual(
                empty[key], dict(residents=0, within=0, over=0, unreachable=0)
            )

    def test_suspension_at_each_scale(self):
        for area, total, cut in (
            ("XS-0303", 79800, 10218),
            ("XS-030310", 10218, 10218),
            ("ST-0739", 3780, 3780),
            ("LC-030310-01", 487, 487),
        ):
            counts = pq.query(STAGE, area=area, mode="suspended")["counts"]
            self.assertEqual((counts["residents"], counts["unreachable"]), (total, cut))
            self.assertEqual(counts["within"] + counts["over"], total - cut)
        foot = pq.query(STAGE, area="XS-03", season="dry", mode="foot", minutes=87.5)
        self.assertEqual(
            foot["counts"],
            dict(residents=219600, within=32006, over=177376, unreachable=10218),
        )

    def test_inclusive_limit_and_shared_door(self):
        with closing(
            sqlite3.connect((STAGE / "people.sqlite").as_uri() + "?mode=ro", uri=True)
        ) as db:
            limit, people = db.execute(
                """SELECT dry_hospital_min, residents FROM doors
                WHERE place_id='ST-0739' AND households>1 ORDER BY dry_hospital_min LIMIT 1"""
            ).fetchone()
            self.assertGreater(people, 1)
            expected = db.execute(
                """SELECT sum(residents) FROM doors WHERE place_id='ST-0739'
                AND dry_hospital_min<=?""",
                (limit,),
            ).fetchone()[0]
        row = pq.query(STAGE, area="ST-0739", season="dry", minutes=limit)
        self.assertEqual(row["counts"]["within"], expected)

    def test_all_routes_against_access_tables(self):
        with (STAGE / "places.csv").open(newline="", encoding="utf-8") as f:
            places = {
                r["place_id"]
                for r in csv.DictReader(f)
                if r["province_code"] == "XS-03"
            }
        with (STAGE / "access/cells.csv").open(newline="", encoding="utf-8") as f:
            rows = [
                r
                for r in csv.DictReader(f)
                if r["place_id"] in places and r["age_band"] == "12-17"
            ]
        for season, mode, key, cm, code in (
            ("dry", "mixed", "dry", 25, 1),
            ("dry", "foot", "dry_foot", 50, 2),
            ("dry", "suspended", "dry_pyr", 200, 4),
            ("rainy", "mixed", "rainy", 100, 3),
            ("rainy", "foot", "rainy_foot", 300, 5),
            ("rainy", "suspended", "rainy_pyr", 300, 5),
        ):
            result = pq.query(
                STAGE,
                area="XS-03",
                min_age=12,
                max_age=17,
                minutes=120,
                season=season,
                mode=mode,
                water_cm=cm,
            )
            coast = [r for r in rows if 0 < int(r["coast_code"]) <= code]
            for name, group in (("counts", rows), ("coastal", coast)):
                with self.subTest(key=key, name=name):
                    n = sum(int(r["residents"]) for r in group)
                    within = sum(int(r[key + "120"]) for r in group)
                    cut = sum(int(r[key + "_cut"]) for r in group)
                    self.assertEqual(
                        result[name],
                        dict(
                            residents=n,
                            within=within,
                            over=n - within - cut,
                            unreachable=cut,
                        ),
                    )

    def test_inputs(self):
        for options in (
            dict(min_age=-1),
            dict(min_age=101),
            dict(max_age=100),
            dict(min_age=5, max_age=4),
            dict(water_cm=75),
            dict(mode="car"),
            dict(season="wet"),
            dict(minutes=-1),
            dict(minutes=float("nan")),
            dict(minutes=float("inf")),
            dict(area="XS-00"),
            dict(area="XS' OR 1=1"),
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                pq.query(STAGE, **options)
        result = self.cli("--area", "XS-00")
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertIn("Unknown area", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_missing_and_unrelated_databases(self):
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path)
            with self.assertRaises(sqlite3.OperationalError):
                pq.query(folder)
            self.assertEqual(list(folder.iterdir()), [])
            with closing(sqlite3.connect(folder / "people.sqlite")) as db:
                db.execute(
                    "CREATE TABLE scenario(edition,parent,manifest_sha256,as_of,seed)"
                )
                db.execute(
                    "INSERT INTO scenario VALUES ('2026.8-P1','other','x','2026-01-01',2026)"
                )
                db.commit()
            with self.assertRaisesRegex(ValueError, "scenario"):
                pq.query(folder)


if __name__ == "__main__":
    unittest.main()
