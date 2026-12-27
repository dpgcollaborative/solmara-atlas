"""Verify fine-grid drainage independently against the 2026.5 source and the saved cells."""

import csv
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from osgeo import gdal, ogr
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/geography"
sys.path.insert(0, str(ROOT))
from scripts import national_terrain as model  # noqa: E402

gdal.UseExceptions()
ogr.UseExceptions()


class RoutingTests(unittest.TestCase):
    def test_fill_closed_hollow_without_moving_known_water(self):
        z = np.zeros((9, 9), dtype="f4")
        z[1:-1, 1:-1] = 90
        z[3:6, 3:6] = 1
        z[1:3, 5] = [3, 12]
        fixed = np.zeros_like(z, dtype=bool)
        fixed[1:3, 5] = True
        filled = model.flood(z, fixed)
        np.testing.assert_array_equal(filled[fixed], z[fixed])
        self.assertTrue(np.all(filled[3:6, 3:6] > 12))
        self.assertLess(float(filled[4, 4]), 12.1)

    def test_cycle_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "cycle"):
            model.accumulate(np.array([1, 2, 1, -1], dtype="i4"))

    def test_branches_add_once(self):
        cells, outlet = model.accumulate(np.array([2, 2, 3, -1], dtype="i4"))
        np.testing.assert_array_equal(cells[:3], [1, 1, 3])
        np.testing.assert_array_equal(outlet[:3], [3, 3, 3])


def read(path):
    ds = gdal.Open(str(path))
    assert ds.GetSpatialRef().GetAuthorityCode(None) == "4326"
    assert ds.GetRasterBand(1).GetNoDataValue() == -9999
    return ds.ReadAsArray(), ds.GetGeoTransform()


def pixels(gt, xy):
    x, y = np.asarray(xy).T
    return np.array([(y - gt[3]) / gt[5] - 0.5, (x - gt[0]) / gt[1] - 0.5])


