"""Verify the A3/H2 adapter and a whole offline field release."""

from base64 import b64decode
from contextlib import closing
import csv
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import sqlite3
import sys
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_addresses as field  # noqa: E402


class Adapter(unittest.TestCase):
    def test_only_accepts_new_national_parent(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("ATTACH ':memory:' AS n")
            db.execute(
                "CREATE TABLE n.model_releases(fid INTEGER PRIMARY KEY,id TEXT,parent TEXT)"
            )
            db.execute("INSERT INTO n.model_releases VALUES(1,'2026.7','2026.6')")
            with self.assertRaisesRegex(ValueError, "2026.8"):
                field.check_parent(db)
            db.execute("INSERT INTO n.model_releases VALUES(2,'2026.8','2026.7')")
            field.check_parent(db)

    def test_refuses_source_release(self):
        with self.assertRaisesRegex(ValueError, "working cop"):
            field.build(ROOT / "data")

    def test_alternate_and_terrace_keep_existing_context(self):
        door = {
            "id": "D-2",
            "aliases": ["Main Street"],
            "notes": ["Earlier street name."],
            "hazards": ["Steep ground"],
            "grade": 23.1,
        }
        terrace = dict(
            steps=5,
            footprint_pct=27.3,
            after_pct=0.0,
            pad_m=232.0,
            max_wall_m=2.3,
            run_m=3.0,
            length_m=3.85,
        )
        field.annotate(door, ["the boat shed"], terrace)
        self.assertEqual(door["aliases"], ["Main Street", "the boat shed"])
        self.assertIn("Earlier street name.", door["notes"])
        self.assertIn("alternate", " ".join(door["notes"]).lower())
        self.assertEqual(door["terrace"]["steps"], 5)
        self.assertEqual(door["grade"], 23.1)
        self.assertEqual(door["hazards"], ["Steep ground"])

    def test_first_kerb_only_for_effective_path(self):
        d = {"edge": "former", "tail": 1, "path": [20, 0, 20, 2], "distance": 21}
        record = dict(
            easting="20", northing="9", edge_id="ring", effective_m="9.0", plan_m="21"
        )
        nodes = [[20, 21, None], [20, 9, 0]]
        field.kerb(d, record, nodes)
        self.assertEqual(d["edge"], "ring")
        self.assertEqual(d["distance"], 9)
        self.assertEqual(d["path"], [20, 0, 20, 2, 20, 9])
        self.assertIsNone(d["tail"])
        self.assertIn("21", d["notes"][0])
        self.assertEqual(nodes[1], [20, 9, 0])

    def test_view_and_search_are_for_the_new_edition(self):
        html = field.view()
        self.assertIn("2026.8-A3", html)
        self.assertIn("2026.8-H2", html)
        self.assertIn("door.terrace", html)
        self.assertIn("2026.8-H2", field.search_script())


def verify(folder):
    folder = Path(folder)
    with closing(sqlite3.connect(":memory:", uri=True)) as db:
        db.execute("ATTACH ? AS n", ((folder / "solmara.gpkg").as_uri() + "?mode=ro",))
        field.check_parent(db)
    root = folder / "addresses"
    for package, table, version, parent, source in (
        ("addresses", "edition", "2026.8-A3", "2026.8", folder / "solmara.gpkg"),
        (
            "housing",
            "housing_edition",
            "2026.8-H2",
            "2026.8-A3",
            root / "addresses.gpkg",
        ),
    ):
        with closing(
            sqlite3.connect((root / f"{package}.gpkg").as_uri() + "?mode=ro", uri=True)
        ) as db:
            with source.open("rb") as file:
                expected = hashlib.file_digest(file, "sha256").hexdigest()
            assert db.execute(
                f"SELECT version,parent,sha256 FROM {table}"
            ).fetchall() == [(version, parent, expected)]
        with ZipFile(root / f"{package.title()}.qgz") as archive:
            xml = archive.read(f"{package.title()}.qgs")
            project = ElementTree.fromstring(xml)
            assert version in project.findtext("title")
            assert b"../current/" not in xml
            paths = [
                entry.text.split("|")[0]
                for entry in project.findall("./projectlayers/maplayer/datasource")
            ]
            assert "../solmara.gpkg" in paths and all(
                (root / p).is_file() for p in paths
            )
    code = runpy.run_path(root / "address_search.py")
    with closing(code["open_package"](root / "addresses.gpkg")) as db:
        aliases = dict(
            db.execute(
                "SELECT door_id,label FROM address_aliases WHERE kind='alternate'"
            )
        )
        assert len(aliases) == 884
        assert code["lookup"](db, "MK-001 Stall 12")["results"][0]["unit"] == "Stall 12"
        key, old = next(iter(aliases.items()))
        assert key in {
            row["door_id"] for row in code["lookup"](db, old, limit=1000)["results"]
        }
        with (root / "housing.csv").open() as file:
            assert (
                sum(int(r["buildings"]) for r in csv.DictReader(file))
                == db.execute("SELECT count(*) FROM h.homes").fetchone()[0]
            )
        with (root / "settlements.csv").open() as file:
            assert sum(int(r["residents"]) for r in csv.DictReader(file)) == 1318200
        index = json.loads(
            (root / "index.js")
            .read_text()
            .split("window.addressIndex(")[-1]
            .removesuffix(");\n")
        )
        assert len(index) == 415
        terraces = json.loads((folder / "terraces/terraces.json").read_text())["sites"]
        seen = set()
        count = 0
        for place in index:
            assert (place["version"], place["housing"]) == ("2026.8-A3", "2026.8-H2")
            src = (root / "places" / (place["id"] + ".js")).read_text()
            key, body = json.loads(
                "["
                + src.removeprefix("window.inflatePlace(").removesuffix(");\n")
                + "]"
            )
            data = json.loads(gzip.decompress(b64decode(body)))
            assert key == place["id"] == data["id"]
            expected = dict(
                db.execute("SELECT id,label FROM doors WHERE place_id=?", (key,))
            )
            assert {d["id"]: d["label"] for d in data["doors"]} == expected
            for door in data["doors"]:
                if door["id"] in aliases:
                    old = aliases.pop(door["id"])
                    assert old in door["aliases"]
                    assert any("alternate" in t.lower() for t in door["notes"])
                    assert not any("Two doors claim " + old in t for t in door["notes"])
                if "terrace" in door:
                    building = data["buildings"][door["b"]][0]
                    assert terraces[building]["door_id"] == door["id"]
                    assert terraces[building]["steps"] == door["terrace"]["steps"]
                    seen.add(building)
                count += 1
        assert count == 252263 and not aliases and seen == terraces.keys()
    print("Verified 415 places, 252,263 doors, 884 alternate labels and 26 terraces")


if __name__ == "__main__":
    if len(sys.argv) == 2 and Path(sys.argv[1]).is_dir():
        verify(Path(sys.argv[1]).resolve())
    else:
        unittest.main()
