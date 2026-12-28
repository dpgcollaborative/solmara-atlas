"""Verify the reader's extracted folder independently of the checkout."""

import re
import sys
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from subprocess import run

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import national_catalog as nc  # noqa: E402
import package_national as package  # noqa: E402


class Delivery(unittest.TestCase):
    def test_complete_portable_copy(self):
        with TemporaryDirectory() as d:
            base = Path(d)
            path = base / "national.zip"
            package.build(path)
            with self.assertRaises(FileExistsError):
                package.build(path)
            with ZipFile(path) as archive:
                self.assertIsNone(archive.testzip())
                archive.extractall(base)
            root = base / ("Solmara-" + nc.RELEASE)
            data = root / "data/national"
            self.assertTrue((root / "README.md").is_file())
            self.assertEqual(len(list(data.iterdir())), nc.verify(data) + 1)
            catalog = json.loads((data / "catalog.json").read_text())
            nc.validate_sources(root, catalog["inputs"])
            report = run(
                [
                    sys.executable,
                    "-B",
                    "scripts/national_catalog.py",
                    "verify",
                    "data/national",
                ],
                check=True,
                capture_output=True,
                text=True,
                cwd=root,
            )
            self.assertIn("Verified", report.stdout)
            self.assertEqual(report.stderr, "")
            for guide in root.glob("*.md"):
                for link in re.findall(r"\]\(([^)#]+)", guide.read_text()):
                    if "://" not in link:
                        self.assertTrue(
                            (root / link).is_file(), f"{guide.name} to {link}"
                        )
            self.assertTrue((root / "scripts/build_national.py").is_file())
            self.assertTrue((root / "tests/national.mjs").is_file())
            self.assertTrue((root / "examples/crossing-access.csv").is_file())
            self.assertTrue((root / "examples/Crossings.html").is_file())
            self.assertTrue((root / "scripts/crossing_view.html").is_file())
            self.assertTrue((root / "tests/crossings.mjs").is_file())
            self.assertFalse(
                any(
                    f.name.startswith(".") or f.name.endswith(("-wal", "-shm", ".pyc"))
                    for f in root.rglob("*")
                )
            )


if __name__ == "__main__":
    unittest.main()
