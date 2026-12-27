"""Prove the offline package can be rebuilt in isolation without changing the selection."""

import filecmp
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reference_build as build  # noqa: E402


class Isolation(unittest.TestCase):
    def test_existing_or_shared_directory_is_rejected(self):
        for p in (ROOT, ROOT / "data/reference", ROOT / "data/not-a-staging-directory"):
            with self.assertRaisesRegex(ValueError, "fresh"):
                build.workspace(p)


def same_layers(source, other):
    """Compare every exported attribute and geometry, allowing fresh parent file digests."""
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("attach ? as rebuilt", (other.as_uri() + "?mode=ro",))
        tables = {r[0] for r in db.execute("select table_name from gpkg_contents")}
        assert tables == {
            r[0] for r in db.execute("select table_name from rebuilt.gpkg_contents")
        }
        for table in sorted(tables):
            name = '"' + table.replace('"', '""') + '"'
            fields = [r[1] for r in db.execute(f"pragma table_info({name})")]
            assert fields == [
                r[1] for r in db.execute(f"pragma rebuilt.table_info({name})")
            ]
            if table in ("edition", "housing_edition"):
                fields.remove("sha256")
            columns = ",".join('"' + key.replace('"', '""') + '"' for key in fields)
            rows = [
                db.execute(f"select {columns} from {schema}.{name} order by rowid")
                for schema in ("main", "rebuilt")
            ]
            for index, (a, b) in enumerate(zip(*rows, strict=True)):
                assert a == b, (source.name, table, index)
    return len(tables)


def compare(folder):
    import reference_release

    reference_release.verify(folder)
    source = ROOT / "data/reference"
    products = {
        p.relative_to(source)
        for p in source.rglob("*")
        if p.is_file() and p.name != ".DS_Store"
    }
    assert products == {
        p.relative_to(folder)
        for p in folder.rglob("*")
        if p.is_file() and p.name != ".DS_Store"
    }
    checked = 0
    for path in sorted(products):
        if path.suffix == ".gpkg":
            checked += same_layers(source / path, folder / path)
        if path.suffix in {".js", ".html", ".csv"}:
            assert filecmp.cmp(source / path, folder / path, shallow=False), path
    print(checked, "GeoPackage tables agree")
    for name in (
        "country.json",
        "walks/summary.json",
        "walks/effective.csv.gz",
        "addresses/labels.json",
        "catalog.json",
    ):
        assert filecmp.cmp(source / name, folder / name, shallow=False), name
    print(
        "Fresh build matches installed counts, route tables, sites, timeline, climate and Marindi"
    )


if __name__ == "__main__":
    if len(sys.argv) == 2 and Path(sys.argv[1]).is_dir():
        compare(Path(sys.argv[1]).resolve())
    else:
        unittest.main()
