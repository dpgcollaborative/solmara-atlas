"""Check that the maps and travel table show all 22 civil registration offices."""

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
KINDS = {"cr-office", "civil-registration-office"}
LAYER = "All civil registration offices"


def rows(name):
    with (DATA / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


class RegistrationMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.offices = {
            r["id"]: r
            for name in ("services", "registration-offices")
            for r in rows(f"country/{name}.csv")
            if r["kind"] in KINDS
        }

    def test_web_map_and_download_show_all_22_offices(self):
        path = DATA / "country/registration-offices.geojson"
        collection = json.loads(path.read_text("utf-8"))
        text = (ROOT / "assets/registration-data.js").read_text("utf-8")
        web = json.loads(text[text.index("=") + 1 :].rstrip().rstrip(";"))
        self.assertEqual(web, collection)
        found = {f["properties"]["id"]: f for f in collection["features"]}
        self.assertEqual((len(collection["features"]), len(found)), (22, 22))
        self.assertEqual(set(found), set(self.offices))
        coverage = {r["areaCode"]: r for r in rows("country/registration-coverage.csv")}
        districts = {r["districtCode"]: r for r in rows("country/districts.csv")}
        counts = Counter()
        for key, f in found.items():
            p, source = f["properties"], self.offices[key]
            self.assertEqual(p["name"], source["name"])
            self.assertEqual(
                f["geometry"]["coordinates"],
                [float(source["longitude"]), float(source["latitude"])],
            )
            area = coverage[p["districtCode"]]
            self.assertEqual(p["districtBirths"], int(area["estimatedBirths"]))
            self.assertEqual(
                p["registeredWithinOneYearPercent"],
                float(area["withinOneYearPercent"]),
            )
            self.assertEqual(
                p["districtName"], districts[p["districtCode"]]["district"]
            )
            counts[p["districtCode"]] += 1
        for code, r in districts.items():
            self.assertEqual(counts[code], int(r["civilOffices"]), code)

    def test_nearest_office_knows_the_offices(self):
        trips = [
            r
            for r in rows("context/travel-times.csv")
            if r["destinationType"] == "office"
        ]
        self.assertEqual(len(trips), 33 * 2 * 3)
        homes = {r["settlementId"] for r in self.offices.values()}
        at_home = set()
        for r in trips:
            if r["status"] != "reachable":
                self.assertEqual((r["minutes"], r["destinationId"]), ("", ""))
                continue
            office = self.offices[r["destinationId"]]
            self.assertEqual(r["destinationName"], office["name"])
            if r["settlementId"] in homes and r["mode"] != "ferry":
                self.assertEqual(r["minutes"], "0", r["travelId"])
                self.assertEqual(office["settlementId"], r["settlementId"])
                at_home.add(r["settlementName"])
        # These towns have an office, so nobody there needs to travel.
        self.assertLessEqual({"South Cape", "Velcor", "Vestrel", "Varen"}, at_home)

    def test_qgis_has_a_layer_with_every_office(self):
        with closing(sqlite3.connect(DATA / "qgis/solmara-country.gpkg")) as db:
            found = db.execute(
                "SELECT id, name FROM registration_offices WHERE geom IS NOT NULL"
            ).fetchall()
        self.assertCountEqual(found, [(k, r["name"]) for k, r in self.offices.items()])
        with ZipFile(DATA / "qgis/solmara-context.qgz") as project:
            document = ET.fromstring(project.read("solmara-context.qgs"))
        node = document.find(f".//layer-tree-layer[@name='{LAYER}']")
        self.assertEqual(node.get("checked"), "Qt::Unchecked")


if __name__ == "__main__":
    unittest.main()
