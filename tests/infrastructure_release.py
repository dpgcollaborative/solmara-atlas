"""Publication safeguards and a replay of the portable, network-free national study."""

from contextlib import closing
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import infrastructure_release as release
import infrastructure_verify as iv
import population_households as ph


class Stage(unittest.TestCase):
    def test_originals_protected(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            release.workspace(ph.ROOT / "data/reference")
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, "fresh"):
                release.workspace(root)
            self.assertTrue(release.workspace(root / "new").is_dir())

    def test_manuals_can_link_to_final_catalogue(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
            root = Path(folder)
            release.manuals(root)
            self.assertIn("](infrastructure.json)", (root / "README.md").read_text())
            with self.assertRaisesRegex(ValueError, "unresolved link"):
                release.check_manuals(root)

    def test_required_guides(self):
        self.assertEqual(
            {n for n in iv.REQUIRED if n.endswith(".md")},
            {"README.md", *(p.name for p in ph.ROOT.glob("INFRASTRUCTURE-*.md"))},
        )
        self.assertIn("alignment.csv", iv.REQUIRED)


class Delivery(unittest.TestCase):
    def test_immutable(self):
        ref, pop, mob = release.inputs()
        self.assertEqual(iv.digest(ref / "SHA256SUMS"), ph.G2)
        record = json.loads((OUT / "infrastructure.json").read_text())
        self.assertEqual(
            record["population_manifest_sha256"], iv.digest(pop / "SHA256SUMS")
        )
        self.assertEqual(
            record["mobility_manifest_sha256"], iv.digest(mob / "SHA256SUMS")
        )
        self.assertEqual(record["source_files"], release.sources())
        self.assertEqual(record["sites_sha256"], iv.digest(OUT / "sites.csv"))
        self.assertEqual(
            record["sites_sha256"],
            "b600fb8bfc1f44ffb96ef9e34a778fd7ab3aabf7378eaef73e650d1e248cac43",
        )
        release.check_manuals(OUT)

    def test_alignment(self):
        rows = list(ph.read_csv(OUT / "alignment.csv"))
        self.assertEqual(len(rows), 70)
        self.assertEqual(sum(float(r["offset_m"]) > 1 for r in rows), 68)
        self.assertLess(max(float(r["offset_m"]) for r in rows), 48)
        self.assertNotEqual(
            next(r["door_id"] for r in rows if r["site_id"] == "MK-001"),
            next(r["door_id"] for r in rows if r["site_id"] == "AT-002"),
        )
        with closing(ph.open_db(OUT / "Infrastructure.gpkg")) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    def test_archive_roundtrip(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
            path = Path(folder) / "case.zip"
            release.archive(OUT, path)
            with self.assertRaises(FileExistsError):
                release.archive(OUT, path)
            with zipfile.ZipFile(path) as bundle:
                self.assertEqual(len(bundle.namelist()), len(iv.REQUIRED) + 2)
                bundle.extractall(folder)
            copy = Path(folder) / "Solmara-2026.8-I1"
            self.assertEqual(iv.verify(copy), iv.verify(OUT))
            self.assertEqual(
                iv.digest(copy / "SHA256SUMS"), iv.digest(OUT / "SHA256SUMS")
            )
            with (copy / "sites.csv").open("a", encoding="utf-8") as f:
                f.write("untracked host")
            with self.assertRaisesRegex(ValueError, "checksum"):
                iv.verify(copy)


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
