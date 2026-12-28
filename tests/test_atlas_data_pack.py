"""Exercise the data transfer CLI with independent source and target trees."""

import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/atlas_data_pack.py"
FILES = {"data/a.bin": b"ab" * 600_000, "data/town/roads.csv": b"id,name\n"}


class DataPackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.source = base / "source"
        self.target = base / "target"
        self.target.mkdir()
        self.archive = base / "transfer.zip"
        self.manifest = base / "transfer.json"
        self.paths = base / "paths.txt"
        self.paths.write_text("\n".join(reversed(FILES)), encoding="utf-8")
        for name, contents in {**FILES, "data/omit": b"other"}.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents)

    def cli(self, command, *args, error=None):
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, command, "--manifest", self.manifest, *args],
            cwd=self.source if command == "pack" else self.target,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        if error:
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.stderr, "")

    def pack(self, **kwargs):
        self.cli("pack", "--paths", self.paths, "--output", self.archive, **kwargs)

    def restore(self, **kwargs):
        self.cli("restore", "--archive", self.archive, **kwargs)

    def test_round_trip_manifest_and_repeat(self):
        self.pack()
        expected = [
            {
                "path": name,
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
            for name, data in FILES.items()
        ]
        self.assertEqual(json.loads(self.manifest.read_text()), {"files": expected})
        with ZipFile(self.archive) as z:
            self.assertEqual(z.namelist(), list(FILES))
        self.cli("check", error="data/a.bin")
        self.restore()
        self.cli("check")
        original = (self.target / "data/a.bin").stat().st_ino
        self.restore()
        self.assertEqual((self.target / "data/a.bin").stat().st_ino, original)
        for name, data in FILES.items():
            self.assertEqual((self.target / name).read_bytes(), data)
        self.assertFalse((self.target / "data/omit").exists())

    def test_restore_resumes_and_preserves_local_changes(self):
        self.pack()
        first = self.target / "data/a.bin"
        first.parent.mkdir()
        first.write_bytes(FILES["data/a.bin"])
        self.restore()
        first.unlink()
        local = self.target / "data/town/roads.csv"
        local.write_bytes(b"edited!\n")
        self.restore(error="data/town/roads.csv")
        self.assertFalse(first.exists())
        self.assertEqual(local.read_bytes(), b"edited!\n")
        first.write_bytes(FILES["data/a.bin"])
        self.cli("check", error="data/town/roads.csv")

    def test_reject_changed_extra_missing_and_broken_archive(self):
        self.pack()
        for files in (
            {**FILES, "data/town/roads.csv": b"modified"},
            {**FILES, "../escape": b"extra"},
            {"data/a.bin": FILES["data/a.bin"]},
        ):
            with ZipFile(self.archive, "w") as archive:
                for name, data in files.items():
                    archive.writestr(name, data)
            self.restore(error="archive")
            self.assertEqual(list(self.target.iterdir()), [])
        self.archive.write_bytes(b"interrupted")
        self.restore(error="zip")
        self.assertEqual(list(self.target.iterdir()), [])

    def test_reject_bad_paths_and_source_links(self):
        (self.source / "data/link").symlink_to(self.source / "data/town")
        for bad in (
            "",
            "data/../elsewhere",
            "/data/a",
            "other/file",
            "data\\a",
            "data//a",
            "data/a.bin\ndata/a.bin",
            "data/link/roads.csv",
        ):
            with self.subTest(path=bad):
                self.paths.write_text(bad)
                self.pack(error="path")
                self.assertFalse(self.archive.exists())
                self.assertFalse(self.manifest.exists())

    def test_reject_manifest_escape_and_target_links(self):
        self.pack()
        (self.target / "data").symlink_to(self.source / "data")
        self.restore(error="path")
        self.cli("check", error="path")
        manifest = json.loads(self.manifest.read_text())
        manifest["files"][0]["path"] = "data/../../outside"
        self.manifest.write_text(json.dumps(manifest))
        self.restore(error="path")
        self.cli("check", error="path")

    def test_same_manifest_after_reordering_paths(self):
        self.pack()
        first = self.manifest.read_bytes()
        self.paths.write_text("\n".join(FILES) + "\n")
        self.archive = self.archive.with_name("another.zip")
        self.manifest = self.manifest.with_name("another.json")
        self.pack()
        self.assertEqual(self.manifest.read_bytes(), first)

    def test_reject_invalid_manifest_and_duplicate_paths(self):
        self.pack()
        entry = json.loads(self.manifest.read_text())["files"][0]
        for rows in (
            [],
            [entry, entry],
            [dict(entry, sha256="wrong")],
            [dict(entry, size=-1)],
        ):
            self.manifest.write_text(json.dumps({"files": rows}))
            self.restore(error="manifest")
            self.assertEqual(list(self.target.iterdir()), [])

    def test_reject_link_in_zip_even_with_matching_digest(self):
        self.pack()
        self.restore()
        with ZipFile(self.archive, "w") as archive:
            for name, data in FILES.items():
                info = ZipInfo(name)
                info.external_attr = stat.S_IFLNK << 16
                archive.writestr(info, data)
        self.restore(error="Invalid archive entry")

    def test_pack_refuses_existing_outputs(self):
        for path in (self.archive, self.manifest):
            path.write_bytes(b"keep")
            self.pack(error=path.name)
            self.assertEqual(path.read_bytes(), b"keep")
            path.unlink()
        self.assertFalse(self.archive.exists())
        self.assertFalse(self.manifest.exists())


if __name__ == "__main__":
    unittest.main()
