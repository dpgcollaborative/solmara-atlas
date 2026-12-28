"""Exercise the A2 and H1 landmark handover on a disposable copy."""

from contextlib import closing
import csv
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import address_search  # noqa: E402
import site_landmarks as sites  # noqa: E402

SOURCE = ROOT / "data/addresses/addresses.gpkg"


class Names(unittest.TestCase):
    def name(self, name="The boat shed", **changes):
        context = dict(sea_m=3000, elevation_m=20, lake_m=3000, river_m=800, farm_m=800)
        return sites.name_for(name, **(context | changes))

    def test_coastal_fringe_and_fresh_water(self):
        self.assertEqual(self.name(sea_m=2000), "The boat shed")
        self.assertEqual(self.name(sea_m=2000, elevation_m=100), "The tool shed")
        self.assertEqual(self.name(lake_m=250), "The boat shed")
        self.assertEqual(self.name(river_m=90), "The riverside shed")
        self.assertEqual(self.name("The net racks", river_m=90), "The drying racks")
        self.assertEqual(self.name(farm_m=120), "The farm shed")
        self.assertEqual(self.name("The old oven"), "The old oven")
        with self.assertRaisesRegex(ValueError, "measurement"):
            self.name(elevation_m=float("nan"))

    def test_reject_original_before_any_writes(self):
        with self.assertRaisesRegex(ValueError, "copy"):
            sites.migrate(SOURCE, SOURCE.parent)


class Migration(unittest.TestCase):
    def test_full_register(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
            folder = Path(directory)
            package = folder / SOURCE.name
            housing = folder / "housing.gpkg"
            shutil.copyfile(SOURCE, package)
            shutil.copyfile(SOURCE.with_name(housing.name), housing)
            reports = folder / "audit"
            with closing(sqlite3.connect(housing)) as db, db:
                db.execute("UPDATE housing_edition SET sha256='different parent'")
            with self.assertRaisesRegex(ValueError, "matching H1"):
                sites.migrate(package, reports)
            shutil.copyfile(SOURCE.with_name(housing.name), housing)
            with closing(sqlite3.connect(housing)) as db, db:
                db.execute("UPDATE waymarks SET name='mistake' WHERE fid=1")
            with self.assertRaisesRegex(ValueError, "landmark"):
                sites.migrate(package, reports)
            shutil.copyfile(SOURCE.with_name(housing.name), housing)
            with closing(sqlite3.connect(housing)) as db, db:
                db.execute("UPDATE directions SET previous='mismatch' WHERE fid=1")
            with self.assertRaisesRegex(ValueError, "direction"):
                sites.migrate(package, reports)
            self.assertFalse(reports.exists())
            shutil.copyfile(SOURCE.with_name(housing.name), housing)
            # A report conflict occurs after the database edits. Both files
            # must roll back and still pass the original parent hash check.
            with tempfile.TemporaryDirectory(dir=folder) as occupied:
                (Path(occupied) / "landmark_changes.csv").touch()
                with self.assertRaises(FileExistsError):
                    sites.migrate(package, Path(occupied))
            with closing(sqlite3.connect(package)) as db:
                self.assertEqual(
                    db.execute(
                        "SELECT COUNT(*) FROM address_aliases WHERE kind='alternate'"
                    ).fetchone()[0],
                    0,
                )
            summary = sites.migrate(package, reports)
            self.assertEqual(
                summary, json.loads((reports / "landmarks.json").read_text())
            )
            self.assertEqual(summary["places"], 415)
            self.assertEqual(summary["changed_places"], 36)
            self.assertEqual(summary["landmarks"], 72)
            self.assertEqual(summary["directions"], 884)
            self.assertEqual(summary["aliases"], 884)
            for name, count in (("landmark", 72), ("direction", 884)):
                with (reports / (name + "_changes.csv")).open(
                    encoding="utf-8", newline=""
                ) as stream:
                    self.assertEqual(len(list(csv.DictReader(stream))), count)
            with closing(
                sqlite3.connect(package.as_uri() + "?mode=ro", uri=True)
            ) as db:
                db.row_factory = sqlite3.Row
                db.execute("ATTACH ? AS a", (SOURCE.as_uri() + "?mode=ro",))
                db.execute(
                    "ATTACH ? AS old",
                    (SOURCE.with_name("housing.gpkg").as_uri() + "?mode=ro",),
                )
                db.execute("ATTACH ? AS h", (housing.as_uri() + "?mode=ro",))
                self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
                for table in (
                    "structures",
                    "address_units",
                    "occupancy",
                    "address_cases",
                ):
                    # Include every column and both cardinalities, without a
                    # large on-disk sort of the geometry records.
                    before = db.execute(f"SELECT * FROM a.{table} ORDER BY fid")
                    after = db.execute(f"SELECT * FROM main.{table} ORDER BY fid")
                    self.assertTrue(
                        all(x == y for x, y in zip(before, after, strict=True)), table
                    )
                self.assertEqual(
                    db.execute("SELECT count(*) FROM doors").fetchone()[0], 252263
                )
                self.assertFalse(
                    db.execute("""
                    SELECT 1 FROM doors d LEFT JOIN a.doors b ON d.id=b.id
                    LEFT JOIN old.directions c ON c.door_id=d.id
                    WHERE b.id IS NULL OR b.geom!=d.geom OR b.building_id!=d.building_id
                       OR d.label!=coalesce(c.label,b.label) LIMIT 1
                """).fetchone()
                )
                self.assertEqual(
                    db.execute("""
                    SELECT count(*) FROM old.directions c JOIN address_aliases a
                    ON a.door_id=c.door_id AND a.label=c.previous AND a.kind='alternate'
                """).fetchone()[0],
                    884,
                )
                self.assertFalse(db.execute("SELECT 1 FROM h.directions").fetchone())
                self.assertEqual(
                    db.execute("""
                    SELECT count(*) FROM landmarks l JOIN h.waymarks w USING(id)
                    JOIN old.waymarks p USING(id)
                    WHERE l.name=w.name AND l.name=p.name AND l.geom=p.geom
                      AND w.previous IS NULL
                """).fetchone()[0],
                    1560,
                )
                for name in ("net racks", "drying racks"):
                    match = address_search.lookup(
                        db, f"45 m south-east of the {name} Vescen"
                    )
                    self.assertIn(
                        "D-010203-06-100097", {r["door_id"] for r in match["results"]}
                    )


if __name__ == "__main__":
    unittest.main()
