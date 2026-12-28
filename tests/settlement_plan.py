"""Checks for the map overlay. Keep named places and travel inputs fixed."""

from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import settlement_plan as plan


class Fronts(unittest.TestCase):
    def test_only_single_generated_non_service_dwellings_are_eligible(self):
        homes = [["B", [], [], "housing", 1, None, 2004, f"plot{n}"] for n in range(6)]
        doors = [
            dict(id=str(n), b=n, basis="generated", path=[0, 0, 2, 2]) for n in range(6)
        ]
        self.assertEqual(
            plan.candidates(homes, doors, {"2"}), {0: 0, 1: 1, 3: 3, 4: 4, 5: 5}
        )
        doors[1]["site"] = "HC-001"
        doors[3]["basis"] = "premises"
        doors[4]["case"] = "walk"
        doors.append(dict(doors[5], id="5B"))
        self.assertEqual(plan.candidates(homes, doors, {"2"}), {0: 0})
        homes.append(["shed", [], [], "store", 1, None, 2001, "plot0"])
        self.assertEqual(plan.candidates(homes, doors, {"2"}), {})

    def test_connections_stop_at_first_street_without_crossing_another_yard(self):
        streets = [s.LineString([(0, 0), (0, 20)]), s.LineString([(-5, 0), (-5, 20)])]
        yards = np.array([s.box(5, 1, 7, 3), s.box(5, 6, 7, 8), s.box(1, 6, 3, 8)])
        gates = np.array([[5.0, 2.0], [5.0, 7.0], [1.0, 7.0]])
        ends, valid = plan.contacts(gates, yards, streets, [s.box(0.2, 6, 0.4, 8)])
        np.testing.assert_array_equal(valid, [True, False, False])
        np.testing.assert_allclose(ends[0], [0, 2])

    def test_terraces_and_national_road_drawings_are_reserved(self):
        protected = plan.terrace_doors()
        self.assertEqual(len(protected), 26)
        self.assertIn("D-0238-102990", protected)
        chart = {"network": s.STRtree([s.LineString([(101, 105), (120, 105)])])}
        d = {"origin": [100, 100], "bounds": [100, 100, 140, 130]}
        routes = plan.chart_roads(d, chart)
        self.assertTrue(s.intersects(routes[0], s.box(3, 3, 7, 7)))
        self.assertFalse(s.intersects(routes[0], s.box(3, 10, 7, 14)))

    def test_clear_crowns_remain(self):
        trees = [
            [101, 102, 1, "palm"],
            [104, 105, 1.2, "shade"],
            [144, 123, 1.6, "shade"],
        ]
        self.assertEqual(
            plan.thin(
                trees,
                np.array([100, 100]),
                [s.box(1, 1, 3, 3), s.LineString([(4, 4), (4, 6)])],
            ),
            [0, 1],
        )


if __name__ == "__main__":
    unittest.main()