def verify(directory):
    base, parent_gt = read(SOURCE / "elevation.tif")
    source = ogr.Open(str(SOURCE / "solmara.gpkg"), 0)
    report = json.loads((directory / "terrain.json").read_text())
    z, gt = read(directory / "elevation_100m.tif")
    assert z.shape == (1441, 1441)
    np.testing.assert_allclose([gt[1] * 4, gt[5] * 4], [parent_gt[1], parent_gt[5]])
    np.testing.assert_allclose(
        pixels(parent_gt, [gt[0] + gt[1] / 2, gt[3] + gt[5] / 2]), 0, atol=1e-8
    )
    valid = z != -9999
    assert valid.sum() == report["active_cells"] == 762_649
    assert np.all(z[valid] > 0) and z.max() == 3000
    anchors = valid[::4, ::4]
    assert anchors.sum() == 47_642
    np.testing.assert_array_equal(z[::4, ::4][anchors], base[anchors])
    for f in source.GetLayerByName("summits"):
        r, c = divmod(f["cell"], 361)
        assert z[r * 4, c * 4] == f["elevation_m"]
    # Fine surface must contain detail beyond linear subdivision.
    linear = ndimage.zoom(np.maximum(0, base), 1441 / 361, order=1)
    residual = (z - linear)[valid & (z > 400)]
    assert np.std(residual) > 2 and np.mean(np.abs(residual)) < 45

    def grid(name):
        filename = f"{name}_100m.tif"
        assert report["grids"][filename]
        values, transform = read(directory / filename)
        assert transform == gt
        np.testing.assert_array_equal(values != -9999, valid)
        return values.ravel()

    slope = grid("slope")
    assert (slope[valid.ravel()] >= 0).all() and 30 < slope.max() < 90
    flow = grid("flow_direction")
    area = grid("contributing_area")
    sea = grid("outlet")
    water = grid("water")
    k = np.flatnonzero(valid)
    assert np.isin(flow[k], np.arange(1, 9)).all()
    q = k + np.array([0, 1, 1442, 1441, 1440, -1, -1442, -1441, -1440])[flow[k]]
    assert np.all(z.flat[k] >= z.flat[q])
    assert np.all((z.flat[k] > z.flat[q]) | ((water[k] == 2) & (water[q] == 2)))
    assert np.all(np.isin(water[k], [0, 1, 2]))
    # A monotone profile alone can still leave a channel perched on a
    # valley wall. Compare both side banks with the next downstream bed.
    steps = np.array(model.offsets(z.shape[1]))
    channel = np.flatnonzero(water == 1)
    direction = flow[channel] - 1
    lower = z.flat[channel + steps[direction]]
    worst = np.zeros_like(lower)
    for sign in (-2, 2):
        bank = channel + steps[(direction + sign) % 8]
        worst = np.maximum(worst, np.where(water[bank] == 0, lower - z.flat[bank], 0))
    assert np.count_nonzero(worst > 5) == 0, "Channels still above lateral banks"
    assert worst.max() <= 5
    # Turyr hillside bend, formerly perched nearly 40 m above the west bank.
    assert z[233, 441] < z[233, 439] + 5
    for f in source.GetLayerByName("places"):
        r, c = pixels(gt, f.geometry().GetPoint_2D(0)).round().astype(int)
        assert water[r * 1441 + c] == 0, f["name"]
        assert slope[r * 1441 + c] < 10, f["name"]
        assert abs(z[r, c] - f["elevation_m"]) < 20, f["name"]
    # Flow can leave the network only at the ocean.
    assert np.all((water[k] == 0) | (water[q] != 0))
    interior = valid.flat[q]
    # Dry runoff cannot cut diagonally between two mapped channel cells.
    diagonals = interior & (water[k] == 0) & (water[q] == 0) & (flow[k] % 2 == 0)
    row_step = np.sign(q[diagonals] - k[diagonals]) * 1441
    assert not np.any(
        (water[k[diagonals] + row_step] > 0) & (water[q[diagonals] - row_step] > 0)
    )
    assert np.all(sea[k[~interior]] == q[~interior])
    assert np.all(sea[k[interior]] == sea[q[interior]])
    assert not valid.flat[sea[k]].any()
    # Strictly increasing area and a local mass balance also rule out flat cycles.
    incoming = np.bincount(q, weights=area[k], minlength=z.size)
    np.testing.assert_allclose(area[k], incoming[k] + 0.01, rtol=2e-7)
    assert np.all(area[k[interior]] < area[q[interior]])
    np.testing.assert_allclose(area[k[~interior]].sum(dtype=float), len(k) * 0.01)
    lake = water.reshape(z.shape) == 2
    labels, count = ndimage.label(lake, np.ones((3, 3)))
    assert count == 2
    actual = []
    for i in range(1, 3):
        at = labels == i
        assert np.ptp(z[at]) == 0
        actual.append(z[at][0])
        banks = ndimage.binary_dilation(at, np.ones((3, 3))) & (
            water.reshape(z.shape) == 0
        )
        assert np.all(z[banks] > actual[-1]), "Lake level overtops a dry bank"
        assert np.sum((labels.flat[k] == i) & (labels.flat[q] != i)) == 1
    levels = [np.float32(f["level_m"]) for f in source.GetLayerByName("lakes")]
    assert sorted(actual) == sorted(levels)
    # Check every interior segment at half-cell intervals, including crossings.
    distance = ndimage.distance_transform_edt(water.reshape(z.shape) == 0)
    for f in source.GetLayerByName("water_reaches"):
        if f["kind"] != "river":
            continue
        p = pixels(gt, f.geometry().GetPoints()).T
        samples = np.concatenate(
            [
                np.linspace(a, b, 1 + int(np.ceil(np.linalg.norm(a - b) * 2)))
                for a, b in zip(p, p[1:])
            ]
        )
        d = ndimage.map_coordinates(distance, samples.T, order=1)
        assert d.max() < 1.6, (f["reach_id"], d.max())
        row, col = np.rint(p[0]).astype(int)
        end_row, end_col = np.rint(p[-1]).astype(int)
        if not valid[end_row, end_col]:
            y, x = divmod(int(sea[row * 1441 + col]), 1441)
            assert np.hypot(y - end_row, x - end_col) <= 3, f["reach_id"]
        elif not lake[end_row, end_col]:
            assert sea[row * 1441 + col] == sea[end_row * 1441 + end_col], f["reach_id"]
    for name in ("crossings", "street_crossings"):
        for f in source.GetLayerByName(name):
            if f["kind"] == "causeway":
                continue
            r, c = pixels(gt, f.geometry().GetPoint_2D(0)).round().astype(int)
            assert water[r * 1441 + c] == 1, f["crossing_id"]
    for name in ("marindi", "orvan"):
        filename = f"{name}_25m.tif"
        assert report["grids"][filename]
        local, local_gt = read(directory / filename)
        assert min(local.shape) >= 401
        np.testing.assert_allclose([local_gt[1] * 4, local_gt[5] * 4], [gt[1], gt[5]])
        r, c = (
            pixels(gt, [local_gt[0] + local_gt[1] / 2, local_gt[3] + local_gt[5] / 2])
            .round()
            .astype(int)
        )
        nr, nc = local[::4, ::4].shape
        np.testing.assert_array_equal(local[::4, ::4], z[r : r + nr, c : c + nc])
        # At a lake outlet the first few samples can still be open water.
        # No inherited channel, including that spillway, can climb to the sea.
        water_window = water.reshape(z.shape)[r : r + nr, c : c + nc]
        rows, cols = np.where(water_window > 0)
        inside = (rows > 0) & (cols > 0) & (rows < nr - 1) & (cols < nc - 1)
        rows, cols = rows[inside], cols[inside]
        src = (r + rows) * z.shape[1] + c + cols
        dst = src + steps[flow[src] - 1]
        edges = (water[src] == 1) | (water[dst] != 2)
        rowstep, colstep = np.divmod(dst[edges], z.shape[1])
        rr = np.linspace(rows[edges] * 4, (rowstep - r) * 4, 5).astype(int)
        cc = np.linspace(cols[edges] * 4, (colstep - c) * 4, 5).astype(int)
        rise = np.diff(local[rr, cc], axis=0)
        assert np.all(rise <= 0), (name, "uphill water", float(rise.max()))
        pits = (
            (local == ndimage.minimum_filter(local, 3))
            & (local > 0)
            & ~np.isin(local, levels)
        )
        assert not pits[1:-1, 1:-1].any(), f"{name} has trapped drainage"
    audit_basins(directory, water.reshape(z.shape), sea.reshape(z.shape))
    print(
        f"Verified {len(k):,} routed cells, {anchors.sum():,} retained parent heights, "
        f"{np.unique(sea[k]).size:,} coastal receivers, both lakes and local surfaces."
    )


