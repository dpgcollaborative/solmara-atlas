"""Street alignment and block measurements on small synthetic windows."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import shapely as s
from shapely.affinity import rotate

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import navaro_comparison as comparison


class StreetComparison(unittest.TestCase):
    def test_measure_near_from_wall_and_alignment_from_either_axis(self):
        road = s.LineString([(-50, 0), (50, 0)])
        homes = [
            s.box(-25, 12, -20, 32),
            rotate(s.box(-4, 4, 4, 9), 30),
            s.box(15, 13, 23, 18),
            s.box(48, 0, 60, 10),  # Centroid outside, even though the roof crosses.
        ]
        data = comparison.survey((0, 0), [road], homes, radius=50)
        self.assertEqual((data["count"], data["near"], data["aligned"]), (3, 2, 50))
        self.assertAlmostEqual(data["median_error"], 15)
        self.assertEqual(data["median_distance"], 12)
        json.dumps(data, allow_nan=False)

    def test_clamp_tangent_at_the_end_of_a_bent_street(self):
        road = s.LineString([(-4, 0), (0, 0), (0, 30)])
        home = s.box(-3, -3, 3, 3)
        data = comparison.survey((0, 0), [road], [home])
        self.assertAlmostEqual(data["median_error"], 26.56505118)
        self.assertEqual(data["aligned"], 0)

    def test_node_crossings_without_adding_the_window_border(self):
        roads = [s.LineString([(-500, y), (500, y)]) for y in (0, 10, 50)] + [
            s.LineString([(x, -100), (x, 100)]) for x in (0, 30, 80)
        ]
        data = comparison.survey((0, 0), roads, [], radius=90)
        self.assertEqual(data["blocks"], 2)
        self.assertAlmostEqual(data["median_ha"], 0.16)
        self.assertEqual(data["near"], 0)
        json.dumps(data, allow_nan=False)

    def test_reject_a_finite_but_undersized_rectangle(self):
        road = s.LineString([(-4, 0), (4, 0)])
        with patch.object(s, "oriented_envelope", return_value=[s.box(-1, -1, 1, 1)]):
            with self.assertRaisesRegex(ValueError, "rectangle"):
                comparison.survey((0, 0), [road], [s.box(-3, -3, 3, 3)])

    def test_filter_overpass_ways_and_reproject_before_measuring(self):
        def way(tags, points):
            return {
                "type": "way",
                "tags": tags,
                "geometry": [{"lon": x, "lat": y} for x, y in points],
            }

        ring = [(57, -20), (57.0001, -20), (57.0001, -19.9999), (57, -20)]
        records = [
            way({"building": "house"}, ring),
            way({"building": "yes"}, ring[:-1]),
            way({"building": "roof"}, ring),
            way({"highway": "residential"}, ring[:2]),
            way({"highway": "service"}, ring[:2]),
        ]
        lines, homes = comparison.ways(records, 32740)
        self.assertEqual((len(lines), len(homes)), (1, 1))
        self.assertAlmostEqual(lines[0].length, 10.46, places=1)
        self.assertAlmostEqual(homes[0].area, 57.9, delta=0.5)

    def test_sample_file_cli_uses_its_city_centre(self):
        def point(dx, dy):
            return {"lon": 57.5034 + dx * 0.0001, "lat": -20.1611 + dy * 0.0001}

        ring = [point(0, 0), point(1, 0), point(1, 1), point(0, 1), point(0, 0)]
        ways = [
            {"type": "way", "tags": {"building": "yes"}, "geometry": ring},
            {"type": "way", "tags": {"highway": "primary"}, "geometry": ring[:2]},
        ]
        data = json.dumps({"elements": ways}).encode()
        with (
            patch.object(sys, "argv", ["comparison", "mauritius-sample.json"]),
            patch.object(Path, "read_bytes", return_value=data),
            redirect_stdout(StringIO()) as output,
        ):
            comparison.main()
        report = json.loads(output.getvalue())["Port Louis"]
        self.assertEqual((report["near"], report["aligned"]), (1, 100))


if __name__ == "__main__":
    unittest.main()
