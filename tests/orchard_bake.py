"""Check the Orchard Lane export against the district and its housing companion."""

import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from orchard.bake import enrich  # noqa: E402
from orchard import bake as orchard  # noqa: E402

ADDRESSES = ROOT / "data/addresses/addresses.gpkg"
HOUSING = None


class Housing(unittest.TestCase):
    def setUp(self):
        self.data = dict(
            addressVersion="2026.7-A2",
            buildings=[dict(id="atlas", roof="original", kind="housing", floors=1)],
            additionalBuildings=[dict(id="generated", floors=2)],
        )
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            create table structures(id,source_id,place_id,geom,floors);
            insert into structures values
                ('first','atlas','town',X'10',1),
                ('generated',null,'town',X'20',2),
                ('outside',null,'town',X'30',1);
            attach database ':memory:' as h;
            create table h.housing_edition(version,parent,sha256);
            insert into h.housing_edition values ('2026.7-H1','2026.7-A2','digest');
            create table h.homes(id,place_id,geom,floors,roof,form,wall,base,finish,
                                 detail,kind,height_m,built_year);
            insert into h.homes values
                ('first','town',X'10',1,'metal','hip','timber','piers','#769a9a',
                 'veranda','house',5.5,1996),
                ('generated','town',X'20',2,'concrete','flat','masonry','slab',
                 '#ccc5b4','solar','shop-house',6.7,2003);
        """)

    def test_only_district_profiles_are_joined_without_replacing_atlas_fields(self):
        enrich(self.data, self.db, "digest")
        self.assertEqual(self.data["housingVersion"], "2026.7-H1")
        first = self.data["buildings"][0]
        self.assertEqual((first["roof"], first["kind"]), ("original", "housing"))
        self.assertEqual(
            first["housing"],
            dict(
                id="first",
                roof="metal",
                form="hip",
                wall="timber",
                base="piers",
                finish="#769a9a",
                detail="veranda",
                kind="house",
                height_m=5.5,
            ),
        )
        generated = self.data["additionalBuildings"][0]["housing"]
        self.assertEqual(
            (generated["id"], generated["roof"]), ("generated", "concrete")
        )

    def test_parent_edition_and_bytes_must_match(self):
        with self.assertRaisesRegex(ValueError, "parent"):
            enrich(self.data, self.db, "stale")
        self.db.execute("update h.housing_edition set parent='2026.7-A1'")
        with self.assertRaisesRegex(ValueError, "parent"):
            enrich(self.data, self.db, "digest")

    def test_a_new_edition_needs_its_own_housing_and_its_own_parent(self):
        self.data["addressVersion"] = "2026.8-A3"
        self.db.execute(
            "update h.housing_edition set parent='2026.8-A3', version='2026.8-H2'"
        )
        with self.assertRaisesRegex(ValueError, "Expected housing edition"):
            enrich(self.data, self.db, "digest")
        with self.assertRaisesRegex(ValueError, "parent"):
            enrich(self.data, self.db, "wrong", expected_version="2026.8-H2")
        enrich(self.data, self.db, "digest", expected_version="2026.8-H2")
        self.assertEqual(self.data["housingVersion"], "2026.8-H2")

    def test_building_cannot_claim_a_profile_twice(self):
        self.data["buildings"] *= 2
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            enrich(self.data, self.db, "digest")

    def test_floor_count_must_match_the_export(self):
        self.data["buildings"][0]["floors"] = 2
        with self.assertRaisesRegex(ValueError, "atlas"):
            enrich(self.data, self.db, "digest")

    def test_empty_source_uses_the_generated_key_as_in_explorer(self):
        self.db.execute("update structures set source_id='' where id='generated'")
        enrich(self.data, self.db, "digest")
        self.assertEqual(
            self.data["additionalBuildings"][0]["housing"]["id"], "generated"
        )

    def test_missing_duplicate_or_changed_profiles_fail_the_join(self):
        for change in (
            "delete from h.homes where id='generated'",
            "insert into h.homes select * from h.homes where id='generated'",
            "update h.homes set geom=X'21' where id='generated'",
            "update h.homes set floors=3 where id='generated'",
            "update h.homes set place_id='elsewhere' where id='generated'",
        ):
            with self.subTest(change=change):
                self.db.execute(change)
                with self.assertRaisesRegex(ValueError, "generated"):
                    enrich(self.data, self.db, "digest")
                self.db.rollback()


class Export(unittest.TestCase):
    def export(self, folder, *args):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                ROOT / folder / "bake.py",
                "--addresses",
                ADDRESSES,
                *args,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_cli_preserves_explorer_export(self):
        base = self.export("explorer")
        self.assertTrue(base == self.export("orchard"))
        if HOUSING:
            script = self.export("orchard", "--housing", HOUSING)
            data = json.loads(script.removeprefix("globalThis.marindiDistrict = ")[:-2])
            # A separate district producer should get the same overlay as the CLI.
            other = json.loads(base.split(" = ", 1)[1][:-2])
            for key in ["version", "addressVersion"]:
                with self.assertRaisesRegex(ValueError, "district"):
                    orchard.with_housing(
                        dict(other, **{key: "another edition"}),
                        Path(ADDRESSES),
                        Path(HOUSING),
                        expected_version=data["housingVersion"],
                    )
            other["scenario"] = "independent export"
            attached = orchard.with_housing(
                other,
                Path(ADDRESSES),
                Path(HOUSING),
                expected_version=data["housingVersion"],
            )
            self.assertTrue(attached == dict(data, scenario="independent export"))
            self.assertTrue(data.pop("housingVersion"))
            for b in data["buildings"] + data["additionalBuildings"]:
                self.assertTrue(b.pop("housing")["id"])
            self.assertTrue(data == json.loads(base.split(" = ", 1)[1][:-2]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--addresses", default=ADDRESSES)
    parser.add_argument("--housing")
    options, rest = parser.parse_known_args()
    ADDRESSES, HOUSING = options.addresses, options.housing
    unittest.main(argv=[sys.argv[0], *rest])