def audit_basins(directory, water, sea):
    basin, _ = read(SOURCE / "outlet.tif")
    cover, _ = read(SOURCE / "landcover.tif")
    with (directory / "basin_crosswalk.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    counts = {}
    shared = {}
    for row in rows:
        key = (
            int(row["outlet_100m"]),
            int(row["basin_id"][4:]) if row["basin_id"] else -9999,
        )
        assert key not in counts
        counts[key] = int(row["count"])
        if int(row["shared_dry_count"]):
            shared[key] = int(row["shared_dry_count"])
    dry = (water[::4, ::4] == 0) & (cover > 1)
    pairs, ct = np.unique(
        np.column_stack([sea[::4, ::4][dry], basin[dry]]), axis=0, return_counts=True
    )
    assert shared == dict(zip(map(tuple, pairs), ct))
    nearest = np.repeat(np.repeat(basin, 4, axis=0), 4, axis=1)[2:-1, 2:-1]
    active = sea >= 0
    pairs, ct = np.unique(
        np.column_stack([sea[active], nearest[active]]), axis=0, return_counts=True
    )
    assert counts == dict(zip(map(tuple, pairs), ct))
    assert sum(counts.values()) == active.sum()
    print(f"Checked {len(rows):,} basin pairs, {dry.sum():,} common dry centres.")


if __name__ == "__main__":
    result = unittest.main(argv=[sys.argv[0]], exit=False)
    if not result.result.wasSuccessful():
        raise SystemExit(1)
    if len(sys.argv) > 1:
        verify(Path(sys.argv[1]))
