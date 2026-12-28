import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/country"


def table(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


class MapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((DATA / "map.json").read_text())

    def test_sites(self):
        source = table(DATA / "sites.csv") + table(ROOT / "data/context/facilities.csv")
        sites = self.data["sites"]
        self.assertCountEqual([s["id"] for s in sites], [s["id"] for s in source])
        self.assertEqual(
            {s["category"] for s in sites},
            {
                "education",
                "economy",
                "finance",
                "government",
                "welfare",
                "health",
                "emergency",
                "transport",
            },
        )
        self.assertEqual([s["id"] for s in sites if s["shelter"]], ["SC-006"])
        positions = {r["id"]: r for r in table(DATA / "locations.csv")}
        for row in sites + self.data["homes"]:
            for field in ("longitude", "latitude"):
                self.assertEqual(row[field], float(positions[row["id"]][field]))

    def test_journeys(self):
        people = {p["id"]: p for p in self.data["people"]}
        homes = {h["id"]: h for h in self.data["homes"]}
        sites = {s["id"] for s in self.data["sites"]}
        self.assertEqual(set(people), {r["id"] for r in table(DATA / "people.csv")})
        self.assertEqual(set(homes), {r["id"] for r in table(DATA / "households.csv")})
        self.assertEqual(self.data["events"], table(DATA / "timeline.csv"))
        for p in people.values():
            self.assertIn(p["householdId"], homes)
            self.assertLessEqual(set(p["siteIds"]), sites)
        self.assertLessEqual(
            {"MK-001", "SC-001", "HC-001", "HF-002", "PS-002"},
            set(people["P-001"]["siteIds"]),
        )
        self.assertEqual(homes["HH-0000003"]["income"], 3400)
        self.assertEqual(homes["HH-0000003"]["spending"], 3220)
        self.assertEqual(homes["HH-0000003"]["closingFunds"], 780)

    def test_zone_assumptions(self):
        self.assertEqual(len(self.data["zones"]), 9)
        self.assertEqual(self.data["zones"]["outer-island"]["accounts"], 40)
        self.assertEqual(sum(d["cyclone"] for d in self.data["districts"]), 5)
        self.assertEqual(self.data["languages"]["official"], ["eo", "en", "fr", "ar"])

    def test_country_translations(self):
        data = self.data
        narrative = {
            h[k] for h in data["homes"] for k in ("description", "assets", "travel")
        }
        narrative.update(p["role"] for p in data["people"])
        narrative.update(e["event"] for e in data["events"])
        narrative.update(s["role"] for s in data["staff"])
        narrative.update(
            s[field] for s in data["scenarios"] for field in ("title", "initialState")
        )
        narrative.update(z["livelihoods"] for z in data["zones"].values())
        sites = {s[k] for s in data["sites"] for k in ("services", "access")}
        for name, expected in (("site", sites), ("resident", narrative)):
            messages = json.loads((DATA / f"{name}-text.json").read_text())
            self.assertEqual(set(messages), expected)
            for key, languages in messages.items():
                self.assertEqual(set(languages), {"eo", "fr", "ar"}, key)
                self.assertTrue(all(value.strip() for value in languages.values()), key)

    def test_language_is_a_personal_preference(self):
        people = {p["id"]: p["preferredLanguage"] for p in table(DATA / "people.csv")}
        self.assertEqual(set(people.values()), set(self.data["languages"]["official"]))
        self.assertEqual(
            people, {p["id"]: p["preferredLanguage"] for p in self.data["people"]}
        )

    def test_all_services_download(self):
        rows = table(DATA / "services.csv")
        geo = json.loads((DATA / "services.geojson").read_text())
        self.assertEqual(geo["type"], "FeatureCollection")
        self.assertEqual(len(rows), 70)
        self.assertEqual(len(geo["features"]), len(rows))
        for row, site, feature in zip(
            rows, self.data["sites"], geo["features"], strict=True
        ):
            self.assertEqual(row["id"], site["id"])
            self.assertEqual(feature["properties"], site)
            self.assertEqual(
                feature["geometry"],
                {"type": "Point", "coordinates": [site["longitude"], site["latitude"]]},
            )

    def test_offline_geography(self):
        from zipfile import ZipFile

        with (
            ZipFile(ROOT / "data/solmara-web-map.zip") as web,
            ZipFile(ROOT / "data/solmara-qgis.zip") as qgis,
        ):
            self.assertIn(b'href="miniature/index.html"', web.read("index.html"))
            self.assertIn("scripts/qgis_network.py", qgis.namelist())
            for path in (ROOT / "miniature").rglob("*"):
                if path.is_file() and (
                    path.suffix in {".js", ".css", ".html", ".md"}
                    or path.name == "LICENSE"
                ):
                    key = path.relative_to(ROOT).as_posix()
                    self.assertTrue(web.read(key) == path.read_bytes(), key)
            for path in (ROOT / "data/geography").iterdir():
                if path.suffix in {".qgz", ".gpkg", ".json", ".geojson", ".tif"}:
                    self.assertTrue(
                        qgis.read("geography/" + path.name) == path.read_bytes(),
                        path.name,
                    )
            for key in [
                "scripts/simulate_access.py",
                "scripts/qgis_network.py",
                "RIVERS.md",
                "data/source/river-names.json",
                "data/source/solmara-2026.4.gpkg",
                "data/source/travel.json",
            ]:
                self.assertEqual(qgis.read(key), (ROOT / key).read_bytes())
                self.assertEqual(web.read(key), qgis.read(key))

    def test_offline_copies(self):
        from zipfile import ZipFile

        with (
            ZipFile(ROOT / "data/solmara-web-map.zip") as web,
            ZipFile(ROOT / "data/solmara-qgis.zip") as qgis,
        ):
            self.assertNotIn(b'href="data/solmara-web-map.zip"', web.read("index.html"))
            for path in [
                *(ROOT / "assets").glob("*.*"),
                *DATA.glob("*.*"),
                ROOT / "data/solmara-qgis.zip",
            ]:
                self.assertEqual(
                    web.read(path.relative_to(ROOT).as_posix()),
                    path.read_bytes(),
                    path.name,
                )
            for path in (ROOT / "data/qgis").glob("*.qg*"):
                self.assertEqual(qgis.read(path.name), path.read_bytes())
            for path in (ROOT / "data/qgis").glob("*.gpkg"):
                self.assertEqual(qgis.read(path.name), path.read_bytes())
