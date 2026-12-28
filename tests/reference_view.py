"""Reference address viewer. Pass FOLDER for acceptance on a built delivery."""

import base64
from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import runpy
import sqlite3
import struct
import sys
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reference_view as view  # noqa: E402


class Adapter(unittest.TestCase):
    def test_gate_precedes_first_public_contact_even_on_repeated_segment(self):
        door = {"id": "D", "path": [2, 0, 2, 5], "tail": 7}
        path = sh.LineString([(2, 0), (2, 5), (2, 1), (3, 1)])
        join = dict(
            easting="2", northing="3", edge_id="public", plan_m="10", effective_m="7"
        )
        view.kerb(door, join, path)
        self.assertEqual(door["path"], [2, 0, 2, 5, 2, 3])
        self.assertEqual(door["edge"], "public")
        self.assertIsNone(door["tail"])
        self.assertIn("first kerb", door["notes"][0])
        with self.assertRaisesRegex(ValueError, "kerb"):
            view.kerb(door, dict(join, easting="1.8"), path)

    def test_split_floor_does_not_inflate_outdoor_step_count(self):
        row = dict(
            steps=2,
            pad_m=250.4,
            max_wall_m=2.1,
            footprint_pct=28,
            after_pct=0,
            run_m=4,
            length_m=4.4,
        )
        indoor = dict(rear_m=252, internal_risers=10)
        door = {"notes": ["existing"], "aliases": ["earlier street"]}
        view.annotate(door, ["old lane"], row, indoor)
        self.assertEqual(door["aliases"], ["earlier street", "old lane"])
        self.assertEqual(door["historic"], ["old lane"])
        self.assertEqual(door["terrace"]["steps"], 2)
        self.assertEqual(door["terrace"]["internal_risers"], 10)
        self.assertEqual(door["terrace"]["rear_m"], 252)
        self.assertNotIn("still lead", str(door))
        self.assertIn("existing", door["notes"])

    def test_page_and_query_are_for_this_edition(self):
        html = view.page()
        self.assertTrue('place.id==="ST-0904"?"25 m":"100 m"' in html)
        for token in (
            "2026.8-A4",
            "2026.8-H3",
            "2026.8-G2",
            "internal steps",
            "Steps on local lanes are unknown",
            "Only terrace walks count steps from door to gate",
            "Historic",
        ):
            self.assertIn(token, html)
        for token in ("2026.8-A3", "2026.8-H2", "still lead"):
            self.assertNotIn(token, html)
        cli = {"__name__": "test"}
        exec(view.search_script(), cli)
        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            db.executescript("""
                CREATE TABLE localities(id,name,postcode);
                INSERT INTO localities VALUES ('ST-1','Town','123456');
                CREATE TABLE premises(id,name,unit_id);
                CREATE TABLE address_units(id,door_id,label);
                CREATE TABLE doors(id,place_id,label,neighbourhood,building_id,site_id,source_id,access_point,basis,number_state,geom);
                CREATE TABLE address_aliases(fid,door_id,label,kind,valid_from,valid_to,evidence);
                INSERT INTO address_aliases VALUES(1,'D-1','Old Lane','alternate',NULL,NULL,'2026.8-A3 previous layout');
                INSERT INTO address_aliases VALUES(2,'D-1','Other Lane','disputed',NULL,NULL,'Conflict');
            """)
            blob = struct.pack("<2sBBiBIdd", b"GP", 0, 1, 32744, 1, 1, 123, 456)
            db.execute(
                "INSERT INTO doors VALUES('D-1','ST-1','New Road','North','B-1',NULL,NULL,'main','modelled','unknown',?)",
                (blob,),
            )
            result = cli["lookup"](db, "Old Lane")["results"][0]
            self.assertEqual(
                (result["matched_label"], result["label"]), ("Old Lane", "New Road")
            )
            self.assertEqual(
                [a["kind"] for a in result["aliases"]], ["historic", "disputed"]
            )
            self.assertEqual(cli["lookup"](db, "New Lane")["total"], 0)

    def test_effective_distances_require_matching_doors_and_plans(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE walks(fid,id,place_id,door_id,geom,edge_id,distance_m,max_grade_pct);
                INSERT INTO walks VALUES(1,'W','S','D',NULL,'edge',21.321,10);
            """)
            row = dict(
                walk_id="W",
                door_id="D",
                place_id="S",
                edge_id="edge",
                plan_m="21.321",
                effective_m="22.2",
            )
            view.effective_walks(db, [row])
            self.assertEqual(
                db.execute("SELECT distance_m FROM walks").fetchone()[0], 22.2
            )
            self.assertEqual(
                db.execute("SELECT distance_m FROM main.walks").fetchone()[0], 21.321
            )
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE walks(fid,id,place_id,door_id,geom,edge_id,distance_m,max_grade_pct);
                INSERT INTO walks VALUES(1,'W','S','D',NULL,'edge',11.0,10);
            """)
            with self.assertRaisesRegex(ValueError, "walk"):
                view.effective_walks(db, [row])

    def test_housing_bookmarks_move_and_keep_valid_xml(self):
        with ZipFile(ROOT / "data/addresses/Housing.qgz") as src:
            xml = src.read("Housing.qgs")
        points = {
            "Pine Drive": ("Maple & Pond", 100, 200),
            "Twin Pepper House": ("Upper House", 300, 400),
        }
        project = ET.fromstring(view.project_xml(xml, "2026.8-H3", points))
        bookmarks = {
            b.get("name"): sh.from_wkt(b.get("extent"))
            for b in project.iter("Bookmark")
        }
        for label, x, y in points.values():
            self.assertTrue(
                bookmarks[label].centroid.equals_exact(sh.Point(x, y), 1e-6)
            )
        self.assertIn("2026.8-H3", project.findtext("title"))
        self.assertIn("historic", project.findtext("projectMetadata/abstract").lower())


