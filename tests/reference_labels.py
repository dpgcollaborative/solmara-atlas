"""Exercise the label migration against read-only snapshots and an in-memory copy."""

from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import unittest

import shapely as s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import address_search  # noqa: E402
import reference_labels as labels  # noqa: E402


def sample(db, places):
    db.row_factory = sqlite3.Row
    for schema, name in [
        ("a3", "field/addresses/addresses.gpkg"),
        ("g2", "growth/national/growth.gpkg"),
    ]:
        path = ROOT / "data" / name
        db.execute(f"ATTACH DATABASE ? AS {schema}", (path.as_uri() + "?mode=ro",))
    db.execute("CREATE TABLE sample(id TEXT PRIMARY KEY)")
    db.executemany("INSERT INTO sample VALUES (?)", ((key,) for key in places))
    db.execute(
        "CREATE TABLE localities AS SELECT * FROM a3.localities WHERE id IN sample"
    )
    for layer in ("doors", "structures", "lots", "gates", "lanes", "landmarks"):
        if layer in ("lanes", "gates"):
            source = f"g2.{layer}"
        elif layer == "landmarks":
            source = "a3.landmarks"
        else:
            columns = [
                "g.geom" if name == "geom" else f"d.{name}"
                for _, name, *_ in db.execute(f"PRAGMA a3.table_info({layer})")
            ]
            source = f"(SELECT {','.join(columns)} FROM a3.{layer} d JOIN g2.{layer} g ON g.id=d.id)"
        db.execute(
            f"CREATE TABLE {layer} AS SELECT * FROM {source} WHERE place_id IN sample"
        )
        db.execute(f"CREATE UNIQUE INDEX {layer}_key ON {layer}(id)")
        db.execute(f"CREATE INDEX {layer}_place ON {layer}(place_id)")
    db.execute("CREATE INDEX gates_link ON gates(door_id)")
    db.execute("CREATE INDEX doors_label ON doors(place_id,label)")
    db.execute("CREATE TABLE address_cases AS SELECT * FROM a3.address_cases")
    db.execute("CREATE TABLE address_aliases AS SELECT * FROM a3.address_aliases")
    db.execute(
        "CREATE TABLE address_units AS SELECT * FROM a3.address_units WHERE door_id IN (SELECT id FROM main.doors)"
    )
    db.execute("CREATE TABLE premises AS SELECT * FROM a3.premises")


class ReferenceLabels(unittest.TestCase):
    def test_junction_continuity(self):
        lines = [
            s.LineString([(0, 0), (0, 8)]),
            s.LineString([(1, 21), (0, 8)]),
            s.LineString([(0, 8), (9, 8)]),
            s.LineString([(0, 42), (1, 22)]),
        ]
        self.assertEqual(
            {frozenset(chain) for chain in labels.chains(lines)},
            {frozenset((0, 1)), frozenset((2,)), frozenset((3,))},
        )

    def test_updated_location(self):
        with closing(sqlite3.connect(":memory:", uri=True)) as db:
            sample(
                db,
                (
                    "ST-0516",
                    "ST-0238",
                    "ST-0904",
                    "ST-0649",
                    "ST-0012",
                    "ST-0325",
                    "LC-030205-07",
                ),
            )
            metrics = labels.apply(db)
            self.assertGreater(metrics["changed_labels"], 10000)
            self.assertGreater(metrics["changed_neighbourhoods"], 1000)
            for sql in [
                """SELECT d.id FROM main.doors d JOIN a3.doors a USING(id)
                WHERE d.label<>a.label AND (d.basis<>'generated' OR d.id='D-0516-134805'
                OR d.id IN (SELECT context_door_id FROM address_cases UNION SELECT target_door_id FROM address_cases))""",
                """SELECT d.id FROM main.doors d JOIN structures s ON d.building_id=s.id
                JOIN lots l ON l.id=s.parcel_id WHERE d.neighbourhood<>l.neighbourhood""",
                """SELECT id FROM main.doors WHERE (number_state='assigned')<>(number IS NOT NULL)
                OR (number_state='inapplicable')<>(street IS NULL)
                OR (place_id='ST-0904' AND street IS NOT NULL)""",
                """SELECT place_id,street,number FROM main.doors WHERE number IS NOT NULL
                GROUP BY 1,2,3 HAVING count(distinct building_id)>1""",
                """SELECT place_id,street FROM main.doors WHERE street IS NOT NULL
                EXCEPT SELECT place_id,name FROM (SELECT place_id,name FROM lanes UNION SELECT place_id,name FROM g2.axes)""",
                """SELECT d.id,a.label FROM main.doors d JOIN a3.doors a USING(id)
                WHERE d.label<>a.label EXCEPT SELECT door_id,label FROM main.address_aliases
                WHERE kind='alternate' AND evidence LIKE '2026.8-A3%'""",
                """SELECT * FROM a3.address_aliases EXCEPT SELECT * FROM main.address_aliases""",
                """SELECT * FROM a3.address_cases EXCEPT SELECT * FROM main.address_cases""",
                """SELECT d.id FROM a3.doors a CROSS JOIN main.doors d ON a.place_id=d.place_id AND a.label=d.label
                WHERE d.number IS NOT NULL AND a.building_id<>d.building_id""",
            ]:
                self.assertIsNone(db.execute(sql).fetchone(), sql)
            row = address_search.lookup(db, "PR-007")["results"][0]
            self.assertEqual(row["label"], "6 Orchard Lane")
            row = address_search.lookup(db, "D-0238-07070 2 West Coast Road")[
                "results"
            ][0]
            self.assertEqual(row["matched_label"], "2 West Coast Road")
            self.assertNotEqual(row["label"], row["matched_label"])
            row = db.execute(
                "SELECT label FROM main.doors WHERE id='D-0904-100271'"
            ).fetchone()
            self.assertEqual(row[0], "190 m east of the garden steps")
            for key, expected in (
                ("D-0325-08725", "50 m south-east of the village centre"),
                ("D-0649-14504", "2 Market footway"),
            ):
                row = db.execute(
                    "SELECT label FROM main.doors WHERE id=?", (key,)
                ).fetchone()
                self.assertEqual(row[0], expected)
            self.assertIsNone(
                db.execute("""SELECT id FROM main.doors WHERE
                (id='D-0012-160738' AND label='125 Aro Street') OR
                (place_id='LC-030205-07' AND label LIKE '%town centre')""").fetchone()
            )


if __name__ == "__main__":
    unittest.main()
