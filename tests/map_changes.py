"""Drawing corrections should preserve both the feature and the reason."""

import csv
from pathlib import Path
import sys
import tempfile
import unittest

import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import map_changes as changes  # noqa: E402


class Corrections(unittest.TestCase):
    def test_partial_coverage_and_real_crossings(self):
        sites = [sh.box(0, 0, 10, 10), sh.box(15, 0, 25, 10), sh.box(26, 3, 28, 5)]
        coast = sh.box(-10, -10, 27, 17)
        line = sh.LineString([(0, 0), (7, 0), (21, 4)])
        self.assertEqual(changes.overlaps(sites, coast, [line]), ({2}, {0, 1}))
        self.assertEqual(
            changes.overlaps(sites, coast, [sh.LineString([(0, 0), (10, 0)])]),
            ({2}, set()),
        )

    def test_wrong_chart_is_rejected(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder / "audit.json").write_text(
                '{"parent":"2026.7","gpkg_sha256":"stale"}'
            )
            (folder / "chart.gpkg").write_bytes(b"geometry changed")
            with self.assertRaisesRegex(ValueError, "chart fingerprint"):
                changes.chart(folder)

    def test_old_output_is_safe(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            with self.assertRaises(FileExistsError):
                changes.build(folder, folder, folder)

    def test_current_geometry(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "change"
            changes.build(FIRST, ROOT / "data/cartography", target)
            with (target / "changes.csv").open() as f:
                rows = list(csv.DictReader(f))
            if FIRST.resolve() == (ROOT / "data/cartography").resolve():
                self.assertEqual(rows, [])
                return
            self.assertEqual(len([r for r in rows if r["layer"] == "doors"]), 228)
            self.assertEqual(
                sum(int(r["residents"]) for r in rows if r["layer"] == "doors"), 1176
            )
            self.assertEqual(
                len(
                    [
                        r
                        for r in rows
                        if r["issue"] == "shore" and r["layer"] == "structures"
                    ]
                ),
                398,
            )
            self.assertEqual(len([r for r in rows if r["issue"] == "road"]), 97)
            self.assertEqual(len([r for r in rows if r["layer"] == "lots"]), 448)
            self.assertTrue(all(r["change"] == "resolved" for r in rows))
            html = (target / "Changes.html").read_text()
            self.assertEqual(html.count("<svg "), 6)
            self.assertNotIn("/Users/", html)


if __name__ == "__main__":
    FIRST = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else ROOT / "data/cartography"
    unittest.main()
