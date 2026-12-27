"""Cross-check a relocated S1 package against the protected release."""

from base64 import b64decode
from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_release as field  # noqa: E402
from hillside import FIELD, VERSION, BASE  # noqa: E402
from national_catalog import read, sha  # noqa: E402

folder = Path(sys.argv.pop(1)).resolve()


def data(path):
    return json.loads((folder / path).read_text())


def payload(place):
    encoded = (folder / f"addresses/places/{place}.js").read_text().split('"')[3]
    return json.loads(gzip.decompress(b64decode(encoded)))


class Delivery(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(sha(FIELD / "SHA256SUMS"), BASE)
        release = data("release.json")
        self.assertEqual(release.get("site_revision"), VERSION)
        self.assertEqual(release["field_manifest_sha256"], BASE)
        self.assertEqual(field.verify(folder, True)["walks"], 252263)
        for path in [
            "solmara.gpkg",
            "addresses/addresses.gpkg",
            "addresses/housing.gpkg",
            "market/journeys.json",
            "explorer/district.js",
            "walks/summary.json",
            "walks/effective.csv.gz",
            "walk.csv",
            "walk.json",
            "basemaps/elevation_100m.tif",
            "climate/coast/home_cells.csv",
            "climate/storms/crossings.csv",
        ]:
            self.assertEqual(sha(folder / path), sha(FIELD / path), path)

    def test_journeys(self):
        record = data("walks/hillside.json")
        self.assertEqual(record["before"], record["after"])
        self.assertEqual(record["after"]["risers"], 97)
        self.assertEqual(record["changed_walks"], 0)
        self.assertEqual(len(record["walks"]), 13)
        self.assertEqual(sum(r["residents"] for r in record["walks"].values()), 64)
        self.assertEqual(data("hillside.json")["weighted_rows"], 32652)

    def test_maps(self):
        profiles = data("terraces/terraces.json")
        sites = profiles["sites"]
        split = profiles["split"]
        report = data("terraces/survey.json")
        self.assertEqual(set(report["revised"]), set(split))
        self.assertEqual(set(sites), set(report["sites"]))
        page = (folder / "index.html").read_text()
        viewer = json.loads(
            page.split('<script id="data" type="application/json">')[1].split(
                "</script>"
            )[0]
        )
        homes = {r["building_id"]: r for r in viewer["terraces"]}
        self.assertEqual(set(homes), set(sites))
        notes = {
            d["id"]: d["terrace"]
            for p in {t["place_id"] for t in sites.values()}
            for d in payload(p)["doors"]
            if "terrace" in d
        }
        self.assertEqual(len(notes), 26)
        with (folder / "climate/terrain_review.csv").open() as fp:
            climate = {r["building_id"]: r for r in csv.DictReader(fp)}
        self.assertEqual(set(climate), set(sites))
        with closing(read(folder / "climate/climate.gpkg")) as db:
            db.row_factory = sqlite3.Row
            terrain = {
                r["building_id"]: dict(r)
                for r in db.execute("SELECT * FROM terrain_review")
            }
        for key, r in sites.items():
            card = homes[key]
            self.assertEqual({k: card[k] for k in r}, r)
            info = notes[r["door_id"]]
            for k in ("steps", "run_m", "length_m", "max_wall_m", "after_pct", "pad_m"):
                self.assertEqual(info[k], r[k])
            for k in ("steps", "pad_m", "max_wall_m", "after_pct"):
                self.assertEqual(terrain[key][k], r[k])
                self.assertEqual(float(climate[key][k]), r[k])
            s = split.get(key, {})
            self.assertEqual(info.get("rear_m"), s.get("rear_m"))
            self.assertEqual(card.get("design", {}).get("rear_m"), s.get("rear_m"))
            self.assertEqual(terrain[key]["rear_m"], s.get("rear_m"))
            self.assertEqual(
                terrain[key]["internal_risers"], s.get("internal_risers", 0)
            )
            self.assertEqual(terrain[key]["platforms"], 1 + int(bool(s)))
            self.assertEqual(terrain[key]["site_revision"], VERSION)
            if s:
                section = card["design"]
                self.assertGreater(section["seam_m"], 0)
                self.assertLess(section["seam_m"], section["span_m"])
                self.assertEqual(len(section["stairs"]), 2 * s["internal_risers"] + 3)
                self.assertEqual(section["stairs"][0][1], s["entry_m"])
                self.assertEqual(section["stairs"][-1][1], s["rear_m"])
                self.assertEqual(r["max_wall_m"], max(s["interior_m"], s["exterior_m"]))


if __name__ == "__main__":
    unittest.main()
