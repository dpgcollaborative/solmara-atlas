"""Measure the inventory against the sealed map independently of farm assignment."""

from collections import Counter, defaultdict
from contextlib import closing
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

from osgeo import gdal, ogr
from pyproj import Transformer
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "scripts"))
import agri_land as land  # noqa: E402


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class Review(unittest.TestCase):
    def test_only_positive_commune_area_counts_and_largest_is_first(self):
        plot = sh.box(0, 0, 100, 100)
        areas = {
            "A": sh.box(0, 0, 30, 100),
            "B": sh.box(30, 0, 100, 100),
            "C": sh.box(100, 0, 101, 100),
        }
        parts = land.split(plot, areas)
        self.assertEqual(
            [(key, shape.area) for key, shape in parts], [("B", 7000), ("A", 3000)]
        )
        for last in (29, 31):
            areas["A"] = sh.box(0, 0, last, 100)
            with self.assertRaisesRegex(ValueError, "commune"):
                land.split(plot, areas)

    def test_original_grade_cutoff_has_no_claim_about_crop_or_rights(self):
        self.assertFalse(land.flags("MV-0010", 1, [], 299, 12, set()))
        self.assertEqual(land.flags("MV-0010", 1, [], 300, 12, set()), ["terrain"])
        self.assertEqual(
            set(
                land.flags(
                    "NAGDI-PARCEL-000006",
                    2,
                    ["a"],
                    5,
                    12.01,
                    {"water", "building", "road"},
                )
            ),
            {
                "authored",
                "cross_commune",
                "trail",
                "terrain",
                "water",
                "building",
                "road",
            },
        )

    def test_mixed_editions_fail_before_export(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            pointer = json.loads((DATA / "atlas.json").read_text())
            pointer["current"] = "previous"
            (data / "atlas.json").write_text(json.dumps(pointer))
            with self.assertRaisesRegex(ValueError, "current"):
                land.build(data, data)
            self.assertFalse((data / "land").exists())

    def test_equal_areas_cannot_disguise_a_gap_and_an_overlap(self):
        plot = sh.box(0, 0, 100, 100)
        areas = {"west": sh.box(0, 0, 50, 100), "east": sh.box(45, 0, 95, 100)}
        with self.assertRaisesRegex(ValueError, "commune"):
            land.split(plot, areas)

    def test_overlay_finds_known_conflicts_in_real_layers(self):
        root = DATA / "reference"
        with (
            closing(land.open_db(root / "solmara.gpkg")) as db,
            closing(land.open_db(root / "addresses/addresses.gpkg")) as addresses,
            closing(land.open_db(root / "addresses/housing.gpkg")) as homes,
        ):
            river = land.layer(db, "water_reaches WHERE kind='river' LIMIT 1")[0]
            road = land.layer(db, "net_edges WHERE class='main road' LIMIT 1")[0]
            farm = land.shapes(
                r[0]
                for r in addresses.execute(
                    "SELECT geom FROM structures WHERE id='B-0325-08728'"
                )
            )[0]
            plots = [
                river.interpolate(1).buffer(1),
                road.interpolate(1).buffer(1),
                farm,
            ]
            issues, _, rivers, roads = land.audit(
                plots, DATA / "country", db, addresses, homes
            )
        self.assertIn("water", issues[0])
        self.assertIn("road", issues[1])
        self.assertTrue({"building", "lot"} <= issues[2])
        self.assertEqual((rivers[0], roads[1]), (0, 0))


class Inventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.path = Path(temp.name) / "land"
        land.build(DATA, cls.path.parent)
        cls.fields = rows(cls.path / "fields.csv")
        cls.by_id = {r["field_id"]: r for r in cls.fields}
        cls.info = json.loads((cls.path / "summary.json").read_text())

    def test_all_geometries_and_areas_match_country_and_g2(self):
        source = json.loads((DATA / "country/farmland.geojson").read_text())["features"]
        original = {f["properties"]["area_id"]: f["geometry"] for f in source}
        features = json.loads((self.path / "fields.geojson").read_text())["features"]
        self.assertEqual(
            (len(self.fields), len(self.by_id), len(features)), (844, 844, 844)
        )
        self.assertEqual(self.by_id.keys(), original.keys())
        self.assertEqual(sum(int(r["display"]) for r in self.fields), 782)
        transform = Transformer.from_crs(4326, 32744, always_xy=True).transform
        for f, r in zip(features, self.fields, strict=True):
            key = r["field_id"]
            self.assertEqual(key, r["parcel_id"])
            self.assertEqual(f["id"], key)
            self.assertEqual(f["geometry"], original[key])
            polygon = sh.transform(
                sh.geometry.shape(f["geometry"]), transform, interleaved=False
            )
            self.assertAlmostEqual(polygon.area / 10000, float(r["area_ha"]), places=6)
            self.assertTrue(
                polygon.contains(
                    sh.Point(float(r["easting_m"]), float(r["northing_m"]))
                )
            )
            self.assertEqual(r["district_code"], "XS-0202")
        self.assertAlmostEqual(self.info["area_ha"], 3656.73729, places=5)
        self.assertAlmostEqual(
            float(self.by_id["NAGDI-PARCEL-000006"]["area_ha"]), 3.9997334, places=6
        )

    def test_fragment_totals_and_proxy_joins(self):
        pieces = defaultdict(dict)
        for part in rows(self.path / "parts.csv"):
            pieces[part["field_id"]][part["commune_code"]] = float(part["area_ha"])
        self.assertEqual(sum(map(len, pieces.values())), 912)
        places = {r["place_id"]: r for r in rows(DATA / "reference/climate/places.csv")}
        for key, r in self.by_id.items():
            areas = pieces[key]
            self.assertEqual(r["commune_code"], max(areas, key=areas.get))
            self.assertAlmostEqual(float(r["area_ha"]), sum(areas.values()), places=6)
            self.assertAlmostEqual(
                float(r["commune_share_pct"]),
                100 * max(areas.values()) / sum(areas.values()),
                places=4,
            )
            self.assertEqual("cross_commune" in r["flags"], len(areas) > 1)
            p = places[r["place_id"]]
            self.assertEqual(
                (p["commune_code"], p["name"], p["livelihood_zone"]),
                (r["commune_code"], r["place_name"], r["zone"]),
            )
        self.assertEqual(self.by_id["MV-0169"]["place_id"], "LC-020207-02")

    def test_screen_is_reproducible_and_trail_ids_use_the_active_network(self):
        reasons = Counter(
            flag for r in self.fields for flag in r["flags"].split("|") if flag
        )
        self.assertEqual(
            reasons, {"terrain": 2, "trail": 78, "cross_commune": 68, "authored": 1}
        )
        self.assertEqual(self.info["candidates"], 707)
        self.assertAlmostEqual(self.info["candidate_ha"], 2995.22022, places=5)
        with (
            ogr.ExceptionMgr(),
            ogr.Open(str(DATA / "reference/solmara.gpkg"), 0) as db,
        ):
            edges = db.GetLayerByName("net_edges")
            edges.SetAttributeFilter("class = 'trail'")
            trails = [(f["id"], f.geometry().Clone()) for f in edges]
            for f in db.GetLayerByName("farm_plots"):
                r = self.by_id[f["area_id"]]
                self.assertEqual(r["candidate"], "0" if r["flags"] else "1")
                if r["trail_ids"]:
                    observed = [
                        key for key, shape in trails if shape.Intersects(f.geometry())
                    ]
                    self.assertEqual(sorted(observed), r["trail_ids"].split("|"))
        self.assertTrue(
            any(r["candidate"] == "1" and r["display"] == "0" for r in self.fields)
        )

    def test_climate_and_relief_read_at_field_scale(self):
        self.assertEqual(self.info["climate_period"], "1995-2014")
        for variable in ("temp_c", "rain_mm", "dry_mm", "elevation_m"):
            path = (
                "basemaps/elevation_100m"
                if variable == "elevation_m"
                else f"climate/baseline_{variable}"
            )
            with (
                gdal.ExceptionMgr(),
                gdal.Open(str(DATA / "reference" / (path + ".tif"))) as src,
            ):
                values = src.ReadAsArray()
                transform = gdal.InvGeoTransform(src.GetGeoTransform())
                for r in self.fields:
                    x, y = gdal.ApplyGeoTransform(
                        transform, float(r["longitude"]), float(r["latitude"])
                    )
                    self.assertAlmostEqual(
                        float(r[variable]), float(values[int(y), int(x)]), places=2
                    )
        self.assertLess(float(self.by_id["MV-0169"]["grade_pct"]), 0.4)
        self.assertGreater(float(self.by_id["MV-0823"]["grade_pct"]), 14)

    def test_unmapped_examples_keep_separate_home_and_enterprise(self):
        examples = rows(self.path / "examples.csv")
        self.assertEqual(len(examples), 2)
        self.assertTrue(all(not r["field_id"] for r in examples))
        farm, garden = examples
        self.assertEqual(
            (farm["business_id"], farm["household_id"], farm["premises_id"]),
            ("B-002", "HH-0000002", "PR-002"),
        )
        self.assertEqual(
            (farm["home_door_id"], farm["premises_door_id"]),
            ("D-0325-08725", "D-0325-08728"),
        )
        self.assertEqual(
            (garden["household_id"], garden["business_id"]), ("HH-0000003", "")
        )
        self.assertNotIn("ST-0325", {r["place_id"] for r in self.fields})


if __name__ == "__main__":
    unittest.main()
