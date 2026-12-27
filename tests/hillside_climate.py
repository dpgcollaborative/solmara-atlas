"""Check that the S1 supplement preserves C2 results and the parent archive."""

from contextlib import closing
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from osgeo_utils.samples import validate_gpkg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_climate  # noqa: E402
import hillside  # noqa: E402
import hillside_climate  # noqa: E402
import national_catalog as nc  # noqa: E402
from climate_model import csv_rows, read_json, write_json  # noqa: E402

SOURCE = hillside.FIELD / "climate"


class ClimateSites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        cls.profile = hillside.build(cls.folder / "terraces")

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=self.folder)
        self.addCleanup(temp.cleanup)
        self.stage = Path(temp.name)
        self.out = self.stage / "climate"
        shutil.copytree(SOURCE, self.out)
        shutil.copytree(self.folder / "terraces", self.stage / "terraces")
        for key in ("solmara.gpkg", "summary.json"):
            shutil.copyfile(hillside.FIELD / key, self.stage / key)

    def test_require_separate_copy(self):
        with self.assertRaisesRegex(ValueError, "staged"):
            hillside_climate.build(hillside.FIELD)
        path = self.out / "climate.gpkg"
        path.unlink()
        path.symlink_to(SOURCE / path.name)
        with self.assertRaisesRegex(ValueError, "staged"):
            hillside_climate.build(self.stage)

    def test_reject_incomplete_inventory_before_changes(self):
        path = self.stage / "terraces/terraces.json"
        partial = read_json(path)
        partial["split"].popitem()
        write_json(path, partial)
        with self.assertRaisesRegex(ValueError, "terrace"):
            hillside_climate.build(self.stage)
        key = next(k for k in partial["sites"] if k not in self.profile["split"])
        partial["split"][key] = next(iter(partial["split"].values()))
        write_json(path, partial)
        with self.assertRaisesRegex(ValueError, "terrace"):
            hillside_climate.build(self.stage)
        nc.check_files(self.out)

    def test_preserve_climate_and_supplement_all_sites(self):
        hillside_climate.build(self.stage)
        self.assertGreater(field_climate.verify(self.stage), 40)
        changed = {
            p.relative_to(SOURCE).as_posix()
            for p in SOURCE.rglob("*")
            if p.is_file() and nc.sha(p) != nc.sha(self.out / p.relative_to(SOURCE))
        }
        self.assertEqual(
            changed,
            {
                "terrain_review.csv",
                "climate.gpkg",
                "summary.json",
                "catalog.json",
                "SHA256SUMS",
            },
        )
        for name in ("summary.json", "catalog.json"):
            self.assertEqual(
                read_json(self.out / name)["site_revision"], hillside.VERSION
            )
        old = csv_rows(SOURCE / "terrain_review.csv")
        rows = csv_rows(self.out / "terrain_review.csv")
        self.assertFalse(
            validate_gpkg.check(
                str(self.out / "climate.gpkg"),
                abort_at_first_error=False,
                extra_checks=True,
                warning_as_error=True,
            )
        )
        with (
            closing(nc.read(self.out / "climate.gpkg")) as db,
            closing(nc.read(SOURCE / "climate.gpkg")) as source,
        ):
            for (name,) in source.execute("SELECT table_name FROM gpkg_contents"):
                columns = [
                    f'"{r[1]}"' for r in source.execute(f'PRAGMA table_info("{name}")')
                ]
                sql = f'SELECT {",".join(columns)} FROM "{name}" ORDER BY fid'
                self.assertEqual(
                    source.execute(sql).fetchall(), db.execute(sql).fetchall(), name
                )
            gis = {
                r[0]: r[1:]
                for r in db.execute(
                    "SELECT building_id, site_revision, platforms, rear_m, internal_risers, "
                    "max_wall_m FROM terrain_review"
                )
            }
        self.assertEqual(len(gis), 26)
        for before, row in zip(old, rows, strict=True):
            self.assertEqual({k: row[k] for k in before}, before)
            key = row["building_id"]
            split = self.profile["split"].get(key, {})
            expected = (
                hillside.VERSION,
                2 if split else 1,
                split.get("rear_m"),
                split.get("internal_risers", 0),
                self.profile["sites"][key]["max_wall_m"],
            )
            self.assertEqual(gis.pop(key), expected)
            self.assertEqual(
                (
                    row["site_revision"],
                    int(row["platforms"]),
                    float(row["rear_m"]) if row["rear_m"] else None,
                    int(row["internal_risers"]),
                    float(row["max_wall_m"]),
                ),
                expected,
            )
        self.assertFalse(gis)
        field_climate.verify(hillside.FIELD)


if __name__ == "__main__":
    unittest.main()
