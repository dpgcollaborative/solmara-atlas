"""National release acceptance and corruption tests. Run with QGIS Python."""

import ast
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch
from pathlib import Path
from osgeo import ogr, gdal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import national_catalog as nc  # noqa: E402
import build_national as builder  # noqa: E402


class Catalogue(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "national.gpkg"
        nc.start(self.folder)

    def test_rebuild_dependencies_travel_with_the_release(self):
        sources = builder.source_digests()
        for filename in sources:
            if not filename.endswith(".py"):
                continue
            tree = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    modules = [node.module]
                elif isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                else:
                    continue
                for name in modules:
                    relative = f"scripts/{name}.py"
                    if (ROOT / relative).is_file():
                        self.assertIn(relative, sources, f"Required by {filename}")

    def test_same_data_same_identity(self):
        one = nc.describe(self.path)
        self.assertEqual(len(one), 21)
        self.assertEqual(one["places"]["key"], "place_id")
        self.assertEqual(one["rivers"]["count"], 99)
        self.assertEqual(one["adm3"]["count"], 66)
        saved = self.folder / "saved.gpkg"
        shutil.copyfile(self.path, saved)
        self.assertEqual(nc.changes(saved, self.path), {})
        with ogr.ExceptionMgr(), ogr.Open(str(self.path), 1) as db:
            db.ExecuteSQL("UPDATE places SET name='Revised' WHERE place_id='ST-0516'")
        self.assertEqual(
            nc.changes(saved, self.path),
            {"places": {"inserted": [], "retired": [], "changed": ["ST-0516"]}},
        )

    def test_rejects_broken_keys_and_joins(self):
        with ogr.ExceptionMgr(), ogr.Open(str(self.path), 1) as db:
            with (
                gdal.ExceptionMgr(),
                gdal.quiet_errors(),
                self.assertRaisesRegex(RuntimeError, "UNIQUE constraint"),
            ):
                db.ExecuteSQL(
                    "UPDATE places SET place_id='ST-0516' WHERE place_id='ST-0904'"
                )
            db.ExecuteSQL(
                "UPDATE places SET commune_code='XS-000000' WHERE place_id='ST-0904'"
            )
        with self.assertRaisesRegex(ValueError, "places.commune_code"):
            nc.validate_links(self.path, {"places.commune_code": "adm3"})

    def test_edited_files_incomplete_or_wrong_release(self):
        f = self.folder / "roads.json"
        f.write_text("[]")
        nc.seal(self.folder, [f])
        nc.check_files(self.folder)
        f.write_text("[1]")
        with self.assertRaisesRegex(ValueError, "roads.json"):
            nc.check_files(self.folder)
        self.assertIn("roads.json", (self.folder / "SHA256SUMS").read_text())

    def test_rejects_truncated_package_without_catalogue(self):
        nc.seal(self.folder, [self.path])
        with self.assertRaisesRegex(ValueError, "catalog.json"):
            nc.verify(self.folder)

    def test_busy_database_leaves_prior_files_untouched(self):
        target = self.folder / "old"
        target.mkdir()
        (target / "catalog.json").write_text("{}")
        previous = target / "Access.html"
        previous.write_text("before")
        (target / "national.gpkg-wal").write_text("active")
        (self.folder / "Access.html").write_text("after")
        with patch.object(builder, "TARGET", target):
            with self.assertRaisesRegex(ValueError, "Close the national"):
                builder.install(self.folder, target, True)
        self.assertEqual(previous.read_text(), "before")

    def test_missing_and_new_features(self):
        before = self.folder / "base.gpkg"
        shutil.copyfile(self.path, before)
        with ogr.ExceptionMgr(), ogr.Open(str(self.path), 1) as db:
            db.ExecuteSQL("UPDATE places SET place_id='NEW' WHERE place_id='ST-0516'")
        self.assertEqual(
            nc.changes(before, self.path)["places"],
            {"inserted": ["NEW"], "retired": ["ST-0516"], "changed": []},
        )


class NationalRelease(unittest.TestCase):
    def test_complete_portable_inventory(self):
        nc.verify(OUT)
        path = OUT / "national.gpkg"
        catalog = json.loads((OUT / "catalog.json").read_text())
        self.assertEqual(catalog["release"], nc.RELEASE)
        self.assertEqual(catalog["layers"], nc.describe(path))
        self.assertTrue(
            {"elevation_100m.tif", "orvan_25m.tif", "marindi_25m.tif", "visibility.tif"}
            <= catalog["grids"].keys()
        )
        self.assertTrue(
            {
                "parcels",
                "addresses",
                "buildings",
                "net_edges",
                "availability",
                "utility_links",
                "service_access",
                "facility_supply",
                "residential_points",
            }
            <= catalog["layers"].keys()
        )
        self.assertTrue((OUT / "Solmara.qgz").is_file())
        html = (OUT / "Access.html").read_text(encoding="utf-8")
        self.assertIn("data:image/webp;base64,", html)
        self.assertNotIn('src="http', html)
        self.assertIn("ST-0904", html)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(
                db.execute(
                    "select count(*) from model_layers where source not in (select id from model_inputs)"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
            self.assertEqual(
                db.execute("SELECT count(*) FROM model_layers").fetchone()[0],
                len(catalog["layers"]),
            )
            self.assertEqual(
                db.execute(
                    "SELECT sum(residents),sum(households) FROM residential_points"
                ).fetchone(),
                (1318200, 313233),
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM availability").fetchone()[0], 415
            )
        nc.validate_links(path, nc.LINKS)
        nc.validate_sources(ROOT, catalog["inputs"])


if __name__ == "__main__":
    OUT = (
        Path(sys.argv.pop(1))
        if len(sys.argv) > 1
        and not sys.argv[1].startswith("-")
        and sys.argv[1] != "Catalogue"
        else ROOT / "data/national"
    )
    unittest.main()
