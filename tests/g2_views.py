"""Verify both entry points in a staged 2026.8-G2 reference folder."""

from contextlib import closing
import csv
import json
from pathlib import Path
import re
import sys
import unittest

import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from field_view import paths  # noqa: E402
import g2_views  # noqa: E402
from map_districts import shapes  # noqa: E402
import national_catalog as nc  # noqa: E402
from place_setting import UTM  # noqa: E402

FIELD = Path(sys.argv.pop(1))


def data(page):
    return json.loads(
        page.split('<script id="data" type="application/json">')[1].split("</script>")[
            0
        ]
    )


def rows(name, key):
    with (FIELD / name).open(newline="") as stream:
        return {r[key]: r for r in csv.DictReader(stream)}


class ReferenceMaps(unittest.TestCase):
    def test_household_approaches(self):
        with closing(nc.read(FIELD / "solmara.gpkg")) as db:
            pairs = db.execute(
                """SELECT e.id,e.geom,h.walk_id,h.geom FROM net_edges e
                   JOIN home_access h ON h.id=e.name WHERE e.kind='approach'"""
            ).fetchall()
            self.assertEqual(len(pairs), 5)
            network, kinds = g2_views.streets(db)
            retained = {r[0] for r in db.execute("SELECT id FROM net_edges")} - {
                p[0] for p in pairs
            }
        self.assertEqual(network.keys(), retained | {p[2] for p in pairs})
        self.assertEqual(network.keys(), kinds.keys())
        content = data((FIELD / "Field.html").read_text())
        cards = [
            content["market"],
            content["district"],
            *content["landmarks"],
            *content["terraces"],
        ]
        for old_id, old_blob, walk_id, new_blob in pairs:
            old, new = shapes([old_blob, new_blob])
            old = sh.transform(old, UTM, interleaved=False)
            self.assertNotIn(old_id, network)
            self.assertEqual(kinds[walk_id], "trail")
            self.assertTrue(network[walk_id].equals_exact(new, 0), walk_id)
            for card in cards:
                x, y = card["centre"]
                w = card["width"]
                frame = sh.box(x - w * 0.56, y - w * 0.375, x + w * 0.56, y + w * 0.375)
                for segment in paths(old.intersection(frame)):
                    self.assertNotIn(segment, card["trail"], old_id)
                for segment in paths(new.intersection(frame)):
                    self.assertIn(segment, card["trail"], walk_id)

    def test_growth_targets(self):
        country = (FIELD / "index.html").read_text()
        detail = (FIELD / "Field.html").read_text()
        for page in (country, detail):
            self.assertEqual(page.count('id="growth"'), 1)
        self.assertIn('"#"+p.id+"/2026"', country)
        self.assertIn('"/2026/"+state().building_id', detail)

    def test_links(self):
        country = (FIELD / "index.html").read_text()
        detail = (FIELD / "Field.html").read_text()
        for page in (country, detail):
            self.assertIn("2026.8-G2", page[:12000])
            self.assertNotRegex(page, r'(?:href|src)="(?:https?:)?//|fetch\(')
        for version in ("2026.8-A4", "2026.8-H3", "2026.8-C3", "2026.8-S1"):
            self.assertIn(version, country.split('<script id="data"')[0])
        self.assertIn('href="index.html"', detail.split('<script id="data"')[0])
        self.assertIn("excludes indoor steps", detail)
        links = set(re.findall(r'href="([^"]+)"', country))
        self.assertFalse({"Country.html", "FIELD.md", "index.html#terraces/0"} & links)
        self.assertFalse(
            {
                "Field.html",
                "Field.html#terraces/0",
                "Field.html#landmarks/0",
                "Growth.html",
                "explorer/index.html",
                "climate/Climate.html",
                "addresses/Addresses.html",
                "Simulations.html",
                "Studies.qgz",
                "Access.html",
                "Crossings.html",
                "cartography/Linework.html",
                "cartography/Chart.qgz",
                "cartography/Simulations.html",
                "Field.qgz",
                "country.json",
                "catalog.json",
                "reference.json",
                "REFERENCE.md",
            }
            - links
        )

    def test_national_totals(self):
        records = data((FIELD / "index.html").read_text())["places"]
        self.assertEqual(len(records), 415)
        walks = rows("walks/places.csv", "place_id")
        climate = rows("climate/places.csv", "place_id")
        with closing(nc.read(FIELD / "addresses/addresses.gpkg")) as db:
            doors = dict(
                db.execute("SELECT place_id,count(*) FROM doors GROUP BY place_id")
            )
        for r in records:
            key = r["id"]
            self.assertEqual(r["doors"], doors[key])
            self.assertEqual(r["rain"], round(float(climate[key]["rain_mm"])))
            for season in ("dry", "rainy"):
                self.assertEqual(r[season], int(walks[key][season + "_within_hour"]))

    def test_field_details(self):
        content = data((FIELD / "Field.html").read_text())
        self.assertEqual(len(content["terraces"]), 26)
        self.assertEqual(len(content["landmarks"]), 72)
        self.assertEqual(sum("design" in t for t in content["terraces"]), 13)
        self.assertEqual(sum(t["steps"] for t in content["terraces"]), 97)
        changes = rows("walks/changes.csv", "walk_id")
        with closing(nc.read(FIELD / "addresses/addresses.gpkg")) as db:

            def geom(layer, key):
                return shapes(
                    db.execute(
                        f"SELECT geom FROM {layer} WHERE id=?", (key,)
                    ).fetchone()
                )[0]

            self.assertEqual(
                db.execute("SELECT parent FROM edition").fetchone()[0], "2026.8-G2"
            )
            for t in content["terraces"]:
                walk = changes[t["walk_id"]]
                self.assertEqual(t["door_id"], walk["door_id"])
                self.assertEqual(t["steps"], int(walk["steps"]))
                self.assertEqual(t["walk_grade_pct"], float(walk["max_grade_pct"]))
                self.assertEqual(
                    t["door"],
                    [round(p, 3) for p in geom("doors", t["door_id"]).coords[0]],
                )
                self.assertEqual(
                    t["house"], paths(geom("structures", t["building_id"]))
                )
                self.assertEqual(t["parcel"], paths(geom("lots", t["parcel_id"])))
                for season in ("dry", "rainy"):
                    self.assertEqual(t[season], float(walk[season + "_hospital_min"]))
            for site in content["landmarks"]:
                for door in site["directions"]:
                    point = geom("doors", door["door_id"])
                    self.assertEqual(door["xy"], [round(p, 3) for p in point.coords[0]])
        expected = json.loads((FIELD / "market/journeys.json").read_text())
        self.assertEqual(len(content["trips"]), 8)
        for actual, source in zip(content["trips"], expected, strict=True):
            for k in ("destination", "mode", "season", "minutes", "metres"):
                self.assertEqual(actual[k], source[k])


if __name__ == "__main__":
    unittest.main()
