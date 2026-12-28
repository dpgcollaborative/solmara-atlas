"""Street orientation and safety on a small synthetic street."""

from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import navaro_rows as rows
import navaro_layout as layout


def small():
    street = s.LineString([[-120, 0], [120, 0]])
    lots = np.array(
        [
            s.box(-14, -17, -4, -6),
            s.box(-15, 9, -3, 20),
            s.box(4, 12, 16, 24),
            s.box(-3, 24, 7, 36),
        ]
    )
    gates = np.array([[-9, -6], [-15, 14], [16, 18], [-3, 30]], float)
    face = np.array([[0, -1], [1, 0], [-1, 0], [1, 0]], float)
    return SimpleNamespace(
        lots=lots,
        gates=gates,
        face=face,
        doors=gates + face * 1.25,
        locked=np.array([True, False, False, False]),
        lanes=np.array([street]),
        types=np.array(["lane"]),
        names=np.array(["Old Street"]),
        land=s.box(-125, -100, 125, 110),
        exclusions=[s.box(-30, 4, -21, 25)],
        kind=np.array(["house"] * 4),
        doc=np.array(["Old Street"] * 4),
        district=np.array(["port"] * 4),
    )


class TestRows(unittest.TestCase):
    def test_infill_keeps_registered_plots_clear_on_both_sides(self):
        c = small()
        before = s.to_wkb(c.lots).tolist()
        mark = c.gates.copy()
        p = rows.rebuild(c, [])
        self.assertEqual(s.to_wkb(c.lots).tolist(), before)
        np.testing.assert_array_equal(mark, c.gates)
        np.testing.assert_array_equal(p.gates[0], c.gates[0])
        self.assertEqual(c.lots[0], p.lots[0])
        self.assertGreaterEqual(sum(layout.frontage(p.gates, p.face, c.lanes)), 3)
        self.assertTrue(all(s.distance(p.lots, c.lanes[0]) > 2.65))
        self.assertTrue(all(s.disjoint(p.lots, c.exclusions[0])))
        self.assertEqual(
            len(s.STRtree(p.lots).query(p.lots, predicate="intersects")[0]), 4
        )
        np.testing.assert_allclose(s.area(c.lots), s.area(p.lots), atol=0.2)
        again = rows.rebuild(c, [])
        np.testing.assert_array_equal(again.gates, p.gates)

    def test_a_new_street_rehouses_displaced_plans_and_reserves_their_entry(self):
        c = small()
        cross = s.LineString([[-120, 16], [120, 16]])
        p = rows.rebuild(c, [cross])
        self.assertTrue(all(s.distance(p.lots, cross) > 2.6))
        self.assertTrue(s.equals_exact(p.lots[0], c.lots[0], 0))
        self.assertTrue(all(s.disjoint(p.lots, c.exclusions[0])))
        for i in [1, 2]:
            self.assertGreater(np.linalg.norm(p.gates[i] - c.gates[i]), 1)
            self.assertAlmostEqual(
                p.lots[i].distance(s.Point(p.gates[i])), 0, delta=0.01
            )

    def test_find_the_street_outside_the_first_search_radius(self):
        c = small()
        c.lots[-1] = s.box(0, 35, 10, 61)
        c.gates[-1] = [0, 48]
        c.doors[-1] = [2, 48]
        p = rows.rebuild(c, [s.LineString([[-120, 5], [120, 5]])])
        self.assertTrue(p.moved[-1])
        self.assertTrue(s.is_valid(p.lots[-1]))

    def test_trial_beyond_the_end_of_a_lane_must_not_collapse_a_house(self):
        c = small()
        c.lanes = np.array([s.LineString([[16, 0], [90, 0]])])
        c.exclusions = [s.box(-125, 2, 125, 4)]
        p = rows.rebuild(c, [])
        np.testing.assert_allclose(np.linalg.norm(p.face, axis=1), 1)
        self.assertTrue(all(s.is_valid(p.lots)))
        np.testing.assert_allclose(s.area(c.lots), s.area(p.lots), atol=0.2)

    def test_courts_and_ridge_allow_more_of_the_original_house_orientation(self):
        old = np.tile([0.5, 0.8660254], (4, 1))
        new = np.tile([0.0, 1.0], (4, 1))
        corrected = rows.local_bearing(
            old, new, np.array(["civic", "port", "courts", "hills"])
        )
        np.testing.assert_allclose(np.linalg.norm(corrected, axis=1), 1)
        self.assertTrue(np.all(np.diff(corrected[:, 0]) > 0))
        self.assertLess(float(corrected[0, 0]), 0.038)
        self.assertGreater(float(corrected[3, 0]), 0.2)

    def test_do_not_silently_leave_a_building_on_a_new_road(self):
        c = small()
        c.locked[:] = True
        with self.assertRaisesRegex(ValueError, "protected"):
            rows.rebuild(c, [s.LineString([[-50, 10], [50, 10]])])

    def test_street_facing_alignment_takes_priority_over_hiding_on_another_block(self):
        c = small()
        p = rows.rebuild(c, [])
        self.assertTrue(np.all(p.gates[1:, 1] > 0))
        self.assertLess(float(np.max(np.linalg.norm(c.gates - p.gates, axis=1))), 33)
        for i in np.flatnonzero(p.moved):
            np.testing.assert_allclose(np.linalg.norm(p.face[i]), 1, atol=0.000001)


if __name__ == "__main__":
    unittest.main()
