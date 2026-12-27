"""Read back the offline viewer and compare the display data to the saved terrain."""

import base64
import json
from pathlib import Path
import re
import sys
import zlib

import numpy as np
from osgeo import gdal, ogr

gdal.UseExceptions()
ogr.UseExceptions()


def unpack(encoded, dtype, size):
    data = zlib.decompress(base64.b64decode(encoded, validate=True))
    return np.frombuffer(data, dtype=dtype).reshape(size, size)


def verify(directory):
    file = directory / "Relief.html"
    html = file.read_text(encoding="utf-8")
    assert file.stat().st_size < 10_000_000
    assert not re.search(r"<(?:script|link)\b[^>]*\b(?:src|href)=", html, re.I)
    assert "Three.js r174" in html and "Permission is hereby granted" in html
    payload = re.search(
        r'<script id="grids" type="application/json">(.*?)</script>', html
    )
    data = json.loads(payload[1])
    assert set(data) == {"national", "marindi", "orvan"}
    with ogr.Open(str(directory / "national.gpkg")) as db:
        source_points = {}
        for layer, key in [
            ("places", "place_id"),
            ("services", "id"),
            ("summits", "peak_id"),
        ]:
            for f in db.GetLayerByName(layer):
                source_points[f[key]] = f.geometry().GetPoint_2D(0)
    for name, anchor, size, spacing in [
        ("national", "SUM-2", 1441, 100),
        ("marindi", "MK-001", 481, 25),
        ("orvan", "ST-0904", 481, 25),
    ]:
        tile = data[name]
        assert tile["size"] == size and tile["step"] == spacing
        source = "elevation_100m" if spacing == 100 else name + "_25m"
        with gdal.Open(str(directory / (source + ".tif"))) as ds:
            z = ds.ReadAsArray()
            gt = ds.GetGeoTransform()
        np.testing.assert_array_equal(tile["gt"], gt)
        heights = unpack(tile["height"], "<f4", size)
        active = z > 0
        np.testing.assert_array_equal(heights > 0, active)
        np.testing.assert_array_equal(heights[active], z[active])
        assert tile["focus"] == anchor and anchor in tile["anchors"]
        for key, point in tile["anchors"].items():
            x, y = point["xy"]
            assert heights[y, x] > 0
            if key in source_points:
                u, v = gdal.ApplyGeoTransform(
                    gdal.InvGeoTransform(gt), *source_points[key]
                )
                assert (x, y) == (int(u), int(v))
        water = unpack(tile["water"], "u1", size)
        assert np.all(water[~active] == 0) and np.any(water == 1)
        if spacing == 100:
            assert len(set(source_points) - set(tile["anchors"])) == 0
            with gdal.Open(str(directory / "water_100m.tif")) as ds:
                np.testing.assert_array_equal(water, np.maximum(ds.ReadAsArray(), 0))
            area = unpack(tile["area"], "<u4", size) / 100
            with gdal.Open(str(directory / "contributing_area_100m.tif")) as ds:
                np.testing.assert_allclose(
                    area, np.maximum(ds.ReadAsArray(), 0), atol=0.0001
                )
            national_gt, national_water = gt, water
        else:
            assert "area" not in tile
            c, r = gdal.ApplyGeoTransform(
                gdal.InvGeoTransform(national_gt), gt[0], gt[3]
            )
            assert tile["offset"] == [int(c), int(r)]
            parent = national_water[int(r) : int(r) + 121, int(c) : int(c) + 121]
            np.testing.assert_array_equal(water[::4, ::4], parent)
            # Check every substep of each national channel, including the
            # first reach leaving a lake through a narrow modelled bank.
            with gdal.Open(str(directory / "flow_direction_100m.tif")) as ds:
                flow = ds.ReadAsArray(int(c), int(r), 121, 121)
            y, x = np.where(parent > 0)
            angle = (flow[y, x] - 1) * np.pi / 4
            dy, dx = (
                np.rint(np.sin(angle)).astype(int),
                np.rint(np.cos(angle)).astype(int),
            )
            inside = (0 <= x + dx) & (x + dx <= 120) & (0 <= y + dy) & (y + dy <= 120)
            y, x, dy, dx = (a[inside] for a in (y, x, dy, dx))
            channel = (parent[y, x] == 1) | (parent[y + dy, x + dx] == 1)
            for sub in range(1, 4):
                w = water[4 * y + sub * dy, 4 * x + sub * dx]
                assert np.all(w[channel & (parent[y + dy, x + dx] > 0)] > 0)
    print(
        f"Verified all three terrain grids, anchor cells, water and upstream area in {file.stat().st_size:,} bytes"
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
