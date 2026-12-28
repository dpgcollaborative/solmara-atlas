"""Exercise the portable I1 verifier without modifying any package inputs."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_verify as iv  # noqa: E402


class Inventory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        for name in iv.REQUIRED:
            path = self.out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"example")
        self.record = {
            **iv.IDENTITY,
            "files": {name: sha256(b"example").hexdigest() for name in iv.REQUIRED},
        }
        self.seal()

    def seal(self):
        raw = json.dumps(self.record).encode()
        (self.out / "infrastructure.json").write_bytes(raw)
        entries = self.record["files"] | {
            "infrastructure.json": sha256(raw).hexdigest()
        }
        (self.out / "SHA256SUMS").write_bytes(
            "".join(f"{entries[name]}  {name}\n" for name in sorted(entries)).encode()
        )

    def test_inventory_and_digest(self):
        iv.inventory(self.out)
        (self.out / "sites.csv").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "sites.csv"):
            iv.inventory(self.out)

    def test_extra_file_and_manifest_omission(self):
        (self.out / "extra").touch()
        with self.assertRaisesRegex(ValueError, "extra"):
            iv.inventory(self.out)
        self.record["files"]["extra"] = sha256(b"").hexdigest()
        self.seal()
        with self.assertRaisesRegex(ValueError, "extra"):
            iv.inventory(self.out)

    def test_escape_and_symlink(self):
        self.record["files"]["../outside"] = "0" * 64
        self.seal()
        with self.assertRaisesRegex(ValueError, "inventory"):
            iv.inventory(self.out)
        (self.out / "alias").symlink_to(self.out.parent)
        with self.assertRaisesRegex(ValueError, "link"):
            iv.inventory(self.out)

    def test_parent_and_malformed_sums(self):
        (self.out / "SHA256SUMS").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            iv.inventory(self.out)
        self.record["population_manifest_sha256"] = "f" * 64
        self.seal()
        with self.assertRaisesRegex(ValueError, "population_manifest_sha256"):
            iv.inventory(self.out)

    def test_duplicate_manifest_key(self):
        meta = self.out / "infrastructure.json"
        meta.write_bytes(b'{"edition":"bogus",' + meta.read_bytes()[1:])
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            iv.inventory(self.out)

    def test_isolated_failure(self):
        (self.out / "sites.csv").write_bytes(b"changed")
        result = subprocess.run(
            [sys.executable, "-I", iv.__file__, self.out],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("sites.csv", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class Checks(unittest.TestCase):
    def test_gis(self):
        iv.geography(OUT)

    def test_stale_host_register(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            (path / "local").mkdir()
            (path / "sites.csv").write_bytes(b"another host")
            summary = iv.IDENTITY | {"sites_sha256": "0" * 64}
            (path / "local/summary.json").write_text(
                json.dumps(summary), encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "M2"):
                iv.local_sources(path)

    def test_cross_checks(self):
        report = iv.check_data(OUT)
        self.assertEqual(report["sites"], 2393)
        self.assertEqual(report["residents"], 1318200)
        self.assertEqual(report["places"], 415)

    def test_seeded_errors(self):
        for name, key, value, expected in (
            ("offerings.csv", "service", "markets", "offering"),
            ("setting/places.csv", "households", "1000", "P1"),
            ("access/places.csv", "within60", "1", "access"),
            ("payday/national.csv", "uncollected_xsl", "12", "treasury"),
            ("economy/activities.csv", "profile", "hall", "activity"),
            ("economy/places.csv", "wet_market_id", "bad", "market"),
            ("fallback/markets.csv", "lost60", "0", "closure"),
            ("accounts/ledger.csv", "receipts", "0", "receipts"),
            ("refit/trials.csv", "days", "2", "schedule"),
            ("economy/activities.csv", "evidence_scope", "receipts", "evidence"),
        ):
            with self.subTest(table=name):
                # Substitute one row in memory, leaving the staged package untouched.
                original = iv.rows

                def changed(path):
                    table = original(path)
                    if path == OUT / name:
                        table[0][key] = value
                    return table

                with (
                    patch.object(iv, "rows", changed),
                    self.assertRaisesRegex(ValueError, expected),
                ):
                    iv.check_data(OUT)


class Package(unittest.TestCase):
    def test_standalone(self):
        report = iv.verify(OUT)
        self.assertEqual(report["files"], len(iv.REQUIRED) + 1)
        result = subprocess.run(
            [sys.executable, "-I", OUT / "verify_infrastructure.py", OUT],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout), report)
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
