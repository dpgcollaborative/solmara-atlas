"""Cross-edition rejection and the same consumer entry point used after installation."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reference_release as release  # noqa: E402


class Binding(unittest.TestCase):
    def test_select_only_a_pinned_edition(self):
        digest = "a" * 64
        pointer = dict(
            current="2026.8-G2",
            root="reference",
            open="reference/index.html",
            inventory="reference/country.json",
            release="reference/reference.json",
            manifest_sha256=digest,
            as_of="2026-01-01",
            parent="2026.8",
        )
        release.check_pointer(pointer, digest)
        for key, bad in (
            ("current", "2026.8"),
            ("parent", "2026.7"),
            ("manifest_sha256", "b" * 64),
            ("root", "field"),
            ("open", "field/index.html"),
            ("inventory", "../country.json"),
        ):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                release.check_pointer(pointer | {key: bad}, digest)

    def test_reject_cross_edition_metadata(self):
        for key in ("addresses", "housing", "climate", "edition"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                release.check_versions(release.VERSIONS | {key: "2026.8"})

    def test_require_complete(self):
        with self.assertRaisesRegex(ValueError, "Growth.html"):
            release.require_files(release.REQUIRED - {"Growth.html"})


if __name__ == "__main__":
    if len(sys.argv) > 1:
        root = release.resolve(Path(sys.argv[1]))
        assert root.name == "reference" and (root / "index.html").is_file()
        print("Verified selected G2 reference", root)
    else:
        unittest.main()
