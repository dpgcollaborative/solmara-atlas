"""Check the read-only example against synthetic edge cases and both pilot exports."""

from collections import Counter
import csv
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_mobility as join  # noqa: E402

if __name__ == "__main__":
    PEOPLE = Path(sys.argv.pop(1)).resolve()
MOBILITY = ROOT / "data/mobility"


class Join(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            create table places(place_id, name, households, residents);
            insert into places values('p','Pilot',2,3);
            create table doors(place_id, door_id, building_id, households, residents);
            insert into doors values('p','d','b',2,3);
            create table households(household_id, place_id, door_id, building_id);
            insert into households values('h','p','d','b'), ('i','p','d','b');
            create table members(household_id, age_years);
            insert into members values ('h',5), ('h',17), ('i',100);
        """)
        self.home = dict(
            place_id="p",
            door_id="d",
            building_id="b",
            households="2",
            residents="3",
            profile="chair",
            target="0",
            weather="dry",
            today="blocked",
            proposal="unknown",
        )
        self.empty = dict(
            self.home,
            door_id="e",
            building_id="z",
            households="0",
            residents="0",
            today="accessible",
            proposal="accessible",
        )

    def test_trial_and_unoccupied(self):
        pilot = join.aggregate(self.db, ["p"], [self.home, self.empty])[0]
        self.assertEqual(pilot["empty_doors"], 1)
        self.assertEqual(pilot["doors"], 2)
        (row,) = [r for r in pilot["transitions"] if r["residents"]]
        self.assertEqual(
            (row["today"], row["proposal"], row["changed"]),
            ("blocked", "unknown", True),
        )
        self.assertEqual(
            row["ages"], {"0-4": 0, "5": 1, "6-11": 0, "12-17": 1, "18-64": 0, "65+": 1}
        )

    def test_invalid_joins(self):
        for rows in [
            [],
            [self.home, self.home],
            [self.home, self.empty, self.empty],
            [dict(self.home, place_id="q")],
            [dict(self.home, door_id="q")],
            [dict(self.home, building_id="q")],
            [dict(self.home, residents="4")],
            [dict(self.home, households="0")],
            [dict(self.home, residents="0", households="0")],
            [self.home, dict(self.empty, weather="storm")],
        ]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                join.aggregate(self.db, ["p"], rows)
        self.db.execute("delete from members where age_years=5")
        with self.assertRaises(ValueError):
            join.aggregate(self.db, ["p"], [self.home])

    def test_identity(self):
        self.db.execute(
            "create table scenario(edition,parent,manifest_sha256,as_of,seed)"
        )
        self.db.execute(
            "insert into scenario values('2026.8-P1','2026.8-G2',?,'2026-01-01',2026)",
            (join.G2,),
        )
        join.check_scenario(self.db)
        self.db.execute("update scenario set manifest_sha256='different'")
        with self.assertRaises(ValueError):
            join.check_scenario(self.db)


class Opening(unittest.TestCase):
    def test_release_mismatch(self):
        with patch.object(join, "digest", return_value="different"):
            with self.assertRaisesRegex(ValueError, "M1 release"):
                join.report(PEOPLE, MOBILITY)
        with patch.object(join, "digest", return_value=join.M1):
            with self.assertRaisesRegex(ValueError, "people.sqlite"):
                join.report(PEOPLE, MOBILITY)

    def test_offline_cli(self):
        output = subprocess.check_output(
            [
                sys.executable,
                "-B",
                ROOT / "scripts/population_mobility.py",
                PEOPLE,
                MOBILITY,
            ],
            text=True,
        )
        pilots = json.loads(output)["pilots"]
        self.assertEqual(len(pilots), 6)
        for key, total in (
            ("doors", 47925),
            ("empty_doors", 163),
            ("households", 84972),
            ("residents", 317005),
        ):
            self.assertEqual(sum(p[key] for p in pilots), total)
        ages = Counter()
        with (PEOPLE / "ages.csv").open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                age = int(r["age_years"])
                ages[r["place_id"], age] += int(r["residents"])
        with (MOBILITY / "paired.csv").open(newline="", encoding="utf-8") as f:
            paired = {
                (r["place_id"], int(r["target"]), r["profile"], r["weather"]): int(
                    r["now_feasible"]
                )
                for r in csv.DictReader(f)
            }
        for p in pilots:
            key = p["place_id"], p["target"], p["profile"], p["weather"]
            rows = p["transitions"]
            self.assertEqual(sum(r["residents"] for r in rows), p["residents"])
            for band, start, end in (
                ("0-4", 0, 4),
                ("5", 5, 5),
                ("6-11", 6, 11),
                ("12-17", 12, 17),
                ("18-64", 18, 64),
                ("65+", 65, 100),
            ):
                self.assertEqual(
                    sum(r["ages"][band] for r in rows),
                    sum(ages[key[0], a] for a in range(start, end + 1)),
                )
            feasible = sum(
                r["residents"]
                for r in rows
                if r["today"] in ("unknown", "blocked")
                and r["proposal"] in ("accessible", "assistance")
            )
            self.assertEqual(feasible, paired[key])
            if p["name"] == "Orvan":
                self.assertFalse(any(r["changed"] for r in rows))


if __name__ == "__main__":
    unittest.main()
