"""An extracted release must be internally coherent without any worktree paths."""

import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_release as release  # noqa: E402

FIELD = Path(sys.argv.pop(1)).resolve()


class Release(unittest.TestCase):
    def test_registered_source(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder / "index.html").write_text("ok")
            (folder / "SHA256SUMS").write_text(
                hashlib.sha256(b"ok").hexdigest() + "  index.html\n"
            )
            self.assertEqual(len(release.check_tree(folder)), 1)
            (folder / "index.html").write_text("different")
            with self.assertRaisesRegex(ValueError, "index.html"):
                release.check_tree(folder)
            with self.assertRaisesRegex(FileExistsError, "exists"):
                release.build(folder, Path("/missing"))

    def test_verified_publication(self):
        report = release.verify(FIELD, source=True)
        self.assertEqual(report["edition"], "2026.8")
        self.assertEqual(report["places"], 415)
        self.assertEqual(report["walks"], 252263)
        self.assertEqual(report["projects"], 6)
        self.assertGreater(report["files"], 520)


if __name__ == "__main__":
    unittest.main()
