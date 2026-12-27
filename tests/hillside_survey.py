"""Regression and geometric counterexamples for the hillside survey."""

from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hillside_survey as survey  # noqa: E402

FIELD = ROOT / "data/field"


def flat(x, y, height):
    return sh.force_3d(sh.box(x, y, x + 1, y + 1), height)


class Geometry(unittest.TestCase):
    def test_internal_cliff_despite_level_perimeter(self):
        faces = [
            flat(x, y, 3.01 if x == y == 1 else 0) for x in range(3) for y in range(3)
        ]
        mesh = survey.Surface(sh.box(0, 0, 3, 3), faces)
        self.assertAlmostEqual(mesh.external(lambda xy: np.zeros(len(xy))), 0)
        self.assertAlmostEqual(mesh.internal(), 3.01)
        with self.assertRaisesRegex(ValueError, "internal"):
            survey.limit(0, mesh.internal())

    def test_stepped_face_midway_along_unbroken_edge(self):
        faces = [sh.force_3d(sh.box(0, 0, 1, 3), 0)]
        faces.extend(flat(1, y, h) for y, h in enumerate([2, 4, 2]))
        mesh = survey.Surface(sh.box(0, 0, 2, 3), faces)
        self.assertAlmostEqual(mesh.internal(), 4)

    def test_boundary_sampled_between_corners(self):
        mesh = survey.Surface(sh.box(0, 0, 1, 1), [flat(0, 0, 0)])

        def dem(xy):
            return 3.02 - 2 * abs(xy[:, 0] - 0.5)

        self.assertAlmostEqual(mesh.external(dem), 3.02)
        with self.assertRaisesRegex(ValueError, "external"):
            survey.limit(mesh.external(dem), 0)

    def test_same_total_area_cannot_hide_overlap_and_gap(self):
        with self.assertRaisesRegex(ValueError, "coverage"):
            survey.Surface(sh.box(0, 0, 2, 1), [flat(0, 0, 1), flat(0, 0, 1)])

    def test_warped_faces_need_triangulation(self):
        warped = sh.Polygon([(0, 0, 1), (0, 1, 1), (1, 1, 1), (1, 0, 0)])
        with self.assertRaisesRegex(ValueError, "planar"):
            survey.Surface(sh.box(0, 0, 1, 1), [warped])

    def test_sloping_face_discloses_depths_despite_zero_net_volume(self):
        plane = sh.Polygon([(0, 0, 1), (0, 1, 1), (1, 1, 3), (1, 0, 3)])
        mesh = survey.Surface(sh.box(0, 0, 1, 1), [plane])
        diagnostics = mesh.relief(lambda xy: np.full(len(xy), 2))
        self.assertEqual(diagnostics["max_face_pct"], 200)
        self.assertEqual(diagnostics["vertex_cut_m"], 1)
        self.assertEqual(diagnostics["vertex_fill_m"], 1)

    def test_flat_roof_must_be_supported_even_at_a_corner(self):
        mesh = survey.Surface(sh.box(0, 0, 2, 1), [flat(0, 0, 1), flat(1, 0, 1.1)])
        mesh.check_support(sh.box(0.1, 0.1, 1, 0.9), 1)
        with self.assertRaisesRegex(ValueError, "support"):
            mesh.check_support(sh.box(0.1, 0.1, 1.01, 0.9), 1)

    def test_level_approach_cannot_float_mid_run(self):
        faces = [flat(x, 0, h) for x, h in enumerate([1, 0.9, 1])]
        mesh = survey.Surface(sh.box(0, 0, 3, 1), faces)
        with self.assertRaisesRegex(ValueError, "approach"):
            mesh.check_path(np.array([[0, 0.5, 1], [3, 0.5, 1]]))
        mesh.check_path(
            np.array(
                [
                    [0, 0.5, 1],
                    [1, 0.5, 1],
                    [1, 0.5, 0.9],
                    [2, 0.5, 0.9],
                    [2, 0.5, 1],
                    [3, 0.5, 1],
                ]
            )
        )

    def test_equal_level_mesh_seam_is_not_a_double_length_path(self):
        mesh = survey.Surface(sh.box(0, 0, 2, 1), [flat(0, 0, 1), flat(1, 0, 1)])
        mesh.check_path(np.array([[1, 0, 1], [1, 1, 1]]))

    def test_bent_path_keeps_the_straight_a3_replacement_distance(self):
        mesh = survey.Surface(sh.box(0, 0, 1, 1), [flat(0, 0, 1)])
        metrics = mesh.check_path(np.array([[0, 0.5, 1], [0.5, 1, 1], [1, 0.5, 1]]))
        self.assertAlmostEqual(metrics["run_m"], 1)
        self.assertAlmostEqual(metrics["horizontal_m"], 2**0.5)
        self.assertAlmostEqual(metrics["length_m"], 2**0.5)

    def test_riser_cannot_be_split_to_hide_excess_height(self):
        mesh = survey.Surface(sh.box(0, 0, 2, 1), [flat(0, 0, 1), flat(1, 0, 1.3)])
        with self.assertRaisesRegex(ValueError, "riser"):
            mesh.check_path(
                np.array(
                    [
                        [0, 0.5, 1],
                        [1, 0.5, 1],
                        [1, 0.5, 1.15],
                        [1, 0.5, 1.3],
                        [2, 0.5, 1.3],
                    ]
                )
            )

    def test_incline_limit_uses_horizontal_run(self):
        mesh = survey.Surface(sh.box(0, 0, 1, 1), [flat(0, 0, 1)])
        with self.assertRaisesRegex(ValueError, "Steep"):
            mesh.check_path(np.array([[0, 0.5, 1], [1, 0.5, 1.0801]]))


