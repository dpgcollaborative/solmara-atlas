"""Exercise the fourteen-hospital P2 update on a fresh temporary copy only."""

from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_walks  # noqa: E402
import population_access as pa  # noqa: E402
import population_households as ph  # noqa: E402
import reconcile_population as rp  # noqa: E402
import reconcile_sites as rs  # noqa: E402
import reconcile_sites_doors as rd  # noqa: E402

DATA = ROOT / "data"
G2 = DATA / "reference"
P1 = DATA / "population"


class Guard(unittest.TestCase):
    def test_refuse_parent_and_existing_results(self):
        with self.assertRaisesRegex(ValueError, "sealed|P2"):
            rd.build(G2, P1, P1)
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            (p / "people.sqlite").symlink_to(P1 / "people.sqlite")
            with self.assertRaisesRegex(ValueError, "P2"):
                rd.build(G2, p, p)

    def test_refuse_sealed_ancestor(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            (p / "SHA256SUMS").touch()
            (p / "population").mkdir()
            with self.assertRaisesRegex(ValueError, "sealed"):
                rd.build(G2, p, p / "population")


class Refit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.p = Path(temp.name) / "population"
        cls.d = Path(temp.name) / "directory"
        rp.build(DATA / "country", G2, P1, cls.p)
        rs.build(DATA, G2, DATA / "infrastructure", cls.d)
        with closing(ph.open_db(cls.p / "people.sqlite")) as db:
            cls.ages = list(
                db.execute("SELECT age_years,count(*) FROM members GROUP BY age_years")
            )
        cls.total = rd.build(G2, cls.d, cls.p)
        cls.summary = json.loads((cls.p / "access/summary.json").read_text())

    def test_access_by_mode(self):
        total = self.total
        self.assertEqual(self.summary["all"], total)
        self.assertEqual(total["residents"], 1318200)
        self.assertEqual((total["dry60"], total["rainy60"]), (1058380, 845416))
        self.assertEqual(total["dry_pyr_cut"], 10218)
        self.assertEqual(total["rainy_foot_cut"], 18594)
        self.assertEqual(total["dry_pyr60"], total["dry60"])
        self.assertGreater(total["rainy_foot60"], 237766)
        self.assertLess(total["rainy_foot60"], total["rainy60"])
        self.assertEqual(total["lost_hour"], total["dry60"] - total["rainy60"])
        self.assertEqual(self.summary["age_bands"]["0-4"]["residents"], 116312)
        self.assertEqual(self.summary["age_bands"]["65+"]["residents"], 91283)
        self.assertEqual(self.summary["mode_columns"], pa.MODES)

    def test_schema_and_rollup(self):
        for name in ("cells.csv", "places.csv"):
            old = next(ph.read_csv(P1 / "access" / name))
            rows = list(ph.read_csv(self.p / "access" / name))
            self.assertEqual(list(rows[0]), list(old))
            self.assertEqual(len({r["place_id"] for r in rows}), 415)
            for key in (
                "residents",
                "dry60",
                "rainy120",
                "rainy_foot_cut",
                "dry_pyr_cut",
                "dry_pyr60",
            ):
                self.assertEqual(sum(int(r[key]) for r in rows), self.total[key])

    def test_only_travel_columns_change(self):
        with closing(ph.open_db(self.p / "people.sqlite")) as db:
            self.assertEqual(
                list(
                    db.execute(
                        "SELECT age_years,count(*) FROM members GROUP BY age_years"
                    )
                ),
                self.ages,
            )
            self.assertEqual(list(db.execute("PRAGMA integrity_check")), [("ok",)])
            db.execute(
                "ATTACH DATABASE ? AS old",
                ((P1 / "people.sqlite").as_uri() + "?mode=ro",),
            )
            stable = "door_id,place_id,building_id,residents,households,number_state,grid_row,grid_col,coast_code,walk_id,steps,max_grade_pct"
            self.assertIsNone(
                db.execute(
                    f"SELECT {stable} FROM doors EXCEPT SELECT {stable} FROM old.doors LIMIT 1"
                ).fetchone()
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM doors").fetchone(), (251817,)
            )
            self.assertEqual(
                db.execute(
                    "SELECT SUM(residents) FROM doors WHERE place_id='ST-0739' AND rainy_suspended_min IS NULL"
                ).fetchone(),
                (3780,),
            )
            self.assertIsNone(
                db.execute(
                    "SELECT 1 FROM doors WHERE dry_hospital_min > rainy_hospital_min OR dry_foot_min < dry_hospital_min OR rainy_suspended_min < rainy_hospital_min LIMIT 1"
                ).fetchone()
            )
            self.assertIsNone(
                db.execute(
                    "SELECT 1 FROM doors WHERE dry_site='HF-214' OR rainy_site='HF-214' LIMIT 1"
                ).fetchone()
            )
            self.assertIsNotNone(
                db.execute(
                    "SELECT 1 FROM doors WHERE rainy_site='HF-213' LIMIT 1"
                ).fetchone()
            )
            self.assertEqual(
                db.execute("SELECT edition FROM old.scenario").fetchone(),
                ("2026.8-P1",),
            )
            self.assertEqual(
                db.execute("SELECT edition FROM scenario").fetchone(), ("2026.8-P2",)
            )

    def test_reject_repeat(self):
        with self.assertRaises(FileExistsError):
            rd.build(G2, self.d, self.p)

    def test_each_settlement_against_the_original_field_routing_method(self):
        router = field_walks.Router(G2 / "solmara.gpkg")
        hospital_stops = {t.stop for t in rd.hospitals(self.d)}
        self.assertEqual(len(hospital_stops), 13)
        routes = field_walks.networks(router, hospital_stops)
        with closing(ph.open_db(self.p / "people.sqlite")) as db:
            sample = dict(
                db.execute("SELECT place_id,min(door_id) FROM doors GROUP BY place_id")
            )
            self.assertEqual(len(sample), 415)
            with gzip.open(
                G2 / "walks/effective.csv.gz", "rt", encoding="utf-8", newline=""
            ) as stream:
                for row in csv.DictReader(stream):
                    if sample.get(row["place_id"]) != row["door_id"]:
                        continue
                    sample.pop(row["place_id"])
                    times = db.execute(
                        "SELECT "
                        + ",".join(pa.MODES.values())
                        + " FROM doors WHERE door_id=?",
                        (row["door_id"],),
                    ).fetchone()
                    for col, t in zip(pa.MODES.values(), times, strict=True):
                        season, scenario, _ = col.split("_")
                        edge = router.edges[row["edge_id"]]
                        expected, _ = field_walks.join(
                            edge, float(row["fraction"]), *routes[season, scenario]
                        )
                        if expected is None:
                            self.assertIsNone(t)
                        else:
                            self.assertAlmostEqual(
                                t, expected + float(row[f"{season}_walk_min"]), places=6
                            )
            self.assertFalse(sample)


if __name__ == "__main__":
    unittest.main()
