"""Check event losses, conservation and independently computed GRASS results."""

import csv
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from osgeo import gdal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import storm_runoff as storms  # noqa: E402

gdal.UseExceptions()


class Storm(unittest.TestCase):
    def test_threshold_responds_to_roughness_and_grade_floor(self):
        r = dict(bank_m=1.0, bed_m=2.0, slope=0.001, manning=0.045)
        r["runoff_m3"] = float(storms.section(1, 2.5, 0.001, 0.045)) * 86400 * 1.01
        self.assertTrue(storms.exceeds(r, 1, 0.001))
        self.assertFalse(storms.exceeds(r, 0.9, 0.001))
        self.assertTrue(storms.exceeds(r, 1.1, 0.001))
        self.assertFalse(storms.exceeds(r, 1, 0.002))

    def test_direction_mask_and_grid_must_match(self):
        a = np.array([1.0, 2.0, -9999])
        self.assertEqual(
            storms.exit_cells(a, np.array([1, -3, -9999])).tolist(),
            [False, True, False],
        )
        for bad in (
            [1, -9999, -9999],
            [1, 1, -9999],
            [2, -9, -9999],
            [np.nan, -3, -9999],
        ):
            with self.assertRaisesRegex(ValueError, "direction"):
                storms.exit_cells(a, np.array(bad))
        t = (295825.0, 25.0, 0.0, 8863250.0, 0.0, -25.0)
        a = np.ones((2, 2))
        ref = (a, t, "")
        with self.assertRaisesRegex(ValueError, "alignment"):
            storms.aligned((a, (*t[:3], t[3] + 25, *t[4:]), ""), ref)
        storms.aligned(ref, ref)

    def test_grass_coastal_collar_is_not_inland_runoff(self):
        z = np.array([[storms.ND, storms.ND, storms.ND], [storms.ND, 2.0, storms.ND]])
        a = np.array([[0, 0.000001, 0], [0, 0.000001, 0]])
        d = np.array([[0, -2, 0], [0, 2, 0]])
        volumes, exit_mask = storms.ocean_cells(z, a, d)
        self.assertEqual(volumes[0, 1], 1.0)
        self.assertEqual(int(exit_mask.sum()), 1)
        self.assertTrue(exit_mask[0, 1])
        d[1, 1] = -2
        with self.assertRaisesRegex(ValueError, "inland"):
            storms.ocean_cells(z, a, d)

    def test_percentiles_exclude_sea_and_compare_hotspots(self):
        z = np.arange(100, dtype=float).reshape((10, 10))
        z[0, 0] = storms.ND
        p = storms.percentile(z)
        self.assertEqual(p[0, 0], storms.ND)
        self.assertEqual(p[-1, -1], 100)
        self.assertAlmostEqual(storms.top_overlap(p, p), 1)
        other = p.copy()
        other[-1, :] = p[-1, ::-1]
        self.assertAlmostEqual(storms.top_overlap(p, other), 0)

    def test_grid_weights_by_latitude(self):
        # Independent check against an approximately 110-m meridional step.
        a = storms.row_areas((79, 0.001, 0, -10, 0, -0.001), 1200)
        self.assertEqual(a.shape, (1200, 1))
        self.assertGreater(a[0, 0], a[-1, 0])
        self.assertTrue(np.all((a > 12050) & (a < 12150)))

    def test_signed_lattice_and_surface_comparison(self):
        a = np.array([[0, 0.001, 0.1], [0.12, 0.09, storms.ND]])
        b = np.array([[0.09, 0.11, 0.13], [0.12, 0, storms.ND]])
        stats = storms.compare_surface(a, b)
        self.assertEqual(stats["cells"], 5)
        self.assertEqual(stats["both_ge_10cm"], 2)
        self.assertEqual(stats["either_ge_10cm"], 3)
        self.assertEqual(stats["severe_ge_10cm"], 2)
        self.assertAlmostEqual(stats["severe_m3"], 0.311 * 625, places=2)
        for invalid in [np.nan, -1, storms.ND]:
            broken = b.copy()
            broken[0, 0] = invalid
            with self.assertRaisesRegex(ValueError, "surface"):
                storms.compare_surface(a, broken)

    def test_mouths_have_one_owner_only_within_buffer(self):
        x = np.array([4, 101, 120, 5000])
        y = x * 0.0
        area = np.array([3, 5, 7, 11])
        volumes = storms.group_exits(x, y, [[0, 0], [100, 0]], area, 150)
        np.testing.assert_equal(volumes, [3, 12])

    def test_section(self):
        # A trapezoid with unit side slopes and 2 m base has a 3 m²
        # section at 1 m stage. Its wetted perimeter is 2 + 2 sqrt(2).
        q = storms.section(1, 2, 0.01, 0.04)
        self.assertAlmostEqual(
            q, 3 * (3 / (2 + 2 * np.sqrt(2))) ** (2 / 3) * 0.1 / 0.04
        )
        self.assertAlmostEqual(storms.stage(q, 2, 0.01, 0.04), 1, places=5)
        self.assertGreater(storms.stage(q, 2, 0.01, 0.07), 1)
        self.assertEqual(storms.stage(0, 2, 0.01, 0.04), 0)

    def test_loss_threshold_and_urban_response(self):
        q = storms.runoff(
            np.array([0, 5, 20, 20, 30, 30]), np.array([0, 10, 20, 0, 10, 5])
        )
        np.testing.assert_allclose(q, [0, 0, 0, 20, 400 / 70, 625 / 50])
        self.assertGreater(storms.runoff(60, 4), storms.runoff(60, 22))

    def test_precipitation_gradient(self):
        y, x = np.indices((321, 321))
        z = 1500 * np.exp(-((x - 160) ** 2 + (y - 160) ** 2) / (110**2))
        w = storms.exposure(z)
        self.assertGreater(w[225, 225], w[95, 95])
        self.assertGreater(w[160, 160], w[-2, -2])
        self.assertTrue(np.all((w > 0.4) & (w < 3.0)))

    def test_flow_paths_and_no_double_count(self):
        area = np.array([1.0, 3.0, 1.0, 4.0, 0.0])
        dest = np.array([1, 3, 1, 4, -1])
        q = np.array([1.0, 4.0, 8.0, 12.0, 0.0])
        np.testing.assert_allclose(storms.route(q, area, dest), [1, 13, 8, 25, 25])
        dest[1] = 0
        with self.assertRaisesRegex(ValueError, "receiver"):
            storms.route(q, area, dest)


