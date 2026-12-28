"""National consistency must hold locally as well as in aggregate."""

import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[0] = str(ROOT / "scripts")
folder = Path(sys.argv.pop(1)).resolve()
import hillside_country as c  # noqa: E402


class Country(unittest.TestCase):
    def test_equal_totals_do_not_mask_wrong_community(self):
        actual = {"ST-01": (2, 7), "ST-02": (3, 10)}
        c.match(actual, actual, "active")
        with self.assertRaisesRegex(ValueError, "active.*ST-01"):
            c.match(actual, {"ST-01": (2, 8), "ST-02": (3, 9)}, "active")
        with self.assertRaisesRegex(ValueError, "active.*ST-02"):
            c.match(actual, {"ST-01": (2, 7)}, "active")

    def test_move_counts_on_the_correct_day(self):
        with sqlite3.connect(":memory:") as db:
            db.executescript("""
              CREATE TABLE occupancy(household_id,unit_id,residents,valid_from,valid_to);
              CREATE TABLE address_units(id,door_id);
              CREATE TABLE doors(id,place_id);
              INSERT INTO doors VALUES('D1','Old'),('D2','New');
              INSERT INTO address_units VALUES(1,'D1'),(2,'D2');
              INSERT INTO occupancy VALUES('H',1,4,NULL,'2025-11-01'),('H',2,4,'2025-11-01',NULL);
            """)
            self.assertEqual(c.active(db, "2025-10-31"), {"Old": (1, 4)})
            self.assertEqual(c.active(db, "2025-11-01"), {"New": (1, 4)})
            db.execute("UPDATE occupancy SET valid_to=NULL WHERE unit_id=1")
            with self.assertRaisesRegex(ValueError, "multiple|duplicate"):
                c.active(db, "2026-01-01")

    def test_truncated_manifest(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            inventory = root / "country.json"
            inventory.write_text("{}")
            (root / "index.html").write_text("map")
            (root / "SHA256SUMS").write_text(f"{c.digest(inventory)}  country.json\n")
            with self.assertRaisesRegex(ValueError, "[Mm]anifest"):
                c.verify(root)

    def test_national(self):
        report = c.reconcile(folder)
        self.assertEqual(report["places"], 415)
        self.assertEqual(report["administration"], [1, 4, 12, 66])
        self.assertEqual(report["households"], 313233)
        self.assertEqual(report["residents"], 1318200)
        self.assertEqual(report["structures"], 276936)
        self.assertEqual(report["walks"], 252263)
        self.assertEqual(report["houses_revised"], 13)
        self.assertEqual(report["home_population_revised"], 64)
        self.assertEqual(report["national_layer_crs"]["walk_paths"], "EPSG:32744")
        self.assertEqual(report["national_layer_crs"]["places"], "EPSG:4326")
        self.assertEqual(report["walk_wkt_crs"], "EPSG:32744")
        self.assertEqual(report["site_revision"], "2026.8-S1")
        self.assertEqual(report, json.loads((folder / "country.json").read_text()))


if __name__ == "__main__":
    unittest.main()
