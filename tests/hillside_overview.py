"""Rebuild the country page in isolation and compare it with the field register."""

import csv
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hillside_overview as overview  # noqa: E402

FIELD = ROOT / "data/field"
INPUTS = (
    "solmara.gpkg",
    "walks/places.csv",
    "climate/places.csv",
    "addresses/settlements.csv",
)


class CountryOverview(unittest.TestCase):
    def test_require_unique_place_ids(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "places.csv"
            source.write_text("place_id,residents\nA,22\nA,25\n")
            with self.assertRaisesRegex(ValueError, "duplicate.*A"):
                overview.by_place(source)

    def test_field_inputs(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            for name in INPUTS:
                (folder / name).parent.mkdir(exist_ok=True)
                shutil.copyfile(FIELD / name, folder / name)
            source = folder / "walks/places.csv"
            walks = source.read_text()
            source.write_text(walks.replace("ST-0904,", "wrong-code,"))
            with self.assertRaisesRegex(ValueError, "ST-0904"):
                overview.build(folder)
            out = folder / "Country.html"
            self.assertFalse(out.exists())
            source.write_text(walks)
            overview.build(folder)
            with self.assertRaises(FileExistsError):
                overview.build(folder)
            page = out.read_text()
            self.assertEqual(
                {str(f.relative_to(folder)) for f in folder.rglob("*") if f.is_file()},
                {*INPUTS, "Country.html"},
            )
        self.assertIn("2026.8-S1", page)
        self.assertNotRegex(page, r'(?:href|src)="(?:https?:)?//|fetch\(')
        links = set(re.findall(r'href="([^"]+)"', page))
        self.assertTrue(
            {
                "index.html#terraces/0",
                "country.json",
                "climate/Climate.html",
                "Field.qgz",
                "Simulations.html",
                "solmara.gpkg",
                "walks/places.csv",
                "addresses/Addresses.html",
            }
            <= links
        )
        for link in links:
            if not link.startswith("#") and link != "country.json":
                self.assertTrue((FIELD / link.split("#")[0]).is_file(), link)
        payload = page.split('<script id="data" type="application/json">')[1].split(
            "</script>"
        )[0]
        places = json.loads(payload)["places"]
        self.assertEqual(len(places), 415)
        for level, count in (("province", 4), ("district", 12), ("commune", 66)):
            self.assertEqual(len({p[level] for p in places}), count)
        self.assertEqual(
            [
                sum(p[k] for p in places)
                for k in ("residents", "households", "dry", "rainy")
            ],
            [1318200, 313233, 823028, 549522],
        )
        with (FIELD / "climate/places.csv").open() as stream:
            climate = {row["place_id"]: row for row in csv.DictReader(stream)}
        self.assertEqual({p["id"] for p in places}, climate.keys())
        xy = Transformer.from_crs(4326, 32744, always_xy=True)
        register = {row["place_id"]: row for row in csv.DictReader(walks.splitlines())}
        for p in places:
            row = climate[p["id"]]
            self.assertEqual(p["name"], row["name"])
            self.assertEqual(p["rain"], round(float(row["rain_mm"])))
            x, y = xy.transform(float(row["longitude"]), float(row["latitude"]))
            self.assertAlmostEqual(272000 + 200 * p["x"], x, delta=1.2)
            self.assertAlmostEqual(8917000 - 200 * p["y"], y, delta=1.2)
            for season in ("dry", "rainy"):
                self.assertEqual(
                    p[season], int(register[p["id"]][season + "_within_hour"])
                )


if __name__ == "__main__":
    unittest.main()