def read(folder, name):
    with gdal.Open(str(folder / (name + ".tif"))) as ds:
        a = ds.ReadAsArray()
        return a[a != ds.GetRasterBand(1).GetNoDataValue()]


def verify(folder):
    report = json.loads((folder / "audit.json").read_text())
    assert report["grass_version"].startswith("8.")
    assert report["active_cells"] == 762649
    rows = list(csv.DictReader((folder / "places.csv").read_text().splitlines()))
    assert len({(r["place_id"], r["scenario"]) for r in rows}) == len(rows) == 415 * 3
    for case in ("rainy", "cyclone", "drained"):
        rain = read(folder, case + "_mm")
        excess = read(folder, case + "_excess_mm")
        assert (
            rain.size == excess.size == 762649
            and np.all(excess <= rain)
            and np.min(excess) >= 0
        )
        stats = report["events"][case]
        assert (
            abs(np.sum(excess, dtype=float) * 10 - stats["outflow_m3"])
            < stats["outflow_m3"] * 1e-6
        )
    assert np.all(
        read(folder, "cyclone_excess_mm") >= read(folder, "drained_excess_mm")
    )
    assert np.all(read(folder, "drained_excess_mm") >= read(folder, "rainy_excess_mm"))
    assert np.array_equal(read(folder, "cyclone_mm"), read(folder, "drained_mm"))
    for stem in ("sfd", "mfd", "mfd_conditioned"):
        a = read(folder, stem + "_km2")
        assert np.all(np.isfinite(a)) and a.min() > 0 and a.size > 740000
    a = report["sensitivity"]
    assert len(a["default"]["combined"]) == 7 and len(a["default"]["expanded"]) == 16
    for case in ("combined", "expanded"):
        assert (
            set(a["smoother"][case]) < set(a["default"][case]) < set(a["rougher"][case])
        )
        assert set(a["steeper_floor"][case]) < set(a["default"][case])
    major = list(csv.DictReader((folder / "estuaries.csv").read_text().splitlines()))
    assert len(major) == 13
    buffers = list(
        csv.DictReader((folder / "mouth_sensitivity.csv").read_text().splitlines())
    )
    assert len(buffers) == 13 * 5
    assert all(
        r["national_km2"]
        == next(m["national_km2"] for m in major if m["river_id"] == r["river_id"])
        for r in buffers
        if r["radius_m"] == "700"
    )
    belan = {
        int(r["radius_m"]): float(r["sfd_km2"]) for r in buffers if r["name"] == "Belan"
    }
    assert belan[700] < 15 and belan[2000] > 42
    for series in ("sfd_km2", "mfd_km2", "mfd_conditioned_km2", "flow_conditioned_m3"):
        assert all(float(r[series]) > 0 for r in major)
    flow = read(folder, "flow_conditioned_m3")
    assert np.all(np.isfinite(flow)) and np.min(flow) > 0 and flow.size > 740000
    for diagnostic in report["routing"].values():
        assert diagnostic["outlets"] > 0 and diagnostic["exits"] > 0
        assert abs(diagnostic["total"] - diagnostic["exits"]) < 0.02
    assert all(float(r["national_km2"]) > 0 for r in major)
    crossings = list(
        csv.DictReader((folder / "crossings.csv").read_text().splitlines())
    )
    assert (
        len({(r["crossing_id"], r["scenario"]) for r in crossings})
        == len(crossings)
        == 513
    )
    for r in crossings:
        lo, stage, hi, bank = map(
            float, (r["lower_m"], r["stage_m"], r["upper_m"], r["bank_m"])
        )
        assert 0 <= lo <= stage <= hi and bank > 0 and float(r["offset_m"]) < 101
        if r["flag"] == "all":
            assert lo >= bank
    for site in ("orvan", "marindi"):
        x, y, z = [
            read(folder, site + "_" + f + "_depth")
            for f in ("light", "severe", "refined")
        ]
        assert 200000 < len(x) == len(y) == len(z)
        assert np.all(np.isfinite([x, y, z])) and min(x.min(), y.min(), z.min()) >= 0
        assert y.sum(dtype=float) > x.sum(dtype=float)
        assert abs(float(z.mean() / y.mean()) - 1) < 0.1
        for f in ("light", "severe", "replicate"):
            ranks = read(folder, site + "_" + f + "_simwe_pct")
            assert ranks.size == y.size and ranks.min() > 0 and ranks.max() <= 100
        assert report["pulse"][site]["walker_top_jaccard"] > 0.7
        for f in ("light", "severe", "refined"):
            budget = report["pulse"][site]["balance"][f]
            assert (
                abs(budget["stored_m3"] + budget["outflow_m3"] - budget["input_m3"])
                < 0.05
            )
            v = read(folder, site + "_" + f + "_depth").sum(dtype=float) * 625
            assert np.isclose(v, budget["stored_m3"], rtol=1e-6)
        for f in ("light", "severe"):
            assert (
                0
                < report["pulse"][site][f + "_m3"]
                <= report["pulse"][site][f + "_input_m3"]
            )
        assert report["pulse"][site]["both_ge_10cm"] == np.count_nonzero(
            (y >= 0.1) & (z >= 0.1)
        )
    print(
        "Verified three storms, 415 places, two GRASS routing methods, 171 crossings, six GRASS and six balanced local runs, and 13 named estuaries."
    )


if __name__ == "__main__":
    out = (
        Path(sys.argv.pop(1))
        if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
        else None
    )
    tests = unittest.main(exit=False)
    if not tests.result.wasSuccessful():
        sys.exit(1)
    if out:
        verify(out)
