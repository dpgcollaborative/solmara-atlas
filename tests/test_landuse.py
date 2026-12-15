"""Check the published land use with the same coordinates as the web map."""

import json
import math
import unittest
from itertools import pairwise
from pathlib import Path

if __package__:
    from .test_locations import contains, point, rows
else:
    from test_locations import contains, point, rows

DATA = Path(__file__).resolve().parents[1] / "data/country"
MARINDI = "ST-0516"


def area_km2(feature):
    """Local approximation for checking the scale of the illustration."""
    geometry = feature["geometry"]
    polygons = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        polygons = [polygons]
    area = 0
    for polygon in polygons:
        for index, ring in enumerate(polygon):
            lat = math.radians(ring[0][1])
            twice_area = sum(x * v - u * y for (x, y), (u, v) in pairwise(ring))
            scale = 111.2**2 * math.cos(lat)
            area += (-1 if index else 1) * abs(twice_area) * scale / 2
    return area


class LandUseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = json.loads((DATA / "built-up.geojson").read_text())["features"]
        cls.fields = json.loads((DATA / "farmland.geojson").read_text())["features"]
        cls.places = {
            r["place_id"]: r for r in rows("administrative/solmara-gazetteer.csv")
        }

    def test_neighbourhoods_scale_with_their_population(self):
        areas = {}
        for feature in self.built:
            properties = feature["properties"]
            place = properties["settlementId"]
            self.assertTrue(properties["name"])
            self.assertIn(properties["kind"], {"centre", "residential", "service"})
            self.assertIn(feature["geometry"]["type"], {"Polygon", "MultiPolygon"})
            area = area_km2(feature)
            self.assertGreater(area, 0)
            areas[place] = areas.get(place, 0) + area
        self.assertEqual(set(areas), set(self.places))
        self.assertGreater(areas["ST-0649"], areas[MARINDI])  # Navaro
        self.assertGreater(areas[MARINDI], areas["ST-0325"])  # Osnor
        density = int(self.places[MARINDI]["residents"]) / areas[MARINDI]
        self.assertTrue(5000 < density < 12000, density)

    def test_all_commune_centres_keep_their_gazetteer_anchor(self):
        centres = {
            f["properties"]["settlementId"]: f["geometry"]
            for f in self.built
            if f["properties"]["kind"] == "centre"
        }
        self.assertEqual(set(centres), {p for p in self.places if p.startswith("ST-")})
        for key, geometry in centres.items():
            self.assertTrue(contains(geometry, point(self.places[key])), key)

    def test_no_resident_or_service_is_in_a_field(self):
        country = json.loads((DATA / "map.json").read_text())
        for row in country["sites"] + country["homes"]:
            with self.subTest(id=row["id"]):
                here = point(row)
                self.assertFalse(
                    any(contains(f["geometry"], here) for f in self.fields)
                )
                uses = [
                    f["properties"]["kind"]
                    for f in self.built
                    if f["properties"]["settlementId"] == row["settlementId"]
                    and contains(f["geometry"], here)
                ]
                if row["id"].startswith("HH-"):
                    self.assertEqual(uses, ["residential"])
                elif row.get("category") == "finance" or row["kind"] == "market":
                    self.assertEqual(uses, ["centre"])
                else:
                    self.assertEqual(uses, ["service"])

    def test_valley_fields_remain_on_the_outskirts(self):
        self.assertGreater(sum(map(area_km2, self.fields)), 25)
        x, y = point(self.places[MARINDI])
        for dx, dy in [(0, 0), (0, 0.005), (-0.004, 0.001)]:
            self.assertFalse(
                any(contains(f["geometry"], (x + dx, y + dy)) for f in self.fields)
            )
        self.assertTrue(
            any(contains(f["geometry"], (x, y - 0.012)) for f in self.fields)
        )

    def test_walks_can_reach_their_doors_without_crossing_roofs(self):
        roofs = json.loads((DATA / "roofs.geojson").read_text())["features"]
        country = json.loads((DATA / "map.json").read_text())
        for row in country["homes"] + country["sites"]:
            covered = any(
                contains(f["geometry"], point(row))
                for f in roofs
                if f["properties"]["settlementId"] == row["settlementId"]
            )
            self.assertFalse(covered, row["id"])

    def test_housing_detail_reaches_the_edges_of_marindi(self):
        def details(name):
            data = json.loads((DATA / f"{name}.geojson").read_text())
            return [
                f
                for f in data["features"]
                if f["properties"]["settlementId"] == MARINDI
            ]

        blocks = details("blocks")
        self.assertEqual(
            {b["properties"]["kind"] for b in blocks},
            {"inner", "outer", "garden", "park"},
        )
        # Check both the inner blocks and the outskirts around the market.
        x, y = point(self.places[MARINDI])
        cells = [polygon for b in blocks for polygon in b["geometry"]["coordinates"]]
        self.assertGreater(len(cells), 150)
        for sx, sy in [(-1, 1), (1, 1), (1, -1), (-1, -1)]:
            self.assertTrue(
                any(
                    (lon - x) * sx > 0.004 and (lat - y) * sy > 0.003
                    for [ring, *_] in cells
                    for lon, lat in ring
                )
            )
        self.assertGreater(sum(map(area_km2, blocks)), 3.0)
        for home in json.loads((DATA / "map.json").read_text())["homes"]:
            if home["settlementId"] == MARINDI:
                self.assertFalse(
                    any(
                        contains(b["geometry"], point(home))
                        for b in blocks
                        if b["properties"]["kind"] == "park"
                    )
                )
        roofs = details("roofs")
        self.assertEqual(
            {r["properties"]["kind"] for r in roofs}, {"housing", "service", "centre"}
        )
        self.assertLess(sum(map(area_km2, roofs)), sum(map(area_km2, blocks)))

    def test_valley_villages_have_building_detail_at_street_scale(self):
        roofs = json.loads((DATA / "roofs.geojson").read_text())["features"]
        covered = {
            f["properties"]["settlementId"]
            for f in roofs
            if f["properties"]["kind"] == "housing"
        }
        for key, place in self.places.items():
            if place["name"] in {"Talmera", "Falga", "Davano"}:
                self.assertIn(key, covered, place["name"])
