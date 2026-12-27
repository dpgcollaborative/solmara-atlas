"""Cross-check G2 master data, story origins, extracted studies and weighted travel."""

import csv
from contextlib import closing
import gzip
import json
from pathlib import Path
import sys
import unittest

import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from map_districts import shapes  # noqa: E402
import national_catalog as nc  # noqa: E402
from place_setting import UTM  # noqa: E402

ROOT_G2 = Path(sys.argv.pop(1)).resolve()
BASE = ROOT / "data/field"
MOVED = {f"HH-{x:07d}" for x in (2, 4, 5, 8, 9)}


def read(name):
    return json.loads((ROOT_G2 / name).read_text())


class National(unittest.TestCase):
    def test_unsealed_local_register_can_precede_climate(self):
        import g2_national as g
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = root / "local"
            field = root / "reference"
            for folder in (field, local):
                (folder / "addresses").mkdir(parents=True)
            self.assertFalse(g.stage_summaries(field, local))
            self.assertFalse((field / "climate").exists())
            (local / "addresses/settlements.csv").write_text("place_id")
            self.assertFalse(g.stage_summaries(field, local))
            self.assertFalse((field / "addresses/settlements.csv").exists())
            (local / "climate").mkdir()
            (local / "climate/places.csv").write_text("place_id")
            self.assertTrue(g.stage_summaries(field, local))
            for name in ("climate/places.csv", "addresses/settlements.csv"):
                self.assertEqual((field / name).read_text(), "place_id")

    def test_protected_sites_follow_growth(self):
        import g2_national as g

        with closing(nc.read(ROOT_G2 / "addresses/addresses.gpkg")) as db:
            db.execute("ATTACH ? as layout", (g.GROWTH.as_uri() + "?mode=ro",))
            db.execute(
                "ATTACH ? as s",
                ((ROOT_G2 / "terraces/terraces.gpkg").as_uri() + "?mode=ro",),
            )
            for layer, local, link in [
                ("structures", "id", "building_id"),
                ("doors", "id", "door_id"),
                ("lots", "id", "parcel_id"),
                ("gates", "door_id", "door_id"),
                ("walks", "door_id", "door_id"),
            ]:
                pairs = db.execute(f"""SELECT a.geom,b.geom FROM s.terraces t
                  JOIN main.{layer} a ON a.{local}=t.{link}
                  JOIN layout.{layer} b ON b.{local}=t.{link}""").fetchall()
                self.assertEqual(len(pairs), 26, layer)
                a, b = zip(*pairs, strict=True)
                self.assertTrue(
                    sh.equals_exact(shapes(a), shapes(b), 0.001, normalize=True).all(),
                    layer,
                )

    def test_rebuild_contract(self):
        import g2_national as g

        self.assertEqual(g.check_national(ROOT_G2)["moved_homes"], 5)
        with self.assertRaises(FileExistsError):
            g.build(ROOT_G2, ROOT_G2)
        reference = g.pointer("0" * 64)
        self.assertEqual(reference["current"], "2026.8-G2")
        self.assertEqual(reference["open"], "reference/index.html")
        self.assertEqual(reference["manifest_sha256"], "0" * 64)
        with self.assertRaisesRegex(ValueError, "digest"):
            g.pointer("")

    def test_shared_reference(self):
        import hillside_country as c

        record = c.reconcile(ROOT_G2)
        self.assertEqual(
            record["versions"],
            dict(
                edition="2026.8-G2",
                addresses="2026.8-A4",
                housing="2026.8-H3",
                climate="2026.8-C3",
            ),
        )
        self.assertEqual(
            (record["overview"], record["field_maps"]), ("index.html", "Field.html")
        )
        self.assertIn("g2_transport", record["routing"])
        self.assertEqual(record["national_layer_crs"]["home_access"], "EPSG:32744")
        self.assertEqual(record, read("country.json"))

    def test_story_approaches(self):
        with closing(nc.read(ROOT_G2 / "solmara.gpkg")) as db:
            self.assertIn("home_access", nc.tables(db))
            db.execute(
                "ATTACH ? as a",
                ((ROOT_G2 / "addresses/addresses.gpkg").as_uri() + "?mode=ro",),
            )
            rows = db.execute("""SELECT h.id,h.geom,d.geom,w.geom,e.geom,h.fraction,h.length_m
                FROM home_access h JOIN household_links l ON l.id=h.id
                JOIN a.doors d ON d.id=h.door_id AND d.source_id=l.address_id
                JOIN a.walks w ON w.door_id=h.door_id AND w.id=h.walk_id AND w.edge_id=h.edge_id
                JOIN net_edges e ON e.id=h.edge_id
                WHERE h.fraction=w.fraction""").fetchall()
            self.assertEqual({r[0] for r in rows}, MOVED)
            for key, raw, door, walk, leg, f, metres in rows:
                line, point, route, edge = shapes([raw, door, walk, leg])
                edge = sh.transform(edge, UTM, interleaved=False)
                self.assertTrue(line.equals_exact(route, 0.0001), key)
                self.assertTrue(
                    sh.Point(line.coords[0]).equals_exact(point, 0.0001), key
                )
                self.assertLess(
                    sh.Point(line.coords[-1]).distance(
                        edge.interpolate(f, normalized=True)
                    ),
                    0.001,
                )
                self.assertAlmostEqual(line.length, metres, places=5)

    def test_regional_invariants(self):
        catalog = read("catalog.json")
        self.assertEqual(
            (catalog["release"], catalog["parent"]), ("2026.8-G2", "2026.8")
        )
        self.assertEqual(catalog["parent_catalog"], "data/field/catalog.json")
        self.assertEqual(
            json.loads((ROOT / catalog["parent_catalog"]).read_text())["release"],
            catalog["parent"],
        )
        self.assertEqual(nc.describe(ROOT_G2 / "solmara.gpkg"), catalog["layers"])
        nc.validate_links(ROOT_G2 / "solmara.gpkg", catalog["joins"])
        parent = json.loads((BASE / "catalog.json").read_text())
        for key in [
            "adm0",
            "adm1",
            "adm2",
            "adm3",
            "places",
            "rivers",
            "water_reaches",
            "services",
            "net_edges",
            "net_nodes",
            "net_stops",
            "net_crossings",
            "hospital_access",
            "utility_routes",
            "radio_sampling",
            "water_tanks",
            "storm_crossings",
        ]:
            self.assertEqual(
                catalog["layers"][key]["sha256"], parent["layers"][key]["sha256"], key
            )
        for key in [
            "buildings",
            "parcels",
            "addresses",
            "residential_points",
            "walk_paths",
            "walk_access",
            "care_access",
            "current_places",
        ]:
            self.assertNotEqual(
                catalog["layers"][key]["sha256"], parent["layers"][key]["sha256"], key
            )

    def test_all_weighted_estimates(self):
        with closing(nc.read(ROOT_G2 / "solmara.gpkg")) as db:
            db.execute(
                "ATTACH ? as a",
                ((ROOT_G2 / "addresses/addresses.gpkg").as_uri() + "?mode=ro",),
            )
            mapping = dict(
                db.execute(
                    "SELECT d.id,p.id FROM residential_points p JOIN a.doors d ON d.source_id=p.address_id"
                )
            )
            self.assertEqual(len(mapping), 16326)
        with gzip.open(ROOT_G2 / "walks/effective.csv.gz", "rt") as fp:
            doors = {
                mapping[row["door_id"]]: row
                for row in csv.DictReader(fp)
                if row["door_id"] in mapping
            }
        self.assertEqual(len(doors), 16326)
        seen = set()
        calculated = {"dry": 0, "rainy": 0}
        with (ROOT_G2 / "walk.csv").open(newline="") as fp:
            for row in csv.DictReader(fp):
                key, season = row["id"], row["season"]
                door = doors[key]
                seen.add((key, season))
                self.assertEqual(row["edge_id"], door["edge_id"])
                self.assertAlmostEqual(
                    float(row["walk_m"]), float(door["effective_m"]), delta=0.00006
                )
                self.assertAlmostEqual(
                    float(row["minutes"]),
                    float(door[season + "_hospital_min"]),
                    delta=0.000004,
                )
                self.assertEqual(row["hospital"], door[season + "_site"])
                if float(row["minutes"]) <= 60:
                    calculated[season] += int(row["residents"])
        self.assertEqual(len(seen), 32652)
        summary = read("walk.json")
        for season, total in calculated.items():
            self.assertEqual(total, summary[season]["national"]["within60"]["minutes"])

    def test_hillside_context(self):
        with closing(nc.read(ROOT_G2 / "terraces/terraces.gpkg")) as db:
            db.execute(
                "ATTACH ? as a",
                ((ROOT_G2 / "addresses/addresses.gpkg").as_uri() + "?mode=ro",),
            )
            for layer in ("terraces", "approaches"):
                rows = db.execute(f"""SELECT t.building_id,t.walk_grade_pct,w.max_grade_pct,t.clearance_m
                FROM {layer} t JOIN a.walks w ON t.walk_id=w.id""").fetchall()
                self.assertEqual(len(rows), 26)
                self.assertEqual([(k, a, b) for k, a, b, _ in rows if a != b], [])
                for key, grade, _, gap in rows:
                    site = read("terraces/terraces.json")["sites"][key]
                    self.assertEqual(
                        (grade, gap), (site["walk_grade_pct"], site["clearance_m"])
                    )
        import hillside_survey

        self.assertEqual(hillside_survey.audit(ROOT_G2), read("terraces/survey.json"))

    def test_market_and_households(self):
        self.assertEqual(read("summary.json")["residents"], 1318200)
        self.assertEqual(read("summary.json")["release"], "2026.8-G2")
        self.assertEqual(
            nc.sha(ROOT_G2 / "market/journeys.json"),
            nc.sha(BASE / "market/journeys.json"),
        )
        with (
            (ROOT_G2 / "facility-travel.csv").open() as fp,
            (BASE / "facility-travel.csv").open() as old,
        ):
            changed = set()
            paired = 0
            for current, prior in zip(
                csv.DictReader(fp), csv.DictReader(old), strict=True
            ):
                paired += 1
                if current != prior:
                    changed.add(current["originId"])
            self.assertEqual(paired, 21000)
            self.assertEqual(changed, MOVED)


if __name__ == "__main__":
    unittest.main()
