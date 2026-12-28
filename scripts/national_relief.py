"""Pack the national DEM, two nested scenes and their reference points for offline inspection."""

import base64
import json
from pathlib import Path
import sys
import zlib

import numpy as np
from osgeo import gdal, ogr

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "miniature/vendor/three"


def pack(a, dtype):
    return base64.b64encode(zlib.compress(a.astype(dtype).tobytes(), 6)).decode("ascii")


def raster(folder, name, reference=None):
    with gdal.Open(str(folder / (name + ".tif"))) as ds:
        gt = ds.GetGeoTransform()
        if reference and reference != gt:
            raise ValueError(f"{name} must use the national grid")
        return ds.ReadAsArray(), gt


def local_water(db, z, gt, national_gt, water, flow):
    """Follow the same four substeps between shared channel centres as local_surface."""
    x0, y0 = map(
        int, gdal.ApplyGeoTransform(gdal.InvGeoTransform(national_gt), gt[0], gt[3])
    )
    out = gdal.GetDriverByName("MEM").Create("", *z.shape[::-1], 1, gdal.GDT_Byte)
    out.SetGeoTransform(gt)
    layer = db.GetLayerByName("lakes")
    out.SetSpatialRef(layer.GetSpatialRef())
    gdal.RasterizeLayer(out, [1], layer, burn_values=[2])
    mask = out.ReadAsArray()
    n = (len(z) - 1) // 4 + 1
    parent = water[y0 : y0 + n, x0 : x0 + n]
    dy = (0, 0, 1, 1, 1, 0, -1, -1, -1)
    dx = (0, 1, 1, 0, -1, -1, -1, 0, 1)
    for r, c in zip(*np.where(parent > 0)):
        direction = flow[y0 + r, x0 + c]
        if parent[r, c] == 2:
            # Only draw a line out of a lake at its national spillway.
            v, u = r + dy[direction], c + dx[direction]
            if not (0 <= v < n and 0 <= u < n and parent[v, u] == 1):
                continue
        for sub in range(1, 4):
            y, x = 4 * r + sub * dy[direction], 4 * c + sub * dx[direction]
            if not (0 <= y < len(z) and 0 <= x < len(z) and z[y, x] > 0):
                break
            if mask[y, x] != 2:
                mask[y, x] = 1
    mask[::4, ::4] = parent
    mask[z <= 0] = 0
    return mask, [x0, y0]


def points(db, gt, z):
    inv = gdal.InvGeoTransform(gt)
    anchors = {}
    for layer, key in [
        ("places", "place_id"),
        ("services", "id"),
        ("summits", "peak_id"),
        ("lakes", "lake_id"),
    ]:
        for f in db.GetLayerByName(layer):
            g = f.geometry()
            if layer == "lakes":
                g = g.PointOnSurface()
            u, v = gdal.ApplyGeoTransform(inv, *g.GetPoint_2D(0))
            if 0 <= u < len(z) and 0 <= v < len(z) and z[int(v), int(u)] > 0:
                name = (
                    f["name"]
                    if layer != "summits"
                    else {
                        "SUM-1": "Northern summit",
                        "SUM-2": "Central summit",
                        "SUM-3": "Southern summit",
                    }[f[key]]
                )
                rank = (
                    f["residents"]
                    if layer == "places"
                    else {"services": 0, "summits": 1_000_000, "lakes": 200_000}[layer]
                )
                anchors[f[key]] = dict(name=name, xy=[int(u), int(v)], rank=rank)
    return anchors


def build(folder):
    terrain, national_gt = raster(folder, "elevation_100m")
    water, _ = raster(folder, "water_100m", national_gt)
    water = np.maximum(0, water)
    flow, _ = raster(folder, "flow_direction_100m", national_gt)
    area, _ = raster(folder, "contributing_area_100m", national_gt)
    grids = {}
    with ogr.Open(str(folder / "national.gpkg")) as db:
        for name, focus in (
            ("national", "SUM-2"),
            ("marindi", "MK-001"),
            ("orvan", "ST-0904"),
        ):
            if name == "national":
                z, gt, mask = terrain, national_gt, water
                extra = dict(area=pack(np.rint(np.maximum(0, area) * 100), "<u4"))
            else:
                z, gt = raster(folder, name + "_25m")
                mask, offset = local_water(db, z, gt, national_gt, water, flow)
                extra = dict(offset=offset)
            anchors = points(db, gt, z)
            if focus not in anchors:
                raise ValueError(f"Missing terrain anchor {focus} in {name}")
            # Zero is offshore in all scenes. Retain the source float32
            # elevations, including very low positive coastal samples.
            heights = np.maximum(0, z)
            grids[name] = dict(
                gt=gt,
                size=len(z),
                step=100 if name == "national" else 25,
                height=pack(heights, "<f4"),
                water=pack(mask, "u1"),
                anchors=anchors,
                focus=focus,
                **extra,
            )
    payload = json.dumps(
        grids, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", r"\u003C")
    html = (ROOT / "scripts/national_relief.html").read_text(encoding="utf-8")
    bundle = html.replace(
        "%%THREE%%", (VENDOR / "three.min.js").read_text(encoding="utf-8")
    )
    bundle = bundle.replace(
        "%%LICENSE%%", (VENDOR / "LICENSE").read_text(encoding="utf-8")
    )
    (folder / "Relief.html").write_text(
        bundle.replace("%%GRIDS%%", payload), encoding="utf-8"
    )


if __name__ == "__main__":
    gdal.UseExceptions()
    ogr.UseExceptions()
    build(Path(sys.argv[1]))
