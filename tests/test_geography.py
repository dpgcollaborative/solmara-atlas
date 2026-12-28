"""Cross-check the current Atlas, derived navigation layers and the physical model."""

import csv
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def script(path):
    return json.loads(
        (ROOT / path)
        .read_text()
        .removeprefix("globalThis.solmara = ")
        .strip()
        .removesuffix(";")
    )


def rows(filename, statement):
    with closing(
        sqlite3.connect((DATA / filename).as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        return db.execute(statement).fetchall()


class GeographyTests(unittest.TestCase):
    def test_gazetteer_projection_for_the_admin_workbook(self):
        import xml.etree.ElementTree as ET
        from zipfile import ZipFile

        directory = DATA / "administrative"
        with ZipFile(directory / "solmara-administrative-areas.xlsx") as book:
            sheet = ET.fromstring(book.read("xl/worksheets/sheet5.xml"))
        labels, *records = [
            [cell.findtext("{*}v") for cell in row]
            for row in sheet.findall(".//{*}row")
        ]
        self.assertEqual(len(records), 415)
        with (directory / "solmara-gazetteer.csv").open() as stream:
            for cells, place in zip(records, csv.DictReader(stream), strict=True):
                for key, value in zip(labels, cells, strict=True):
                    if key in {"longitude", "latitude"}:
                        self.assertAlmostEqual(
                            float(place[key]), float(value), places=6
                        )
                    else:
                        self.assertEqual(place[key], value)

    def test_access_examples_share_the_exported_geometry(self):
        samples = json.loads((DATA / "geography/Solmara-scenarios.geojson").read_text())
        self.assertEqual(samples["type"], "FeatureCollection")
        trips = {f["id"]: f for f in samples["features"]}
        self.assertEqual(len(trips), 6)
        with (DATA / "administrative/solmara-gazetteer.csv").open() as stream:
            xy = {
                r["place_id"]: [float(r[k]) for k in ("longitude", "latitude")]
                for r in csv.DictReader(stream)
            }
        for name, f in trips.items():
            p = f["properties"]
            line = f["geometry"]["coordinates"]
            self.assertEqual(f["geometry"]["type"], "LineString")
            for endpoint, key in [(line[0], "origin"), (line[-1], "destination")]:
                for a, b in zip(endpoint, xy[p[key]], strict=True):
                    self.assertAlmostEqual(a, b, delta=0.000002)
            self.assertGreater(len(line), 2)
            self.assertEqual(p["status"], "reachable")
            self.assertGreater(p["minutes"], 0)
        base = trips["marindi-dry"]["properties"]
        closed = trips["marindi-detour"]["properties"]
        self.assertGreater(closed["minutes"], base["minutes"])
        self.assertIn(closed["closed_crossing"], base["crossing_ids"])
        self.assertNotIn(closed["closed_crossing"], closed["crossing_ids"])
        for name, mins in [
            ("orvan-dry", 358),
            ("orvan-rainy", 534),
            ("pyr-dry", 239),
            ("pyr-rainy", 370),
        ]:
            self.assertEqual(round(trips[name]["properties"]["minutes"]), mins)

    def test_base_preserves_boundaries_and_settlement_keys(self):
        for table in [
            "admin_country",
            "admin_history",
            "admin_provinces",
            "admin_districts",
            "admin_communes",
            "settlements",
        ]:
            fields = (
                "fid,geom,admin_code,admin_name,admin_level,parent_admin_code,valid_from,valid_until,seat_settlement_id,area_km2"
                if table == "admin_communes"
                else "*"
            )
            sql = f"SELECT {fields} FROM {table} ORDER BY fid"
            self.assertTrue(
                rows("source/solmara-2026.4.gpkg", sql)
                == rows("qgis/solmara.gpkg", sql),
                table,
            )
        self.assertEqual(
            rows(
                "source/solmara-2026.4.gpkg",
                "SELECT admin_code,habitable_km2 FROM admin_communes ORDER BY fid",
            ),
            rows(
                "qgis/solmara.gpkg",
                "SELECT admin_code,allocation_km2 FROM admin_communes ORDER BY fid",
            ),
        )
        old = script("data/source/atlas-2026.4.js")
        web = script("assets/atlas-data.js")

        def places(data):
            return [
                (f["properties"]["place_id"], f["geometry"])
                for f in data["gazetteer"]["features"]
            ]

        self.assertEqual(places(old), places(web))
        self.assertEqual(len(places(web)), 415)
        anchors = json.loads((DATA / "country/map.json").read_text())["places"]
        by_id = {
            f["properties"]["place_id"]: f["properties"]
            for f in web["gazetteer"]["features"]
        }
        self.assertEqual(len(anchors), 66)
        for anchor in anchors:
            for name in ("elevation_m", "basin_id", "mobile"):
                self.assertEqual(anchor[name], by_id[anchor["place_id"]][name])

    def test_web_and_desktop_use_the_same_rivers(self):
        web = script("assets/atlas-data.js")
        self.assertEqual(
            {f["properties"]["source_fid"] for f in web["atlas"]["roads"]["features"]},
            set(range(1, 44)),
        )
        self.assertEqual(len(web["riverIndex"]), 99)
        current = web["atlas"]["rivers"]["features"]
        self.assertGreater(len(current), 99)
        ids = {f["properties"]["reach_id"] for f in current}
        expected = rows(
            "geography/solmara.gpkg",
            "SELECT reach_id FROM water_reaches WHERE kind='river'",
        )
        self.assertEqual(ids, {r[0] for r in expected})
        registry = dict(
            rows("source/solmara-2026.4.gpkg", "SELECT source_id,name FROM rivers")
        )
        self.assertEqual(len(registry), 99)
        for layer in ["geography/solmara.gpkg", "qgis/solmara.gpkg"]:
            self.assertEqual(
                dict(rows(layer, "SELECT source_id,name FROM rivers")), registry
            )
        self.assertEqual(
            {
                f["properties"]["river_id"]: f["properties"]["name"]
                for f in current
                if f["properties"]["river_id"]
            },
            registry,
        )
        self.assertEqual(
            dict(rows("qgis/solmara.gpkg", "SELECT source_id,basin_id FROM rivers")),
            dict(
                rows("geography/solmara.gpkg", "SELECT source_id,basin_id FROM rivers")
            ),
        )

    def test_dem_and_locality_references_are_current(self):
        sql = "SELECT fid,elevation_m FROM elevation_cells ORDER BY fid"
        old = rows("source/solmara-2026.4.gpkg", sql)
        current = rows("qgis/solmara.gpkg", sql)
        self.assertGreater(sum(a != b for a, b in zip(old, current, strict=True)), 1500)
        self.assertEqual(sum(m == 3000 for _, m in current), 1)
        heights = dict(
            rows("geography/solmara.gpkg", "SELECT place_id,elevation_m FROM places")
        )
        localities = dict(
            rows("qgis/solmara.gpkg", "SELECT locality_id,elevation_m FROM localities")
        )
        self.assertEqual(len(localities), 349)
        for code, metres in localities.items():
            self.assertLessEqual(abs(metres - heights[code]), 0.51, code)
        with (DATA / "administrative/solmara-gazetteer.csv").open() as f:
            self.assertEqual(
                {r["place_id"]: float(r["elevation_m"]) for r in csv.DictReader(f)},
                heights,
            )

    def test_projected_sailings_keep_the_original_surveyed_dock_vertices(self):
        sql = "SELECT ferry_id,geom FROM ferry_routes ORDER BY ferry_id"
        self.assertTrue(
            rows("qgis/solmara.gpkg", sql) == rows("source/solmara-2026.4.gpkg", sql)
        )

    def test_ferry_labels_match_routed_sailings(self):
        sailings = dict(
            rows(
                "geography/solmara.gpkg",
                "SELECT ferry_id,round(length_m/1000,2) FROM transport_edges WHERE kind='ferry'",
            )
        )
        web = script("assets/atlas-data.js")["atlas"]["ferries"]["features"]
        self.assertEqual(
            sailings,
            dict(
                rows("qgis/solmara.gpkg", "SELECT ferry_id,length_km FROM ferry_routes")
            ),
        )
        self.assertEqual(
            sailings,
            {f["properties"]["code"]: f["properties"]["lengthKm"] for f in web},
        )

    def test_mobile_and_travel_layers_are_not_stale(self):
        web = script("assets/atlas-data.js")
        self.assertEqual(
            web["context"]["coverage"],
            json.loads((DATA / "context/mobile-coverage.geojson").read_text()),
        )
        self.assertEqual(
            web["travel"]["times"],
            json.loads((DATA / "context/travel-times.geojson").read_text()),
        )
        self.assertEqual(
            web["travel"]["routes"],
            json.loads((DATA / "context/travel-routes.geojson").read_text()),
        )
        self.assertNotEqual(
            web["context"]["coverage"],
            script("data/source/atlas-2026.4.js")["context"]["coverage"],
        )
        expected = {
            p["travelId"]: (p["minutes"], p["status"], p["destinationId"])
            for f in web["travel"]["times"]["features"]
            for p in [f["properties"]]
        }
        self.assertEqual(len(expected), 396)
        sql = "SELECT travelId,minutes,status,destinationId FROM demo_travel_times"
        self.assertEqual(
            {i: (m, s, d) for i, m, s, d in rows("qgis/solmara-context.gpkg", sql)},
            expected,
        )
        self.assertEqual(
            len(
                rows("qgis/solmara-context.gpkg", "SELECT * FROM demo_mobile_coverage")
            ),
            len(web["context"]["coverage"]["features"]),
        )
