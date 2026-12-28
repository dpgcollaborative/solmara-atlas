"""Check local surface flow without a GIS installation or data download."""

import json
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from surface_balance import simulate  # noqa: E402


class Surface(unittest.TestCase):
    def run_grid(self, z, rates, rough=0.04, **options):
        n = np.where(z == -9999, -9999, rough)
        depth, stats = simulate(z, n, rates, **options)
        json.dumps(stats, allow_nan=False)
        active = z != -9999
        np.testing.assert_array_equal(depth == -9999, ~active)
        self.assertTrue(np.all(depth[active] >= 0))
        area = options.get("cell", 25) ** 2
        duration = options.get("seconds", 1800)
        supplied = float(rates[active].sum(dtype=float)) * duration * area / 3.6e6
        stored = depth[active].sum() * area
        self.assertAlmostEqual(stats["input_m3"], supplied)
        self.assertAlmostEqual(stats["stored_m3"], stored)
        self.assertAlmostEqual(stats["steps"] * stats["dt_s"], duration)
        self.assertAlmostEqual(stats["outflow_m3"] + stored, supplied)
        self.assertAlmostEqual(stats["residual_m3"], 0)
        self.assertAlmostEqual(
            stats["tile_m3"] + stats["nodata_m3"], stats["outflow_m3"]
        )
        return depth, stats

    def test_dry_start_no_inflow(self):
        z = np.arange(25).reshape(5, 5)
        h, stats = self.run_grid(z, np.zeros_like(z), seconds=11, dt=4)
        self.assertEqual(stats["steps"], 3)
        np.testing.assert_array_equal(h, 0)
        self.assertEqual(stats["outflow_m3"], 0)

    def test_half_hour_inside_basin_below_rim_then_spilling(self):
        z = np.ones((5, 5))
        z[1:4, 1:4] = 0.975
        r = np.zeros_like(z)
        r[1:4, 1:4] = 40
        h, stats = self.run_grid(z, r)
        np.testing.assert_allclose(h, r / 2000, atol=1e-14)
        self.assertEqual(stats["outflow_m3"], 0)
        h, stats = self.run_grid(z, r * 2)
        self.assertGreater(stats["tile_m3"], 0)
        self.assertGreater(h[0, 2], 0)
        self.assertLess(h[2, 2], 0.04)
        np.testing.assert_allclose(h, np.rot90(h), atol=1e-14)

    def test_one_step_manning_flux_has_no_diagonal_or_uphill_transfer(self):
        z = np.full((5, 5), 10.0)
        z[2, 2] = 1.0
        z[2, 3] = 0.5
        rates = np.zeros_like(z)
        rates[2, 2] = 36000
        h, stats = self.run_grid(z, rates, seconds=1, cell=10)
        # A single second deposits 1 cm. Head above the lower neighbour
        # is 51 cm and only the top 1 cm is available at their shared face.
        flux = 0.01 ** (5 / 3) * np.sqrt(0.51 / 10) / 0.04
        self.assertAlmostEqual(h[2, 3], flux / 10)
        self.assertAlmostEqual(h[2, 2], 0.01 - flux / 10)
        self.assertEqual(np.count_nonzero(h), 2)
        self.assertEqual(stats["outflow_m3"], 0)

    def test_both_open_boundaries_and_roughness(self):
        z = np.full((5, 7), 3.0)
        z[2, 3] = -9999
        rates = np.where(z == -9999, -9999, 60.0)
        h, stats = self.run_grid(z, rates)
        self.assertGreater(stats["tile_m3"], 0)
        self.assertGreater(stats["nodata_m3"], 0)
        slower, other = self.run_grid(z, rates, rough=0.35)
        self.assertLess(other["outflow_m3"], stats["outflow_m3"])
        self.assertLess(h[0, 0], slower[0, 0])

    def test_outlet_face_count_and_bed_extension(self):
        z = np.array([[1.0, 0.5, -9999]])
        rates = np.array([[0, 36000, -9999]])
        h, stats = self.run_grid(z, rates, seconds=1, cell=10)
        # Two flat exterior faces and one sloping face into NoData. The
        # remaining face meets a dry 0.5 m step and passes no water.
        conveyance = 10 * 0.01 ** (5 / 3) / 0.04
        self.assertAlmostEqual(stats["tile_m3"], 2 * conveyance * np.sqrt(0.01 / 10))
        self.assertAlmostEqual(stats["nodata_m3"], conveyance * np.sqrt(0.51 / 10))
        self.assertEqual(h[0, 0], 0)

    def test_sharp_gradients_limited_from_a_common_state(self):
        z = np.zeros((5, 5))
        z[2, 2] = 500
        rates = np.zeros_like(z)
        rates[2, 2] = 3600
        h, stats = self.run_grid(z, rates, cell=1, seconds=60, dt=60)
        self.assertGreater(stats["limited_faces"], 0)
        self.assertEqual(stats["outflow_m3"], 0)
        np.testing.assert_allclose(h, np.rot90(h))
        self.assertGreater(h[2, 2], 0)
        self.assertGreater(h[2, 3], 0)

    def test_stepped_plane_half_timestep_and_reversed_flow(self):
        z = np.tile(np.linspace(4, 0, 21), (11, 1))
        rates = np.full_like(z, 40)
        rates[:, :4] = 80
        a, audit = self.run_grid(z, rates)
        b, repeat = self.run_grid(z[:, ::-1], rates[:, ::-1], dt=0.5)
        self.assertEqual(audit["steps"] * 2, repeat["steps"])
        self.assertLess(np.abs(a - b[:, ::-1]).sum() / b.sum(), 0.005)
        self.assertLess(a[5, 0], a[5, 3])

    def test_invalid_input_rejected(self):
        a = np.ones((3, 3))
        for bad in [a[0], a[:2], a * np.nan, a * -9999]:
            with self.assertRaises(ValueError):
                simulate(a, a, bad)
        for z, n, r in [(a, -a, a), (a, a * 0, a), (a, a, -a), (a * -9999,) * 3]:
            with self.assertRaises(ValueError):
                simulate(z, n, r)
        for opt in [dict(cell=0), dict(dt=-1), dict(seconds=float("inf"))]:
            with self.assertRaises(ValueError):
                simulate(a, a, a, **opt)


if __name__ == "__main__":
    unittest.main()
