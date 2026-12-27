"""Urban design geometry, independent from the original address register."""

from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import navaro_plan as plan
import navaro_layout as layout


class TestStreetDesign(unittest.TestCase):
    def test_distance_and_alignment_follow_the_door_wall(self):
        # The building's first edge and its longest edge can both be misleading.
        building = [[14, 6], [14, 16], [7, 16], [7, 10], [4, 10], [4, 6]]
        gate = [9, 4]
        door = [9, 6]
        lots = [s.box(3, 4, 15, 17)]
        line = s.LineString([[0, 0], [20, 0]])
        face = layout.fronts([building], [door], [gate], lots)
        np.testing.assert_allclose(face[0], [0, 1], atol=1e-8)
        self.assertAlmostEqual(layout.bearing_error(face, [[20, 0]])[0], 0)
        self.assertAlmostEqual(layout.bearing_error(face, [[0, 20]])[0], 90)
        self.assertAlmostEqual(layout.bearing_error(-face, [[-20, 0]])[0], 0)
        self.assertEqual(layout.frontage([gate], face, [line]).tolist(), [True])
        self.assertEqual(layout.frontage([gate], -face, [line]).tolist(), [False])
        self.assertEqual(layout.frontage([[9, 11]], face, [line]).tolist(), [False])

    def test_move_only_ordinary_housing_with_no_case_or_shared_compound(self):
        for kind in ("housing", "mixed"):
            generic = {"id": "D-a", "hazards": ["Low coast"], "basis": "generated"}
            b = [None, None, range(16), kind, None, None, None, "Y"]
            self.assertFalse(plan.protected(generic, b, set(), set()))
            self.assertTrue(plan.protected(generic, b, {"D-a"}, set()))
            self.assertTrue(plan.protected(generic, b, set(), {"Y"}))
            for attr, val in (
                ("notes", ["one meter"]),
                ("site", "S"),
                ("case", "Case"),
                ("basis", "premises"),
            ):
                self.assertTrue(plan.protected({**generic, attr: val}, b, set(), set()))
        for kind in ("service", "office", "store"):
            self.assertTrue(
                plan.protected(generic, [0, 0, 0, kind, 0, 0, 0, "Y"], set(), set())
            )

    def test_corner_entrance_follows_a_wall_rather_than_the_cut_corner_of_the_yard(
        self,
    ):
        building = [[0, 0], [24, 0], [24, 12], [0, 12]]
        yard = s.Polygon(
            [[-2, 0], [0, -2], [24, -2], [26, 0], [26, 12], [24, 14], [0, 14], [-2, 12]]
        )
        for ring in [building, building[::-1]]:
            a = layout.fronts([ring], np.array([[0, 0]]), np.array([[-1, -1]]), [yard])
            np.testing.assert_allclose(a[0], [0, 1])

    def test_moves_are_rigid_and_face_both_sides_of_a_street(self):
        shape = np.array([[4, 4], [12, 4], [12, 17], [4, 17]])
        for direction in [[1, 0], [0, -1], [-1, 0], [0.6, 0.8]]:
            out = layout.reorient(shape, [8, 4], [0, 1], [27, 29], direction)
            self.assertAlmostEqual(s.Polygon(out).area, 104)
            np.testing.assert_allclose(np.mean(out[:2], axis=0), [27, 29])
            np.testing.assert_allclose((out[3] - out[0]) / 13, direction)

    def test_urban_types_follow_landmarks_instead_of_one_style_per_area(self):
        self.assertEqual(plan.character("North east", 408191, 8881772), "port")
        self.assertEqual(plan.character("North west", 407331, 8881592), "civic")
        self.assertEqual(plan.character("Western extension", 403010, 8882255), "hills")
        self.assertEqual(plan.character("South west", 407300, 8880900), "courts")
        self.assertEqual(plan.character("North west", 406100, 8883000), "residential")
        self.assertEqual(plan.character("Port centre", 407800, 8881425), "port")

    def test_all_relocated_lots_keep_a_margin_from_the_street(self):
        street = s.LineString([[-10, 0], [10, 0]])
        lots = [s.box(-6, 4, 6, 9), s.box(-6, 1, 6, 9)]
        self.assertEqual(layout.clear_of(lots, [street], 2.7).tolist(), [True, False])
        self.assertEqual(layout.clear_of(lots, [], 3).tolist(), [True, True])


if __name__ == "__main__":
    unittest.main()
