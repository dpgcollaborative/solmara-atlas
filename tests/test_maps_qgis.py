"""Data and portable project checks for Solmara Maps in QGIS."""

import json
from pathlib import Path
import sqlite3
import sys
import unittest
from zipfile import ZipFile
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import maps_qgis_data as maps  # noqa: E402


class Sources(unittest.TestCase):
    def test_sources_include_the_settlement_key_validator(self):
        self.assertIn(ROOT / "maps/explore/entry.mjs", set(maps.inputs()))

    def test_export(self):
        from tempfile import TemporaryDirectory
        from maps_qgis import package, FILES

        with TemporaryDirectory() as work:
            directory = Path(work)
            target = directory / "test.zip"
            for name in FILES:
                (directory / name).write_text("fixture")
            (directory / "unrelated.txt").write_text("not part of this project")
            manifest = directory / "atlas.json"
            manifest.write_text('{"source_sha256":"old"}')
            with self.assertRaisesRegex(ValueError, "changed"):
                package(directory, target)
            self.assertFalse(target.exists())
            manifest.write_text(json.dumps(dict(source_sha256=maps.fingerprint())))
            package(directory, target)
            with ZipFile(target) as z:
                names = set(z.namelist())
                self.assertIn("Solmara Maps/Solmara Maps.qgz", names)
                self.assertIn("Solmara Maps/Maps.gpkg", names)
                self.assertIn("Solmara Maps/README.md", names)
                self.assertNotIn("Solmara Maps/unrelated.txt", names)
                self.assertIsNone(z.testzip())
            with self.assertRaises(FileExistsError):
                package(directory, target)

    def test_release(self):
        bundle, atlas, edition = maps.overview()
        self.assertEqual(len(atlas["places"]), 415)
        self.assertEqual(len(edition), 16)
        self.assertEqual(sum(p["residents"] for p in atlas["places"]), 1318200)
        self.assertEqual(atlas["counts"]["rain"], 845416)
        for field in ("g2", "p2"):
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "edition"),
            ):
                maps.check_sources(dict(bundle["versions"], **{field: "other"}))

    def test_districts_and_communes(self):
        _, atlas, _ = maps.overview()
        for level in ("district", "commune"):
            records = [
                fields
                for table, fields, geometry in maps.geography(atlas)
                if table == level + "s"
            ]
            self.assertEqual(sum(r["residents"] for r in records), 1318200)
            self.assertEqual(sum(r["rain"] for r in records), 845416)
            for row in records:
                self.assertAlmostEqual(
                    row["older_pct"], row["older"] * 100 / row["residents"], 4
                )

    def test_monthly_area_maps(self):
        _, atlas, _ = maps.overview()
        rows = list(maps.area_history(atlas))
        self.assertEqual(len(rows), 78 * 528)
        first = [
            r
            for t, r, g in rows
            if t == "district_history" and r["month_start"] == "1981-01-01"
        ]
        self.assertEqual(len(first), 12)
        self.assertEqual(sum(r["centres"] for r in first), 415)
        self.assertEqual(
            round(next(r["rain_mm"] for r in first if r["name"] == "Marindi"), 1), 110.5
        )

    def test_layers(self):
        _, atlas, _ = maps.overview()
        rows = list(maps.geography(atlas))
        self.assertEqual(len([r for r in rows if r[0] == "services"]), 2393)
        self.assertTrue(all(g["coordinates"] for t, a, g in rows))
        hall = next(
            a for t, a, g in rows if t == "services" and a["site_id"] == "MK-001"
        )
        self.assertEqual(hall["door_id"], "D-0516-10948")
        self.assertIn("loading yard", hall["access"])
        self.assertIn("Produce", hall["services"])
        self.assertEqual(hall["place_id"], "ST-0516")
        self.assertEqual(len([r for r in rows if r[0] == "settlements"]), 415)


def verify(folder):
    """Inspect the extracted project, including data actually used by saved layers."""
    manifest = json.loads((folder / "atlas.json").read_text())
    _, _, edition = maps.overview()
    assert manifest["tile_edition"] == edition
    assert manifest["source_sha256"] == maps.fingerprint()
    with ZipFile(folder / "Solmara Maps.qgz") as z:
        xml = z.read(next(name for name in z.namelist() if name.endswith(".qgs")))
        assert (
            b"/Users/" not in xml
            and b"/Volumes/" not in xml
            and b"saveUser=" not in xml
        )
        project = ET.fromstring(xml)
    sources = [n.text for n in project.findall("./projectlayers/maplayer/datasource")]
    assert len(sources) >= 35
    for source in sources:
        path = source.split("|")[0]
        assert path.startswith("./") and (folder / path).is_file(), source
    with sqlite3.connect((folder / "Maps.gpkg").as_uri() + "?mode=ro", uri=True) as db:

        def one(sql):
            return db.execute(sql).fetchone()[0]

        assert one("PRAGMA quick_check") == "ok"
        for table, n in manifest["features"].items():
            assert one(f'SELECT count(*) FROM "{table}"') == n, table
        assert one("SELECT count(*) FROM climate_history") == 415 * 528
        assert one("SELECT count(DISTINCT month_start) FROM climate_history") == 528
        assert (
            one("SELECT count(*) FROM climate_history WHERE month_start='1981-01-01'")
            == 415
        )
        assert one("SELECT count(*) FROM climate_projection") == 415 * 9
        assert one("SELECT sum(residents) FROM settlements") == 1318200
        assert one("SELECT count(*) FROM services") == 2393
        assert one("SELECT count(*) FROM proposed_buildings") == 276936
        assert one("SELECT count(*) FROM registered_buildings") == 276936
        assert one("SELECT count(*) FROM proposed_doors") == 252263
        assert one("SELECT count(*) FROM registered_doors") == 252263
        assert (
            one(
                "SELECT count(*) FROM registered_doors r JOIN proposed_doors p USING (door_id) WHERE r.map_id=p.map_id"
            )
            == 252263
        )
        assert (
            one(
                "SELECT count(*) FROM registered_buildings r JOIN proposed_buildings p USING (map_id) WHERE r.geom<>p.geom"
            )
            > 100000
        )
        for kind, key in (("doors", "door_id"), ("buildings", "map_id")):
            assert (
                one(
                    f"SELECT count(*) FROM registered_{kind} r JOIN proposed_{kind} p USING ({key}) WHERE (r.geom<>p.geom)<>p.moved OR r.moved<>p.moved"
                )
                == 0
            )
        assert (
            one(
                "SELECT count(*) FROM climate_history h LEFT JOIN settlements s USING (place_id) WHERE s.place_id IS NULL"
            )
            == 0
        )
    print(
        "Verified released Maps inputs, relative paths, register joins and climate calendar"
    )


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--verify":
        verify(Path(sys.argv[2]).resolve())
    else:
        unittest.main()
