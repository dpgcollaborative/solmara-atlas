"""Reconcile the settlement context with the sealed G2, C3 and P1 layers."""

from collections import Counter
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

import shapely as geo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_setting as setting  # noqa: E402

G2, P1 = ROOT / "data/reference", ROOT / "data/population"


def csv_rows(file):
    with file.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class Geometry(unittest.TestCase):
    def test_partial_plot_and_overlap(self):
        origin = geo.Point(0, 0)
        patches = geo.union_all(
            [geo.box(0, -250, 250, 250), geo.box(0, -100, 100, 100)]
        )
        self.assertAlmostEqual(
            setting.cropped_ha(patches, origin, 100), 1.5708, places=3
        )
        self.assertAlmostEqual(setting.cropped_ha(patches, origin, 500), 12.5)
        self.assertEqual(setting.cropped_ha(patches, geo.Point(-500, 0), 250), 0)

    def test_screens_are_context_not_a_zone_replacement(self):
        place = dict(
            zone="coastal-fishing",
            place_type="village",
            sea_m=2000,
            elevation_m=25,
            urban_m=4900,
            urban_rainy_min=30,
            farm_m=5000,
        )
        self.assertNotIn("inland_fishing", setting.flags(place))
        self.assertIn("urban_fringe", setting.flags(place))
        place.update(sea_m=2000.1, urban_rainy_min=30.1)
        self.assertIn("inland_fishing", setting.flags(place))
        self.assertNotIn("urban_fringe", setting.flags(place))
        self.assertEqual(place["zone"], "coastal-fishing")


class National(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.out = Path(temp.name)
        setting.build(G2, P1, cls.out)
        cls.folder = cls.out / "setting"
        cls.rows = csv_rows(cls.folder / "places.csv")
        cls.places = {r["place_id"]: r for r in cls.rows}
        cls.summary = json.loads((cls.folder / "summary.json").read_text())

    def test_all_415_places_with_unchanged_zones_and_resident_controls(self):
        self.assertEqual((len(self.places), len(self.rows)), (415, 415))
        controls = csv_rows(P1 / "places.csv")
        climate = {r["place_id"]: r for r in csv_rows(G2 / "climate/places.csv")}
        access = {r["place_id"]: r for r in csv_rows(P1 / "access/places.csv")}
        self.assertEqual(len(set(r["zone"] for r in self.rows)), 9)
        for p in controls:
            key = p["place_id"]
            s = self.places[key]
            for k in (
                "zone",
                "name",
                "place_type",
                "district_code",
                "households",
                "residents",
            ):
                self.assertEqual(p[k], s[k])
            for k in (
                "sea_m",
                "river_m",
                "rain_mm",
                "dry_mm",
                "wet_mm",
                "centre_grade_pct",
                "elevation_m",
            ):
                self.assertEqual(float(s[k]), float(climate[key][k]))
            for k in ("rainy60", "rainy_foot60", "coast100"):
                self.assertEqual(s[k], access[key][k])
        self.assertEqual(sum(int(p["residents"]) for p in self.rows), 1318200)

    def test_field_area_uses_the_mapped_valley_only(self):
        self.assertEqual(self.summary["farm_plots"], 844)
        self.assertAlmostEqual(self.summary["cropland_ha"], 3656.737, places=3)
        self.assertEqual(self.summary["plot_districts"], ["XS-0202"])
        for p in self.rows:
            areas = [float(p["farm_ha_" + str(r)]) for r in (500, 1000, 2000, 3000)]
            self.assertEqual(areas, sorted(areas))
            for r, value in zip([500, 1000, 2000, 3000], areas):
                self.assertLessEqual(value, 3.142 * r * r / 10000)
                if float(p["farm_m"]) >= r:
                    self.assertEqual(value, 0)
        self.assertAlmostEqual(
            float(self.places["ST-0516"]["farm_m"]), 504.775, places=2
        )
        self.assertAlmostEqual(
            float(self.places["ST-0692"]["farm_ha_2000"]), 101.198, places=2
        )
        self.assertEqual(float(self.places["ST-0325"]["farm_ha_3000"]), 0)
        self.assertEqual(self.places["ST-0325"]["hub_ids"], "AG-001")
        self.assertEqual(self.places["ST-0692"]["hub_ids"], "AG-002")
        self.assertEqual(self.places["ST-0014"]["hub_kinds"], "packing-house")
        self.assertEqual(self.places["ST-0516"]["hub_ids"], "MK-001")

    def test_routing_is_distinct_from_proximity(self):
        urban = {
            r["place_id"]
            for r in self.rows
            if r["place_type"] in ("town", "market-town", "port-city")
        }
        self.assertEqual(
            urban,
            {r["place_id"] for r in csv_rows(P1 / "places.csv") if r["urban"] == "1"},
        )
        for p in self.rows:
            for field in ("urban_id", "urban_rainy_id"):
                self.assertIn(p[field], urban)
            self.assertEqual(float(p["urban_rainy_min"]) == 0, p["place_id"] in urban)
            self.assertEqual(float(p["urban_m"]) == 0, p["place_id"] in urban)
            self.assertLessEqual(
                float(p["urban_dry_min"]), float(p["urban_rainy_min"]) + 1e-5
            )
        self.assertGreater(float(self.places["ST-0739"]["urban_rainy_min"]), 300)
        self.assertGreater(float(self.places["ST-0904"]["road_m"]), 1000)
        self.assertEqual(
            [p["place_id"] for p in self.rows if float(p["stop_offset_m"]) > 1],
            ["ST-0516"],
        )
        self.assertTrue(any(p["urban_id"] != p["urban_rainy_id"] for p in self.rows))

    def test_flag_sensitivity_and_nonadditive_areas(self):
        for flag, limit, field, zone in (
            ("inland_fishing", 2000, "sea_m", "coastal-fishing"),
            ("irrigation_unmapped", 2000, "farm_m", "irrigated-farming"),
        ):
            expected = {
                p["place_id"]
                for p in self.rows
                if p["zone"] == zone and float(p[field]) > limit
            }
            actual = {p["place_id"] for p in self.rows if flag in p["flags"].split("|")}
            self.assertTrue(expected)
            self.assertEqual(actual, expected)
        levels = csv_rows(self.folder / "sensitivity.csv")
        grouped = Counter(r["flag"] for r in levels)
        self.assertGreaterEqual(len(grouped), 5)
        self.assertTrue(all(n == 3 for n in grouped.values()))
        self.assertGreater(
            sum(float(p["farm_ha_3000"]) for p in self.rows),
            self.summary["cropland_ha"],
        )
        self.assertLessEqual(
            self.summary["unique_ha_3000"], self.summary["cropland_ha"]
        )

    def test_write_once(self):
        self.assertEqual({f.name for f in self.out.iterdir()}, {"setting"})
        with self.assertRaises(FileExistsError):
            setting.build(G2, P1, self.out)


if __name__ == "__main__":
    unittest.main()
