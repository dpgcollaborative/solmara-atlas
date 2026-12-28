"""Reconstruct the coastal screen from the national grids and original points.

Run without arguments to build a temporary copy or pass the climate folder
containing coast/ to check an existing build.
"""

import csv
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

import numpy as np
from osgeo import gdal, ogr, osr
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import climate_coast as coast  # noqa: E402

NATIONAL = ROOT / "data/national"
DATABASE = ROOT / "data/current/solmara.gpkg"
LEVELS = (25, 50, 100, 200, 300)
gdal.UseExceptions()
ogr.UseExceptions()


class ConnectionTests(unittest.TestCase):
    def test_sill_controls_a_low_pocket_and_channel_is_a_path(self):
        z = np.full((5, 9), 4.0)
        z[:, 0] = -9999
        z[2, 1:] = [0.25, 0.5, 1, 0.2, 2, 3, 3.01, 0.01]
        water = np.where(z == -9999, -9999, 0)
        water[2, 2] = 1
        codes = coast.thresholds(z, water)
        np.testing.assert_array_equal(codes[2], [254, 1, 252, 3, 3, 4, 5, 0, 0])

    def test_no_seed_from_lake_or_interior_void_and_no_corner_leakage(self):
        z = np.full((7, 7), 5.0)
        z[:, 0] = z[2, 5] = -9999
        z[2, 1] = z[3, 2] = z[3, 5] = 0.1
        z[5, 1:4] = 0.2
        water = np.where(z == -9999, -9999, 0)
        water[5, 1] = 2
        codes = coast.thresholds(z, water)
        self.assertEqual(codes[2, 5], 255)
        self.assertEqual(codes[3, 5], 0)
        self.assertEqual(codes[5, 1], 253)
        self.assertEqual(codes[5, 2], 0)
        self.assertEqual(codes[3, 2], 0)
        diagonal = coast.thresholds(z, water, diagonal=True)
        self.assertEqual(diagonal[3, 2], 1)
        self.assertEqual(diagonal[3, 5], 0)

    def test_inconsistent_ocean_masks_rejected(self):
        with self.assertRaisesRegex(ValueError, "mask"):
            coast.thresholds(np.array([[-9999, 1]]), np.array([[0, 0]]))

    def test_out_of_domain_and_no_seed_are_errors(self):
        with self.assertRaisesRegex(ValueError, "ocean"):
            coast.thresholds(np.ones((4, 4)), np.zeros((4, 4)))
        with self.assertRaisesRegex(ValueError, "Invalid"):
            coast.thresholds(np.array([[-9999, np.nan]]), np.array([[-9999, 0]]))
        with self.assertRaisesRegex(ValueError, "Invalid"):
            coast.thresholds(np.array([[-9999, 1]]), np.array([[-9999, 3]]))


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def sample(db, layer, grid):
    """Use OSR and GDAL directly to locate points in a saved grid."""
    data = db.GetLayerByName(layer)
    target = grid.GetSpatialRef()
    target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    project = osr.CoordinateTransformation(data.GetSpatialRef(), target)
    inverse = gdal.InvGeoTransform(grid.GetGeoTransform())
    for r in data:
        x, y, _ = project.TransformPoint(*r.geometry().GetPoint_2D())
        col, row = gdal.ApplyGeoTransform(inverse, x, y)
        assert 0 <= row < grid.RasterYSize and 0 <= col < grid.RasterXSize
        yield r, int(row), int(col)


