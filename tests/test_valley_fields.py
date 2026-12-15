"""Check the scale and spacing of the fields published for the Marindi valley."""

import json
import unittest
from bisect import bisect_right
from statistics import median

if __package__:
    from .test_landuse import DATA, area_km2
    from .test_locations import metres
else:
    from test_landuse import DATA, area_km2
    from test_locations import metres


class ValleyFieldsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fields = json.loads((DATA / "farmland.geojson").read_text())["features"]

    def test_fields_have_distinct_ids_and_a_mixed_palette(self):
        props = [f["properties"] for f in self.fields]
        self.assertEqual(len({p["area_id"] for p in props}), len(props))
        self.assertTrue(all(p["name"] and p["land_use"] == "cropland" for p in props))
        self.assertEqual({p["tone"] for p in props}, set(range(6)))

    def test_individual_fields_rather_than_valley_sized_cells(self):
        areas = [area_km2(f) for f in self.fields]
        self.assertGreater(sum(areas), 25)
        self.assertLess(max(areas), 0.25)
        self.assertGreater(min(areas), 0.002)
        self.assertLess(median(areas), 0.1)
        self.assertGreater(max(areas), 2 * median(areas))

    def test_fields_have_nearby_neighbours_across_narrow_verges(self):
        # Neighbouring plots should line up across narrow lanes and ditches.
        corners = []
        for index, field in enumerate(self.fields):
            self.assertEqual(field["geometry"]["type"], "Polygon")
            ring = field["geometry"]["coordinates"][0]
            corners.extend((x, y, index) for x, y in ring[:-1])
        corners.sort()
        matched = set()
        for i, (x, y, field) in enumerate(corners):
            # 0.0002 degrees of longitude spans about 22 m at Marindi.
            end = bisect_right(corners, (x + 0.0002,))
            for j in range(i + 1, end):
                u, v, other = corners[j]
                if field != other and metres((x, y), (u, v)) < 20:
                    matched.update((i, j))
        self.assertGreater(len(matched), len(corners) / 2)
