"""Check the fictional map points against the atlas used for display."""

import csv
import json
import math
import unittest
from itertools import combinations, pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rows(path):
    with (ROOT / "data" / path).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source, strict=True))


def point(row):
    return float(row["longitude"]), float(row["latitude"])


def metres(a, b):
    # Local equirectangular approximation for short walks.
    dx = (b[0] - a[0]) * math.cos(math.radians(a[1]))
    return 111_200 * math.hypot(dx, b[1] - a[1])


def in_ring(point, ring):
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in pairwise(ring):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def contains(geometry, point):
    polygons = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        polygons = [polygons]
    return any(
        in_ring(point, outer) and not any(in_ring(point, hole) for hole in holes)
        for outer, *holes in polygons
    )


class LocationTests(unittest.TestCase):
    def test_locations(self):
        script = (ROOT / "assets/atlas-data.js").read_text(encoding="utf-8")
        atlas = json.loads(script.split("=", 1)[1].strip().removesuffix(";"))["atlas"]
        communes = {
            f["properties"]["code"]: f["geometry"]
            for f in atlas["communes"]["features"]
        }
        places = {
            r["place_id"]: r for r in rows("administrative/solmara-gazetteer.csv")
        }
        sources = rows("context/facilities.csv") + rows("country/sites.csv")
        sources += rows("country/households.csv")
        locations = rows("country/locations.csv")
        self.assertCountEqual([r["id"] for r in sources], [r["id"] for r in locations])
        points = {r["id"]: point(r) for r in locations}
        for row in locations:
            self.assertTrue(row["placement"].strip(), row["id"])
        for row in sources:
            with self.subTest(id=row["id"]):
                place = places[row["settlementId"]]
                here = points[row["id"]]
                self.assertTrue(contains(communes[place["commune_code"]], here))
                self.assertTrue(
                    any(
                        contains(f["geometry"], here) for f in atlas["land"]["features"]
                    )
                )
                self.assertFalse(
                    any(
                        contains(f["geometry"], here)
                        for f in atlas["lakes"]["features"]
                    )
                )
                self.assertLess(
                    metres(here, point(place)),
                    800 if "village" in place["place_type"] else 2000,
                )
        for a, b in combinations(points, 2):
            self.assertGreater(metres(points[a], points[b]), 35, (a, b))

        self.assertEqual(points["MK-001"], point(places["ST-0516"]))
        self.assertLess(metres(points["MK-001"], points["AT-002"]), 70)
        self.assertLess(metres(points["HH-0000001"], points["HH-0000007"]), 80)
        for row in sources:
            if row.get("kind") == "ferry-terminal":
                origin = places[row["settlementId"]]["name"]
                route = next(
                    f
                    for f in atlas["ferries"]["features"]
                    if f["properties"]["origin"] == origin
                )
                self.assertLess(
                    metres(points[row["id"]], route["geometry"]["coordinates"][0]), 100
                )
