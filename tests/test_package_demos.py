"""Build the portable demo from a small checkout with dynamic and static links."""

import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/package_demos.py"


class DemoPackageTests(unittest.TestCase):
    def write(self, name, content="fixture"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "checkout"
        self.output = self.root.parent / "demo.zip"
        self.script = self.root / "scripts/package_demos.py"
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.script)
        self.files = """
            index.html stories.html maps/coverage.html miniature/index.html
            world/index.html emergency/index.html journeys/index.html
            data/partner-demos/index.html data/agriculture/index.html
            data/baseline-options/index.html data/infrastructure-history/index.html
            data/infrastructure/Infrastructure.html
            maps/climate/history.js maps/climate/projection.js maps/climate/coast.js maps/climate/storm.js
            maps/tiles/overview.js maps/tiles/addresses.js maps/tiles/ST-0516.js
            maps/tiles/LC-030102-03.js assets/atlas.js assets/vendor/leaflet.css
            assets/vendor/images/layers.png assets/vendor/images/layers-2x.png
            assets/vendor/images/marker-icon.png assets/vendor/images/marker-icon-2x.png
            assets/vendor/images/marker-shadow.png
            assets/symbols/solmara-emblem.svg assets/symbols/solmara-flag.svg
            miniature/vendor/three/LICENSE miniature/vendor/three/three.min.js
            data/reference/explorer/district.js orchard/day.mp3
            data/solmara-web-map.zip data/solmara-qgis.zip
            data/administrative/solmara-gazetteer.csv
            data/baseline-options/routes/journeys.csv data/baseline-options/SHA256SUMS
            PROVENANCE.md JOURNEYS.md LICENSE licenses/Azgaar-MIT.txt
            licenses/Leaflet-BSD-2-Clause.txt
        """.split()
        self.files.append("maps/history/timeline.js")
        self.files.extend(
            f"maps/history/sites-{province:02}{district:02}.js"
            for province in range(1, 5)
            for district in range(1, 4)
        )
        for name in self.files:
            self.write(name)
        self.edition = 'const tileEdition = "72befe554641dcc1";'
        for name in self.files:
            if name.startswith("maps/tiles/"):
                self.write(
                    name,
                    f'solmaraTile("{Path(name).stem}","sample","72befe554641dcc1");\n',
                )
        self.write(
            "data/administrative/solmara-gazetteer.csv",
            "place_id\nST-0516\nLC-030102-03\n",
        )
        self.write(
            "index.html",
            f'<script>const scope = "site";{self.edition}</script><a href="maps/coverage.html#health">Coverage</a>',
        )
        self.write(
            "stories.html",
            """
            <script src="assets/atlas.js?v=4"></script>
            <link href="assets/vendor/leaflet.css" rel="stylesheet">
            <a href="./">Home</a><a href="https://example.org/">External</a>
            <a href="data/solmara-web-map.zip">Web</a>
            <a href="data/solmara-qgis.zip">GIS</a>
            <a href="data/administrative/solmara-gazetteer.csv">Gazetteer</a>
            <a href="#downloads">Files</a>
        """,
        )
        self.write(
            "maps/coverage.html", '<a href="../journeys/index.html#nela">Nela</a>'
        )
        self.write(
            "world/index.html",
            """
            <script src="../miniature/vendor/three/three.min.js"></script>
            <script src="../data/reference/explorer/district.js"></script>
            <audio src="../orchard/day.mp3"></audio>
        """,
        )
        checksum = hashlib.sha256(b"fixture").hexdigest()
        self.write(
            "data/baseline-options/SHA256SUMS", f"{checksum}  routes/journeys.csv\n"
        )
        for extra in (
            "maps/tiles/debug.js",
            "world/scene.test.mjs",
            "maps/explore/build.mjs",
            "data/reference/solmara.gpkg",
            "data/baseline-options/private.csv",
            "assets/notes.js",
            ".venv/cache.py",
        ):
            self.write(extra)

    def build(self, error=None):
        result = subprocess.run(
            [sys.executable, "-B", self.script, "--output", self.output],
            cwd=self.root.parent,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        if error:
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.stderr, "")

    def test_portable_and_deterministic(self):
        self.build()
        first = self.output.read_bytes()
        with ZipFile(self.output) as z:
            self.assertCountEqual(z.namelist(), [*self.files, "START.txt"])
            self.assertIn(b"index.html", z.read("START.txt"))
            for name in self.files:
                self.assertEqual(z.read(name), (self.root / name).read_bytes())
        self.build(error="demo.zip")
        self.assertEqual(first, self.output.read_bytes())
        self.output = self.output.with_name("second.zip")
        self.build()
        self.assertEqual(first, self.output.read_bytes())

    def test_missing_settlement_and_changed_tables(self):
        path = self.root / "maps/tiles/ST-0516.js"
        path.unlink()
        self.build(error=path.name)
        self.assertFalse(self.output.exists())
        self.write("maps/tiles/ST-0516.js")
        self.write("data/baseline-options/routes/journeys.csv", "edited")
        self.build(error="journeys.csv")
        self.assertFalse(self.output.exists())

    def test_wrong_settlement(self):
        self.write(
            "maps/tiles/ST-0516.js",
            'solmaraTile("ST-0012","sample","72befe554641dcc1");\n',
        )
        self.build(error="ST-0516.js")
        self.assertFalse(self.output.exists())

    def test_mixed_editions(self):
        self.write(
            "maps/tiles/addresses.js",
            'solmaraTile("addresses","sample","1234567890abcdef");\n',
        )
        self.build(error="addresses.js")
        self.assertFalse(self.output.exists())

    def test_broken_and_unapproved_links(self):
        for link in (
            "assets/missing.js",
            "../outside",
            "data/reference/solmara.gpkg",
            "maps/explore/build.mjs",
            "data/reconciled/journeys/index.html",
        ):
            with self.subTest(link=link):
                self.write("stories.html", f'<a href="{link}">broken</a>')
                self.build(error=link)
                self.assertFalse(self.output.exists())

    def test_specialist_menu_stays_in_the_full_install(self):
        full = f'<script>\nconst scope = "full";\n{self.edition}\n</script>'
        self.write("index.html", full)
        self.build()
        with ZipFile(self.output) as z:
            self.assertEqual(
                z.read("index.html").decode(), full.replace('"full"', '"site"')
            )
        self.assertEqual((self.root / "index.html").read_text(), full)

    def test_refuse_an_earlier_homepage(self):
        self.write("index.html", "<p>Service stories</p>")
        self.build(error="scope")
        self.assertFalse(self.output.exists())

    def test_reject_ambiguous_menus(self):
        self.write("index.html", '<script>const scope = "full";</script>' * 2)
        self.build(error="scope")
        self.assertFalse(self.output.exists())

    def test_symlink_is_not_a_runtime_file(self):
        (self.root / "assets/link.js").symlink_to(self.script)
        self.write("stories.html", '<script src="assets/link.js"></script>')
        self.build(error="assets/link.js")
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
