"""Cross-check the alternative numerical method and exported inputs."""

import csv
from pathlib import Path
import sys
import unittest
import json
import sqlite3
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
FOLDER = Path(sys.argv.pop(1))
sys.path.insert(0, str(ROOT / "scripts"))


class Models(unittest.TestCase):
    def test_control(self):
        import field_care

        old = [{"id": 123, "minutes": 2.04, "served": 8}]
        self.assertEqual(field_care.match(old, list(old)), 1)
        with self.assertRaisesRegex(ValueError, "served"):
            field_care.match(old, [old[0] | {"served": 7}])
        with self.assertRaisesRegex(ValueError, "length"):
            field_care.match(old, [])

    def test_inputs(self):
        care = json.loads((FOLDER / "studies/care/summary.json").read_text())
        self.assertEqual(care["baseline"]["places"], 3320)
        self.assertEqual(care["baseline"]["hospitals"], 76)
        self.assertGreater(care["baseline"]["catchments"], 2000)
        self.assertEqual(care["surfaces"], 56)
        with closing(
            sqlite3.connect(
                (FOLDER / "solmara.gpkg").resolve().as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            for run in ("care/places", "water/places"):
                with (FOLDER / "studies" / (run + ".csv")).open() as stream:
                    lines = list(csv.DictReader(stream))
                layer = "care_access" if run.startswith("care") else "water_pressure"
                self.assertEqual(
                    db.execute(f"select count(*) from {layer}").fetchone()[0],
                    len(lines),
                )
            self.assertEqual(
                db.execute("""select count(*) from water_pipes p left join utility_links u on p.link_id=u.id
                where u.id is null or u.water=0 or abs(u.length_m-p.length_m)>.01""").fetchone()[
                    0
                ],
                0,
            )


if __name__ == "__main__":
    unittest.main()
