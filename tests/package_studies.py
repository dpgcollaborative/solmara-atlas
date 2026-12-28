"""Exercise the delivery from an unrelated folder with no shared GIS paths."""

import hashlib
from pathlib import Path
import re
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import package_studies as bundle  # noqa: E402


class Package(unittest.TestCase):
    def test_guide_queries(self):
        guide = (ROOT / "SIMULATIONS.md").read_text()
        examples = re.findall(r"```sql\n(.*?)\n```", guide, re.S)
        self.assertEqual(len(examples), 2)
        database = ROOT / "data/current/solmara.gpkg"
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
            sites = db.execute(examples[0]).fetchall()
            self.assertEqual(len(sites), 60)
            self.assertEqual(len({r[0] for r in sites}), 60)
            changes = db.execute(examples[1]).fetchall()
            self.assertEqual(sum(r[2] for r in changes if r[3] is None), 182937)
            self.assertTrue(all(r[4] > 60 for r in changes if r[3] is None))

    def test_existing_file_survives(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "example.zip"
            path.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                bundle.build(path)
            self.assertEqual(path.read_bytes(), b"keep")

    def test_standalone(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "example.zip"
            bundle.build(path)
            with ZipFile(path) as a:
                self.assertEqual(len(set(a.namelist())), len(a.namelist()))
                self.assertEqual(a.testzip(), None)
                self.assertTrue(
                    all(
                        k.startswith("Solmara-2026.7/") and ".." not in Path(k).parts
                        for k in a.namelist()
                    )
                )
                a.extractall(work)
            folder = Path(work) / "Solmara-2026.7"
            registered = {}
            for line in (folder / "SHA256SUMS").read_text().splitlines():
                digest, name = line.split("  ", 1)
                registered[name] = digest
                self.assertEqual(
                    digest,
                    hashlib.sha256((folder / name).read_bytes()).hexdigest(),
                    name,
                )
            self.assertEqual(
                set(registered),
                {
                    p.relative_to(folder).as_posix()
                    for p in folder.rglob("*")
                    if p.is_file()
                }
                - {"SHA256SUMS"},
            )
            self.assertFalse(
                any(
                    f.name.startswith(".")
                    or f.name.endswith(("-wal", "-shm", ".pyc", "~", ".aux.xml"))
                    for f in folder.rglob("*")
                )
            )
            for name in (
                "data/current/Simulations.html",
                "scripts/study_view.py",
                "tests/study_project.py",
                "tests/studies.mjs",
                "scripts/care_access.grass.py",
                "scripts/package_studies.py",
                "examples/Crossings.html",
                "data/national/Relief.html",
            ):
                self.assertIn(name, registered)
            for doc in folder.glob("*.md"):
                for link in re.findall(r"\]\(([^)#]+)", doc.read_text()):
                    if "://" not in link:
                        self.assertTrue(
                            (folder / link).is_file(),
                            f"{doc.name} points to missing {link}",
                        )
            command = [sys.executable, "-B", "scripts/study_catalog.py", "data/current"]

            def run():
                return subprocess.run(
                    command, cwd=folder, capture_output=True, text=True
                )

            result = run()
            self.assertEqual((result.returncode, result.stderr), (0, ""), result.stderr)
            self.assertIn("Verified", result.stdout)
            target = folder / "data/studies/runoff/places.csv"
            target.write_bytes(target.read_bytes() + b"\n")
            rejected = run()
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn(
                "Source has changed since this snapshot: data/studies/runoff/places.csv",
                rejected.stderr,
            )


if __name__ == "__main__":
    unittest.main()
