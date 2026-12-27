"""Check that the maps and travel tables show the full health network."""

import csv
import json
import sqlite3
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def rows(name):
    with (DATA / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def web_data(name):
    text = (ROOT / "assets" / name).read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1 :].rstrip().rstrip(";"))


class HealthMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facilities = {r["id"]: r for r in rows("health/facilities.csv")}
        cls.travel = [
            r
            for r in rows("context/travel-times.csv")
            if r["destinationType"] == "hospital"
        ]

    def test_web_map_and_download_show_every_facility(self):
        tables = {
            name: {r["facilityId"]: r for r in rows(f"health/{name}.csv")}
            for name in ("infrastructure", "staffing")
        }
        collection = json.loads((DATA / "health/facilities.geojson").read_text("utf-8"))
        self.assertEqual(web_data("health-data.js"), collection)
        self.assertEqual(len(collection["features"]), 261)
        for f in collection["features"]:
            p = f["properties"]
            source = self.facilities[p["id"]]
            self.assertEqual(
                f["geometry"]["coordinates"],
                [float(source["longitude"]), float(source["latitude"])],
            )
            merged = source | tables["infrastructure"][p["id"]]
            merged |= tables["staffing"][p["id"]]
            for key, value in p.items():
                if key == "refersToName":
                    target = self.facilities.get(p["refersTo"], {"name": ""})
                    self.assertEqual(value, target["name"])
                else:
                    self.assertEqual(str(value), merged[key], (p["id"], key))

    def test_nearest_hospital_knows_all_fourteen(self):
        hospitals = {k for k, f in self.facilities.items() if "hospital" in f["level"]}
        self.assertEqual(len(hospitals), 14)
        nearest = {r["travelId"]: r for r in self.travel}
        self.assertEqual(len(nearest), 33 * 2 * 3)
        for key, r in nearest.items():
            if r["status"] == "reachable":
                self.assertIn(r["destinationId"], hospitals)
                name = self.facilities[r["destinationId"]]["name"]
                self.assertEqual(r["destinationName"], name)
            else:
                self.assertEqual((r["minutes"], r["destinationId"]), ("", ""), key)
        # Eastmere has a hospital, so nobody there needs the road to Navaro.
        home = nearest["ST-0012/hospital/dry/road"]
        self.assertEqual((home["minutes"], home["destinationId"]), ("0", "HF-187"))

    def test_walks_agree_with_the_hospital_access_table(self):
        access = {
            (r["settlementId"], r["season"]): (r["minutes"], r["hospitalId"])
            for r in rows("health/hospital-access.csv")
            if r["mode"] == "foot"
        }
        compared = 0
        for r in self.travel:
            if r["mode"] == "foot" and r["status"] == "reachable":
                minutes, hospital = access[r["settlementId"], r["season"]]
                self.assertEqual(
                    (r["minutes"], r["destinationId"]), (minutes, hospital)
                )
                compared += 1
        self.assertGreater(compared, 50)

    def test_every_copy_of_the_travel_table_agrees(self):
        table = {r["travelId"]: r for r in rows("context/travel-times.csv")}

        def plain(p):
            return {k: "" if v is None else str(v) for k, v in p.items()}

        def same(actual, expected, key):
            for field, value in expected.items():
                if field == "distanceKm" and value:
                    self.assertEqual(float(actual[field]), float(value), key)
                else:
                    self.assertEqual(actual[field], value, (key, field))

        routes = json.loads((DATA / "context/travel-routes.geojson").read_text("utf-8"))
        times = json.loads((DATA / "context/travel-times.geojson").read_text("utf-8"))
        web = web_data("atlas-data.js")["travel"]
        self.assertEqual(len(times["features"]), len(table))
        for collection in (times, routes, web["times"], web["routes"]):
            for f in collection["features"]:
                p = plain(f["properties"])
                same(p, table[p["travelId"]], p["travelId"])
        drawn = {k for k, r in table.items() if r["minutes"] not in ("", "0")}
        for collection in (routes, web["routes"]):
            found = [f["properties"]["travelId"] for f in collection["features"]]
            self.assertCountEqual(found, drawn)
        with closing(sqlite3.connect(DATA / "qgis/solmara-context.gpkg")) as db:
            db.row_factory = sqlite3.Row
            stored = {}
            for name in ("times", "routes"):
                for r in db.execute(f"SELECT * FROM demo_travel_{name}"):
                    self.assertIsNotNone(r["geom"])
                    stored.setdefault(name, []).append(r["travelId"])
                    p = plain({k: r[k] for k in r.keys() if k not in ("fid", "geom")})
                    same(p, table[r["travelId"]], r["travelId"])
            self.assertCountEqual(stored["times"], table)
            self.assertCountEqual(stored["routes"], drawn)

    def test_qgis_has_a_layer_with_every_facility(self):
        with closing(sqlite3.connect(DATA / "qgis/solmara-country.gpkg")) as db:
            found = db.execute(
                "SELECT id, level, beds, power, water, connection, midwives "
                "FROM health_facilities WHERE geom IS NOT NULL ORDER BY fid"
            ).fetchall()
        infrastructure = {r["facilityId"]: r for r in rows("health/infrastructure.csv")}
        staffing = {r["facilityId"]: r for r in rows("health/staffing.csv")}
        self.assertEqual({r[0] for r in found}, set(self.facilities))
        self.assertEqual(len(found), 261)
        # Rows are drawn in order, so hospitals must come after smaller facilities.
        self.assertTrue(all("hospital" in row[1] for row in found[-14:]))
        for key, level, beds, power, water, connection, midwives in found:
            r = infrastructure[key]
            self.assertEqual(level, self.facilities[key]["level"])
            self.assertEqual(beds, int(r["beds"]))
            self.assertEqual((power, water), (r["power"], r["water"]))
            self.assertEqual(connection, r["connection"])
            self.assertEqual(midwives, int(staffing[key]["midwives"]))
        with ZipFile(DATA / "qgis/solmara-context.qgz") as project:
            document = ET.fromstring(project.read("solmara-context.qgs"))
        name = "All health facilities"
        node = document.find(f".//layer-tree-layer[@name='{name}']")
        self.assertEqual(node.get("checked"), "Qt::Unchecked")
        layer = document.find(f"./projectlayers/maplayer[layername='{name}']")
        categories = {c.get("value") for c in layer.findall(".//categories/category")}
        self.assertEqual(categories, set(Counter(r[1] for r in found)))

    def test_offline_map_includes_the_health_files(self):
        with ZipFile(DATA / "solmara-web-map.zip") as web:
            for path in [ROOT / "HEALTH.md", *(DATA / "health").glob("*.*")]:
                name = path.relative_to(ROOT).as_posix()
                expected = path.read_bytes()
                if name == "HEALTH.md":
                    # The older ZIP uses its own relative path to the P2 map.
                    expected = expected.replace(
                        b"maps/coverage.html", b"data/reconciled/index.html"
                    )
                self.assertEqual(web.read(name), expected, name)


if __name__ == "__main__":
    unittest.main()
