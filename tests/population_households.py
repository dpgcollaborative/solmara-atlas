"""On the statistical baseline a residence change, a stay and a scenario birth have distinct effects."""

from collections import Counter
from contextlib import closing
from datetime import date
import csv
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_households as ph  # noqa: E402
from population_profile import load  # noqa: E402

STAGE = Path(sys.argv.pop(1)).resolve()


class Baseline(unittest.TestCase):
    def test_age(self):
        day = date(2026, 1, 1)
        self.assertEqual(ph.attained(date(2020, 1, 2), day), 5)
        self.assertEqual(ph.attained(date(2020, 1, 1), day), 6)
        self.assertEqual(ph.attained(date(2024, 2, 29), day), 1)
        with self.assertRaisesRegex(ValueError, "future"):
            ph.attained(date(2026, 3, 12), day)

    def test_aggregate_measure(self):
        self.assertEqual(
            ph.measures([1, 4, 5, 6, 11, 12, 15, 17, 18, 65, 100]),
            dict(
                age0_4=2,
                age6_11=2,
                age12_14=1,
                age15_17=2,
                age12_17=3,
                age0_17=8,
                age18_plus=3,
                age65_plus=2,
            ),
        )
        self.assertEqual(ph.measures([5])["age6_11"], 0)

    def test_stock(self):
        with closing(ph.open_db(STAGE / "people.sqlite")) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(
                db.execute(
                    "SELECT count(*),sum(residents),count(distinct unit_id),count(distinct door_id) FROM households"
                ).fetchone(),
                (313233, 1318200, 309763, 251817),
            )
            self.assertEqual(
                dict(
                    db.execute(
                        "SELECT household_id,door_id FROM households WHERE household_id IN ('HH-1192561','HH-1224422')"
                    )
                ),
                {"HH-1192561": "D-0516-10012", "HH-1224422": "D-0649-12965"},
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*),COUNT(story_id) FROM members").fetchone(),
                (1318200, 24),
            )
            self.assertEqual(
                list(
                    dict(
                        db.execute(
                            "SELECT age_years,COUNT(*) FROM members GROUP BY 1 ORDER BY 1"
                        )
                    ).values()
                ),
                load()["age_targets"],
            )
            self.assertIsNone(
                db.execute("""SELECT h.household_id FROM households h LEFT JOIN members m USING(household_id)
                GROUP BY 1 HAVING COUNT(m.member_no)<>h.residents OR min(m.member_no)<>1 OR max(m.member_no)<>h.residents OR MAX(age_years)<18 LIMIT 1""").fetchone()
            )
            totals = dict(
                (k, (n, v))
                for k, n, v in db.execute("""SELECT place_id,COUNT(*),SUM(age_years<18)
             FROM households JOIN members USING(household_id) GROUP BY place_id""")
            )
        with (STAGE / "places.csv").open() as fp:
            rows = list(csv.DictReader(fp))
        self.assertEqual(len(rows), 415)
        self.assertEqual(
            totals,
            {r["place_id"]: (int(r["residents"]), int(r["age0_17"])) for r in rows},
        )
        self.assertEqual(
            sum(int(r["residents"]) for r in rows if r["urban"] == "1"), 630600
        )
        self.assertEqual(sum(int(r["age6_11"]) for r in rows), 143108)
        self.assertEqual(sum(int(r["age12_17"]) for r in rows), 142224)

    def test_fixed_people(self):
        with closing(ph.open_db(STAGE / "people.sqlite")) as db:
            actual = dict(
                (p, (h, a))
                for p, h, a in db.execute(
                    "SELECT story_id,household_id,age_years FROM members WHERE story_id IS NOT NULL"
                )
            )
            self.assertEqual(actual["P-011"], ("HH-0000003", 13))
            self.assertEqual(actual["P-017"], ("HH-0000006", 17))
            self.assertEqual(
                db.execute(
                    "SELECT residents FROM households WHERE household_id='HH-0000001'"
                ).fetchone(),
                (4,),
            )
        with (ROOT / "data/country/people.csv").open() as f:
            expected = {
                p["id"]: (
                    p["householdId"],
                    ph.attained(date.fromisoformat(p["birthDate"]), date(2026, 1, 1)),
                )
                for p in csv.DictReader(f)
            }
        self.assertEqual(expected, actual)
        self.assertEqual(Counter(x[0] for x in actual.values())["HH-0000002"], 5)


if __name__ == "__main__":
    unittest.main()
