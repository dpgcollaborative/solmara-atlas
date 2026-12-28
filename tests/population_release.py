"""Confirm portable verification fails on an altered parent, stock, payload or scenario."""

from pathlib import Path
import tempfile
import unittest
import sys
import json
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_verify as pv  # noqa: E402
import population_release as pr  # noqa: E402

if __name__ == "__main__":
    STAGE = Path(sys.argv.pop(1)).resolve()


class Release(unittest.TestCase):
    def test_admin_totals(self):
        rows = pv.rows(STAGE / "areas.csv")
        self.assertEqual(len(rows), 83)
        lookup = {r["code"]: r for r in rows}
        self.assertEqual(len(lookup), len(rows))
        for level, n in (
            ("country", 1),
            ("province", 4),
            ("district", 12),
            ("commune", 66),
        ):
            part = [r for r in rows if r["level"] == level]
            self.assertEqual(len(part), n)
            for column, expected in (
                ("residents", 1318200),
                ("households", 313233),
                ("age6_11", 143108),
                ("age65_plus", 91283),
                ("rainy60", 539177),
                ("coast100_rainy_over60", 23398),
                ("missed_by_one", 2326),
                ("primary_demand", 138815),
                ("inapplicable_residents", 550572),
                ("unknown_residents", 21193),
            ):
                self.assertEqual(sum(int(r[column]) for r in part), expected)
            self.assertTrue(
                all(r["parent"] in lookup or r["code"] == "XS" for r in part)
            )
        self.assertEqual(lookup["XS-020205"]["residents"], "69944")
        self.assertEqual(lookup["XS-0202"]["residents"], "194400")

    def test_guide_references_are_checked_after_metadata_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("[Metadata](population.json)")
            with self.assertRaisesRegex(ValueError, "unresolved"):
                pr.check_manuals(root)
            (root / "population.json").write_text("{}")
            pr.check_manuals(root)

    def test_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text("1")
            (root / "b.txt").write_text("2")
            files = pv.products(root)
            self.assertEqual(list(files), ["a.txt", "b.txt"])
            (root / "SHA256SUMS").write_bytes(pv.manifest(files))
            pv.check_hashes(root)
            (root / "b.txt").write_text("3")
            with self.assertRaisesRegex(ValueError, "manifest"):
                pv.check_hashes(root)
            (root / "b.txt").write_text("2")
            (root / "stale.csv").write_text("wrong")
            with self.assertRaisesRegex(ValueError, "manifest"):
                pv.check_hashes(root)

    def test_scope(self):
        for path in (ROOT / "data/population", ROOT / "scripts/new-population"):
            with self.assertRaisesRegex(ValueError, "outside"):
                pr.workspace(path)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "fresh"):
                pr.workspace(Path(tmp))

    def test_parent(self):
        record = json.loads((STAGE / "population.json").read_text())
        pv.check_identity(record)
        for k in ("edition", "as_of", "seed"):
            with self.assertRaisesRegex(ValueError, "identity"):
                pv.check_identity(dict(record, **{k: "mistake"}))
        with self.assertRaisesRegex(ValueError, "identity"):
            pv.check_identity(
                dict(record, parent=dict(record["parent"], manifest_sha256="changed"))
            )
        self.assertEqual(
            record["parent"]["reference_sha256"],
            pv.digest(ROOT / "data/reference/reference.json"),
        )
        for k, v in record["inputs"].items():
            self.assertEqual(pv.digest(ROOT / k), v)
        for k, v in record["build"].items():
            self.assertEqual(pv.digest(ROOT / k), v)

    def test_standalone(self):
        result = subprocess.run(
            # The bundled QGIS interpreter needs its prefix to locate the standard library.
            [sys.executable, "-s", "-B", STAGE / "verify_population.py"],
            capture_output=True,
            check=True,
            text=True,
            cwd=STAGE.parent,
        )
        self.assertIn("1,318,200", result.stdout)
        self.assertFalse(result.stderr)
        self.assertEqual(pv.verify(STAGE), len(pv.products(STAGE)))


if __name__ == "__main__":
    unittest.main()
