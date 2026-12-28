"""Screen the installed story artwork without altering any register point."""

import csv
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_quality as quality  # noqa: E402

DATA = ROOT / "data"
STAGE = Path(os.getenv("SOLMARA_RECONCILED", DATA / "reconciled"))


def read(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


class PointQuality(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.getenv("TMPDIR"))
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.directory = self.folder / "directory"
        self.directory.mkdir()
        self.sites = self.directory / "sites.csv"
        shutil.copyfile(STAGE / "directory/sites.csv", self.sites)

    def test_all_sites_and_sources_remain_distinct(self):
        original = self.sites.read_bytes()
        summary = quality.build(DATA, self.folder)
        self.assertEqual(self.sites.read_bytes(), original)
        self.assertEqual(
            json.loads((self.directory / "point_quality.json").read_text()), summary
        )
        self.assertEqual(summary["sites"], 283)
        self.assertEqual(summary["review"], 29)
        self.assertEqual(summary["adjusted"], 19)
        self.assertEqual(
            summary["issues"], {"road": 16, "garden": 4, "park": 7, "nearby-point": 2}
        )
        rows = read(self.directory / "point_quality.csv")
        report = {r["site_id"]: r for r in rows}
        self.assertEqual(len(rows), len(report))
        self.assertEqual(len(report), 283)
        moves = {r["id"]: r for r in read(DATA / "source/services/placements.csv")}
        self.assertEqual(
            {k for k, r in report.items() if r["adjusted"] == "1"}, moves.keys()
        )
        for site in read(self.sites):
            k = site["site_id"]
            r = report[k]
            for field in r.keys() & site.keys():
                self.assertEqual(r[field], site[field], (k, field))
            self.assertEqual(r["status"], "review" if r["issues"] else "clear")
            if k in moves:
                self.assertEqual(r["status"], "clear")
                self.assertEqual(r["shift_m"], moves[k]["offset_m"])
        self.assertEqual(report["HF-081"]["issues"], "garden")
        self.assertEqual(report["HF-022"]["issues"], "park")
        self.assertEqual(report["CR-006"]["issues"], "road")
        self.assertEqual(report["HF-238"]["nearby_ids"], "CR-012")
        self.assertEqual(report["CR-012"]["nearby_ids"], "HF-238")
        self.assertEqual(report["HF-214"]["position"], "centre")
        self.assertNotEqual(report["HF-214"]["shift_m"], report["HF-214"]["offset_m"])
        with self.assertRaises(FileExistsError):
            quality.build(DATA, self.folder)

    def test_new_artwork_overlap_on_adjusted_symbol_fails_before_writing(self):
        built, layers = quality.artwork(DATA)
        r = next(row for row in read(self.sites) if row["site_id"] == "HF-214")
        layers["garden"] = quality.STRtree([quality.point(r).buffer(2)])
        with patch.object(quality, "artwork", return_value=(built, layers)):
            with self.assertRaisesRegex(ValueError, "HF-214.*garden"):
                quality.build(DATA, self.folder)
        self.assertFalse((self.directory / "point_quality.csv").exists())
        self.assertFalse((self.directory / "point_quality.json").exists())

    def test_stale_point_or_proxy_fails_before_writing(self):
        rows = read(self.sites)
        for key, field, bad in (
            ("HF-214", "longitude", "80.153111"),
            ("CR-006", "stop_id", "CR-006"),
            ("HF-002", "door_offset_m", "0"),
        ):
            with self.subTest(key=key):
                with self.sites.open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                    writer.writeheader()
                    for row in rows:
                        writer.writerow(
                            row | {field: bad} if row["site_id"] == key else row
                        )
                with self.assertRaisesRegex(ValueError, key):
                    quality.build(DATA, self.folder)
                self.assertFalse((self.directory / "point_quality.csv").exists())
                self.assertFalse((self.directory / "point_quality.json").exists())


if __name__ == "__main__":
    unittest.main()