class Platforms(unittest.TestCase):
    def setUp(self):
        self.mesh = survey.Surface(sh.box(0, 0, 2, 1), [flat(0, 0, 1), flat(1, 0, 3)])
        self.roof = sh.box(0.3, 0.3, 1.7, 0.7)
        self.door = sh.Point(0.3, 0.5)
        self.platforms = [
            dict(role="entry", level_m=1, geom=sh.box(0, 0, 1, 1)),
            dict(role="rear", level_m=3, geom=sh.box(1, 0, 2, 1)),
        ]
        self.breaks = [
            dict(geom=sh.LineString([(1, 0), (1, 1)]), entry_m=1, rear_m=3, wall_m=2)
        ]

    def check(self, revised=True):
        return survey.check_platforms(
            self.mesh, self.roof, self.door, 1, self.platforms, self.breaks, revised
        )

    def test_levels_cover_roof_and_apron(self):
        self.assertEqual(self.check(), 3)

    def test_single_platform_on_unchanged_plot(self):
        self.mesh = survey.Surface(sh.box(0, 0, 2, 1), [flat(0, 0, 1), flat(1, 0, 1)])
        self.platforms = [dict(role="entry", level_m=1, geom=sh.box(0, 0, 2, 1))]
        self.breaks = []
        self.assertIsNone(self.check(revised=False))
        with self.assertRaisesRegex(ValueError, "role"):
            self.check()

    def test_door_cannot_be_on_rear_platform(self):
        self.door = sh.Point(1.7, 0.5)
        with self.assertRaisesRegex(ValueError, "door"):
            self.check()

    def test_uncovered_apron_and_overlap(self):
        for offset in (-0.01, 0.01):
            with self.subTest(offset=offset):
                self.platforms[1]["geom"] = sh.box(1 + offset, 0, 2, 1)
                with self.assertRaisesRegex(ValueError, "coverage"):
                    self.check()

    def test_rear_level_must_match_surface(self):
        self.platforms[1]["level_m"] = 2.9
        with self.assertRaisesRegex(ValueError, "support"):
            self.check()

    def test_short_or_wrongly_labelled_break(self):
        self.breaks[0]["wall_m"] = 1.5
        with self.assertRaisesRegex(ValueError, "height"):
            self.check()
        self.breaks[0].update(wall_m=2, geom=sh.LineString([(1, 0), (1, 0.9)]))
        with self.assertRaisesRegex(ValueError, "boundary"):
            self.check()

    def test_retaining_segment_cannot_cross_the_break(self):
        # A long wall represented by just its midpoint misses a split.
        lines = [
            ([(0, 0), (1.5, 0)], 1),
            ([(1.5, 0), (2, 0)], 3),
            ([(2, 0), (2, 1)], 3),
            ([(2, 1), (1, 1)], 3),
            ([(1, 1), (0, 1)], 1),
            ([(0, 1), (0, 0)], 1),
        ]
        rows = [
            dict(geom=sh.LineString(xy), ground_m=0, finish_m=z, wall_m=z)
            for xy, z in lines
        ]
        with self.assertRaisesRegex(ValueError, "crosses"):
            survey.check_retaining(self.mesh, rows, lambda xy: np.zeros(len(xy)))


class Release(unittest.TestCase):
    def test_original_geometry_rejected_at_all_thirteen_sites(self):
        with self.assertRaises(ValueError) as failed:
            survey.audit(FIELD)
        message = str(failed.exception)
        self.assertEqual(message.count("external"), 13, message)
        self.assertIn("B-0115-103252", message)
        self.assertIn("4.8364", message)
        self.assertEqual(message.count("B-"), 13, message)


if __name__ == "__main__":
    unittest.main()