def verify(folder):
    files = folder / "addresses"
    cli = runpy.run_path(files / "address_search.py")
    sites = json.loads((folder / "terraces/terraces.json").read_text())
    with closing(cli["open_package"](files / "addresses.gpkg")) as db:
        assert cli["lookup"](db, "MK-001 Stall 12")["results"][0]["unit"] == "Stall 12"
        with (files / "settlements.csv").open() as stream:
            rows = list(csv.DictReader(stream))
            assert (
                len(rows) == 415 and sum(int(r["residents"]) for r in rows) == 1318200
            )
            assert sum(int(r["households"]) for r in rows) == 313233
        with (files / "housing.csv").open() as stream:
            assert sum(int(r["buildings"]) for r in csv.DictReader(stream)) == 276936
        with gzip.open(folder / "walks/effective.csv.gz", "rt") as stream:
            walks = {
                r["door_id"]: (float(r["effective_m"]), r["edge_id"])
                for r in csv.DictReader(stream)
            }
        assert len(walks) == 252263
        old = {
            (door, label)
            for door, label in db.execute(
                "SELECT door_id,label FROM address_aliases WHERE kind='alternate'"
            )
        }
        assert old
        index = json.loads(
            (files / "index.js")
            .read_text()
            .split("window.addressIndex(")[-1]
            .removesuffix(");\n")
        )
        assert len(index) == 415
        for row in index:
            key = row["id"]
            assert (row["version"], row["housing"]) == ("2026.8-A4", "2026.8-H3")
            script = (files / "places" / f"{key}.js").read_text()
            place = json.loads(gzip.decompress(base64.b64decode(script.split('"')[3])))
            assert place["id"] == key
            doors = {r["id"]: r for r in place["doors"]}
            for did, label, building, geom in db.execute(
                "SELECT id,label,building_id,geom FROM doors WHERE place_id=?", (key,)
            ):
                d = doors.pop(did)
                assert (d["label"], place["buildings"][d["b"]][0]) == (label, building)
                east, north = cli["point"](geom)
                assert max(abs(d["x"] - east), abs(d["y"] - north)) <= 0.005001
                assert (d["distance"], d["edge"]) == walks.pop(did)
                for alias in d.get("historic", []):
                    old.remove((did, alias))
                    assert alias in d["aliases"]
                if building in sites["sites"]:
                    info = sites["sites"].pop(building)
                    assert d["terrace"]["steps"] == info["steps"]
                    if design := sites.get("split", {}).pop(building, None):
                        assert (
                            d["terrace"]["internal_risers"] == design["internal_risers"]
                        )
                else:
                    assert "terrace" not in d
            assert not doors
        assert not walks and not old and not sites["sites"] and not sites.get("split")
    for title, edition in (("Housing", "2026.8-H3"), ("Addresses", "2026.8-A4")):
        with ZipFile(files / f"{title}.qgz") as src:
            project = ET.fromstring(src.read(f"{title}.qgs"))
            assert edition in project.findtext("title")
            paths = {
                layer.text.split("|")[0]
                for layer in project.findall("./projectlayers/maplayer/datasource")
            }
            assert "../solmara.gpkg" in paths and all(
                (files / p).is_file() for p in paths
            )
    print(
        "Verified 415 places, effective walks, historic labels, terrace cards and both projects."
    )


if __name__ == "__main__":
    if len(sys.argv) == 2 and Path(sys.argv[1]).is_dir():
        verify(Path(sys.argv[1]).resolve())
    else:
        unittest.main()