def verify(folder):
    directory = folder / "coast"
    summary = json.loads((directory / "summary.json").read_text())
    assert [s["level_cm"] for s in summary["levels"]] == list(LEVELS)
    grid = gdal.Open(str(directory / "threshold_100m.tif"))
    assert grid.RasterCount == 1
    assert grid.GetRasterBand(1).DataType == gdal.GDT_Byte
    assert grid.GetRasterBand(1).GetNoDataValue() == 255
    assert grid.GetRasterBand(1).GetMetadata() == {
        f"CLASS_{i}": label for i, label in summary["legend"].items()
    }
    assert len(grid.GetFileList()) == 1
    assert grid.GetSpatialRef().GetAuthorityCode(None) == "4326"
    with gdal.Open(str(NATIONAL / "elevation_100m.tif")) as dem:
        assert grid.GetGeoTransform() == dem.GetGeoTransform()
        z = dem.ReadAsArray()
    with gdal.Open(str(NATIONAL / "water_100m.tif")) as surface:
        water = surface.ReadAsArray()
    codes = grid.ReadAsArray()
    assert codes.shape == z.shape == (1441, 1441)
    assert set(np.unique(codes)) == {0, 1, 2, 3, 4, 5, 252, 253, 254}
    for k, kind in [(254, -9999), (253, 2), (252, 1)]:
        np.testing.assert_array_equal(codes == k, water == kind)

    cells = rows(directory / "home_cells.csv")
    assert len({(c["place_id"], c["row"], c["col"]) for c in cells}) == len(cells)
    assert sum(int(c["occupied_doors"]) for c in cells) == 251817
    assert sum(int(c["residents"]) for c in cells) == 1318200
    assert sum(int(c["households"]) for c in cells) == 313233
    with sqlite3.connect(
        f"file:{ROOT}/data/addresses/addresses.gpkg?mode=ro", uri=True
    ) as db:
        weights = dict(
            (bid, (place, people, homes))
            for bid, place, people, homes in db.execute(
                "SELECT building_id,place_id,residents,households FROM doors WHERE residents>0"
            )
        )
        assert len(weights) == 251817
    # Reconstruct the population grid using OGR centroids, OSR and GDAL.
    expected = {}
    with ogr.Open(str(ROOT / "data/addresses/addresses.gpkg")) as db:
        shapes = db.GetLayerByName("structures")
        target = grid.GetSpatialRef()
        target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        project = osr.CoordinateTransformation(shapes.GetSpatialRef(), target)
        for shape in shapes:
            if shape["id"] not in weights:
                continue
            key, n, h = weights.pop(shape["id"])
            x, y, _ = project.TransformPoint(*shape.geometry().Centroid().GetPoint_2D())
            j, i = gdal.ApplyGeoTransform(
                gdal.InvGeoTransform(grid.GetGeoTransform()), x, y
            )
            expected.setdefault((key, int(i), int(j)), np.zeros(3, dtype=int))[:] += [
                1,
                n,
                h,
            ]
    assert not weights
    for c in cells:
        i, j = int(c["row"]), int(c["col"])
        assert water[i, j] == 0 and codes[i, j] == int(c["threshold_code"])
        assert tuple(expected.pop((c["place_id"], i, j))) == tuple(
            int(c[f]) for f in ("occupied_doors", "residents", "households")
        )
    assert not expected
    places = rows(directory / "places.csv")
    for step, stats in enumerate(summary["levels"], 1):
        screened = [c for c in cells if 0 < int(c["threshold_code"]) <= step]
        assert stats["home_residents"] == sum(int(c["residents"]) for c in screened)
        assert stats["home_households"] == sum(int(c["households"]) for c in screened)
        assert stats["home_places"] == len({c["place_id"] for c in screened})
        assert stats["home_all_dry"] <= stats["home_residents"] <= stats["home_any_dry"]
        assert stats["home_diagonal"] >= stats["home_residents"]
    sites = rows(directory / "services.csv")
    assert len(places) == 415 * 5 and len(sites) == 70 * 5
    with sqlite3.connect(f"{DATABASE.as_uri()}?mode=ro", uri=True) as db:
        control = {
            p[0]: p[1:]
            for p in db.execute(
                "SELECT place_id, name, district_code, commune_code, residents, households FROM places"
            )
        }
        assert set(control) == {
            p[0] for p in db.execute("SELECT id FROM current_places")
        }
        elevations = dict(db.execute("SELECT place_id, elevation_m FROM places"))
        mapped = dict(db.execute("SELECT id, place_id FROM service_readiness"))

    with ogr.Open(str(DATABASE)) as db:
        homes = [
            (r["place_id"], r["residents"], r["households"], i, j)
            for r, i, j in sample(db, "residential_points", grid)
        ]
        services = {
            r["id"]: (r["settlementId"], r["name"], r["category"], i, j)
            for r, i, j in sample(db, "services", grid)
        }
        centres = {r["place_id"]: (i, j) for r, i, j in sample(db, "places", grid)}
    assert len(homes) == 16326 and len(services) == 70
    assert {k: v[0] for k, v in services.items()} == mapped
    # Compare like coordinates. Neither model supplies survey error estimates.
    differences = [
        abs(h - float(z[centres[p]]))
        for p, h in elevations.items()
        if min(h, z[centres[p]]) <= 3
    ]
    precision = summary["height_comparison"]
    assert precision["places"] == len(differences) == 50
    assert precision["median_abs_m"] == round(float(np.median(differences)), 2)
    assert precision["p95_abs_m"] == round(float(np.percentile(differences, 95)), 2)
    for step, stats in enumerate(summary["levels"], 1):
        cm = stats["level_cm"]
        # Connected-component labelling, independent of production propagation.
        eligible = (z <= cm / 100) & (water != 2)
        labels, _ = ndimage.label(eligible)
        wet = (labels == labels[0, 0]) & (water == 0)
        np.testing.assert_array_equal(wet, (codes > 0) & (codes <= step))
        assert stats["dry_cells"] == wet.sum()
        labels, _ = ndimage.label(eligible, np.ones((3, 3)))
        corner = (labels == labels[0, 0]) & (water == 0)
        assert stats["diagonal_dry_cells"] == corner.sum()
        assert np.all(corner[wet])
        assert stats["centre_height_disagreements"] == sum(
            (h <= cm / 100) != (z[centres[p]] <= cm / 100)
            for p, h in elevations.items()
        )
        selected = {r["place_id"]: r for r in places if int(r["level_cm"]) == cm}
        assert set(selected) == set(control) == set(centres)
        subset = {r["service_id"]: r for r in sites if int(r["level_cm"]) == cm}
        assert set(subset) == set(services)
        counts = {p: np.zeros(11, dtype=int) for p in control}
        for p, residents, households, i, j in homes:
            assert water[i, j] == 0
            area = np.s_[i - 1 : i + 2, j - 1 : j + 2]
            local = wet[area][water[area] == 0]
            counts[p][:7] += [
                1,
                wet[i, j],
                wet[i, j] * residents,
                wet[i, j] * households,
                local.all() * residents,
                local.any() * residents,
                corner[i, j] * residents,
            ]
        for key, (p, name, category, i, j) in services.items():
            assert water[i, j] == 0
            area = np.s_[i - 1 : i + 2, j - 1 : j + 2]
            local = wet[area][water[area] == 0]
            assert subset[key]["name"] == name
            assert subset[key]["category"] == category
            assert subset[key]["place_id"] == p
            assert int(subset[key]["screened"]) == wet[i, j]
            assert int(subset[key]["all_dry"]) == local.all()
            assert int(subset[key]["any_dry"]) == local.any()
            counts[p][7:] += [1, wet[i, j], local.all(), local.any()]
        fields = (
            "samples",
            "screened_samples",
            "screened_residents",
            "screened_households",
            "all_dry_residents",
            "any_dry_residents",
            "diagonal_residents",
            "services",
            "screened_services",
            "all_dry_services",
            "any_dry_services",
        )
        for key, record in selected.items():
            assert control[key] == (
                record["name"],
                record["district_code"],
                record["commune_code"],
                int(record["residents"]),
                int(record["households"]),
            )
            assert int(record["screened_centre"]) == wet[centres[key]]
            assert [int(record[k]) for k in fields] == counts[key].tolist()
        for field in fields:
            assert sum(int(r[field]) for r in selected.values()) == stats[field]
        assert stats["places"] == len(selected) == 415
        assert stats["screened_places"] == sum(c[1] > 0 for c in counts.values())
        assert stats["screened_centres"] == sum(wet[cell] for cell in centres.values())
        assert stats["residents"] == 1318200 and stats["households"] == 313233
        assert (
            stats["all_dry_residents"]
            <= stats["screened_residents"]
            <= stats["any_dry_residents"]
        )
        assert stats["screened_residents"] <= stats["diagonal_residents"]
    print(
        "Verified 5 coastal levels, 415 places, 16,326 residential origins and 70 mapped sites"
    )


if __name__ == "__main__":
    if not unittest.main(argv=[sys.argv[0]], exit=False).result.wasSuccessful():
        sys.exit(1)
    if len(sys.argv) > 1:
        verify(Path(sys.argv[1]))
    else:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            result = coast.build(folder)
            assert result == json.loads((folder / "coast/summary.json").read_text())
            verify(folder)
