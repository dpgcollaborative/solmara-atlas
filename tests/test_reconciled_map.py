"""Published registers and local versions have explicit, bounded differences."""

import csv
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SRC = DATA / "source/services"


def rows(path, key="id"):
    with path.open(newline="", encoding="utf-8") as fp:
        return {r[key]: r for r in csv.DictReader(fp)}


class PublicIntegration(unittest.TestCase):
    def test_packaged_overlay(self):
        from zipfile import ZipFile

        with (
            ZipFile(DATA / "solmara-web-map.zip") as web,
            ZipFile(DATA / "solmara-qgis.zip") as qgis,
        ):
            html = web.read("index.html")
            for name in ("JOURNEYS.md", "journeys/index.html"):
                if (ROOT / name).is_file():
                    self.assertEqual(web.read(name), (ROOT / name).read_bytes())
            dest = "data/reconciled/index.html"
            self.assertEqual(dest.encode() in html, (DATA.parent / dest).is_file())
            if (DATA.parent / dest).is_file():
                self.assertIn(dest, web.namelist())
                content = web.read(dest)
                self.assertIn(b"2026.8-P2", content)
                self.assertIn(b'href="../../journeys/index.html"', content)
                self.assertNotIn(b'href="journeys/index.html"', content)
                for pair in ("Services.gpkg", "Services.qgz"):
                    self.assertTrue(
                        qgis.read("reconciled/" + pair)
                        == (DATA / "reconciled" / pair).read_bytes()
                    )
            self.assertEqual(
                web.read("data/source/services/placements.csv"),
                (SRC / "placements.csv").read_bytes(),
            )

    def test_public_controls(self):
        published = json.loads((SRC / "published.json").read_text())["files"]
        self.assertGreaterEqual(len(published), 29)
        for name, h in published.items():
            f = ROOT / name
            if f.name in {
                "facilities.csv",
                "facilities.geojson",
                "hospital-access.csv",
                "travel-times.csv",
            }:
                f = SRC / f.name
            self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(), h, name)

    def test_only_conflicting_points_adjusted(self):
        public = rows(SRC / "facilities.csv")
        current = rows(DATA / "health/facilities.csv")
        adjustments = rows(SRC / "placements.csv")
        self.assertEqual(public.keys(), current.keys())
        self.assertEqual(
            {k for k in public if public[k] != current[k]}, set(adjustments)
        )
        self.assertEqual(len(adjustments), 19)
        for code, r in adjustments.items():
            self.assertEqual(r["settlementId"], public[code]["settlementId"])
            self.assertEqual(
                current[code],
                public[code] | {f: r[f] for f in ("latitude", "longitude")},
            )
            self.assertGreater(float(r["offset_m"]), 0)
            self.assertNotIn(code, rows(DATA / "country/services.csv"))

    def test_same_service_universe(self):
        current = rows(DATA / "context/travel-times.csv", "travelId")
        published = rows(SRC / "travel-times.csv", "travelId")
        self.assertEqual(current.keys(), published.keys())
        for k, r in current.items():
            self.assertNotEqual(r["destinationId"], "PS-007")
            if (
                r["destinationType"] == "office"
                and r["settlementId"] == "ST-0272"
                and r["mode"] == "foot"
            ):
                self.assertEqual((r["destinationId"], r["minutes"]), ("CR-005", "0"))
        self.assertEqual(
            current["ST-0012/hospital/dry/road"]["destinationId"], "HF-187"
        )


if __name__ == "__main__":
    unittest.main()
