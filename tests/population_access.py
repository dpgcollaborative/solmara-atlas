"""Cross the sealed walk times and residential terrain cells, holding population fixed."""

from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_access as pa  # noqa: E402
import population_households as ph  # noqa: E402

if __name__ == "__main__":
    STAGE = Path(sys.argv.pop(1)).resolve()
REF = ROOT / "data/reference"


class Access(unittest.TestCase):
    def test_numeric(self):
        self.assertIsNone(pa.minutes(""))
        self.assertEqual(pa.minutes("0.0"), 0)
        self.assertGreater(pa.minutes("60.00001"), 60)
        for v in ("NaN", "-0.1", "-inf", "inf"):
            with self.assertRaises(ValueError):
                pa.minutes(v)
        with self.assertRaisesRegex(ValueError, "outside"):
            pa.indices([[-0.1, -1.0]], (0, 1, 0, 0, 0, -1), (10, 10))
        self.assertEqual(
            pa.indices([[1.1, -0.5], [1, -1]], (0, 1, 0, 0, 0, -1), (2, 2)),
            [(0, 1), (1, 1)],
        )

    def test_known_bad_joins(self):
        expected = {("x", 3, 4): (0, 1, 6, 2)}
        pa.check_cells(expected.copy(), expected)
        bad = [
            {},
            {("x", 3, 4): (1, 1, 6, 2)},
            {("x", 3, 4): (0, 2, 6, 2)},
            {("y", 3, 4): (0, 1, 6, 2)},
        ]
        for c in bad:
            with self.assertRaisesRegex(ValueError, "cell"):
                pa.check_cells(c, expected)

    def test_g2_measures(self):
        expected = json.loads((REF / "walks/summary.json").read_text())
        coast = json.loads((REF / "climate/coast/summary.json").read_text())
        with closing(ph.open_db(STAGE / "people.sqlite")) as db:
            self.assertEqual(
                db.execute("""select count(*),sum(residents),sum(households),
                count(distinct walk_id),sum((number_state='unknown')*residents),
                sum((max_grade_pct is null)*residents),sum((steps>0)*residents)
                from doors""").fetchone(),
                (251817, 1318200, 313233, 251817, 21193, 538, 58),
            )
            self.assertEqual(
                db.execute("""select count(*) from households h left join doors d using(door_id)
                where d.place_id is null or d.place_id<>h.place_id or d.building_id<>h.building_id""").fetchone(),
                (0,),
            )
            for i, rec in enumerate(coast["levels"], 1):
                self.assertEqual(
                    db.execute(
                        "select sum(residents),sum(households) from doors where coast_code between 1 and ?",
                        (i,),
                    ).fetchone(),
                    (rec["home_residents"], rec["home_households"]),
                )
            for season in ("dry", "rainy"):
                for m, source in (
                    ("hospital", ""),
                    ("suspended", "_suspended"),
                    ("foot", "_foot"),
                ):
                    col = season + "_" + m + "_min"
                    within, cut = db.execute(
                        f"select sum(residents*({col}<=60)),sum(residents*({col} is null)) from doors"
                    ).fetchone()
                    self.assertEqual(within, expected[season + source + "_within_hour"])
                    self.assertEqual(cut, expected[season + source + "_unreachable"])

    def test_no_double_count(self):
        rows = list(ph.read_csv(STAGE / "access/cells.csv"))
        unique = {(r["place_id"], r["coast_code"], r["age_band"]) for r in rows}
        self.assertEqual(len(unique), len(rows))
        bands = Counter()
        byplace = Counter()
        for r in rows:
            n = int(r["residents"])
            bands[r["age_band"]] += n
            byplace[r["place_id"]] += n
            for key in pa.MODES:
                self.assertTrue(
                    0
                    <= int(r[key + "60"])
                    <= int(r[key + "120"])
                    <= n - int(r[key + "_cut"])
                )
        self.assertEqual(
            bands,
            {
                "0-4": 116312,
                "5": 23753,
                "6-11": 143108,
                "12-17": 142224,
                "18-64": 801520,
                "65+": 91283,
            },
        )
        self.assertEqual(
            byplace,
            {
                r["place_id"]: int(r["residents"])
                for r in ph.read_csv(STAGE / "places.csv")
            },
        )
        places = list(ph.read_csv(STAGE / "access/places.csv"))
        self.assertEqual(len(places), 415)
        self.assertEqual(sum(int(r["coast100"]) for r in places), 32943)
        self.assertEqual(sum(int(r["pyr_cut"]) for r in places), 10218)
        with closing(ph.open_db(STAGE / "people.sqlite")) as db:
            # Independent query including every member at multi-household doors.
            got = dict(
                db.execute("""select h.place_id, count(*) from members m join households h using(household_id)
               join doors d using(door_id) where age_years>=65 and coast_code between 1 and 3 and rainy_hospital_min>60 group by h.place_id""")
            )
        totals = Counter()
        for r in rows:
            if r["age_band"] == "65+" and int(r["coast_code"]) in (1, 2, 3):
                totals[r["place_id"]] += int(r["residents"]) - int(r["rainy60"])
        self.assertEqual(got, +totals)


if __name__ == "__main__":
    unittest.main()
