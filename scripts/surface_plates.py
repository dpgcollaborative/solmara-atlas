"""Co-registered local maps of the severe pulse, one image pixel per 25 m cell."""

import base64
import io

import numpy as np
from osgeo import gdal, ogr
from PIL import Image

from storm_runoff import ND, TO_UTM, aligned, percentile, read


def palette(*colours):
    return np.array([list(bytes.fromhex(c)) for c in colours], dtype="u1")


def shade(rgb, light):
    return np.clip(np.rint(rgb + light[..., None]), 0, 255).astype("u1")


def depth_rgb(depth, light):
    # Match the interpolated metre stops of the Surface water theme in QGIS.
    stops = [0, 0.005, 0.015, 0.03, 0.10, 0.30]
    ramp = palette("faf5df", "cce6df", "77c9c4", "339fae", "147fad", "213468")
    rgb = np.stack([np.interp(depth, stops, c) for c in ramp.T], axis=-1)
    return shade(rgb, light)


def simwe_rgb(ranks, light):
    bands = palette("f4eddd", "fad69d", "f3a567", "dc633c", "a63541", "59244b")
    return shade(bands[np.digitize(ranks, [50, 75, 90, 95, 99])], light)


def overlap_rgb(depth, ranks, light):
    if not np.array_equal(depth != ND, ranks != ND):
        raise ValueError("Mismatched surface masks")
    # Audit convention: mean rank for ties, strictly above the 99th percentile.
    storage = percentile(depth) > 99
    response = ranks > 99
    rgb = shade([229, 224, 214], light)
    blue, orange, plum = palette("006eb0", "df531e", "50134e")
    rgb[storage & ~response] = blue
    rgb[response & ~storage] = orange
    rgb[storage & response] = plum
    return rgb


def hillshade(path, reference):
    # Reproduce the storm calculation's reprojection. Neither model output is
    # resampled, even when the input terrain has an extra row at the margin.
    with gdal.Warp(
        "",
        str(path),
        format="MEM",
        dstSRS=reference[2],
        xRes=25,
        yRes=25,
        targetAlignedPixels=True,
        resampleAlg="bilinear",
        dstNodata=ND,
    ) as dem:
        z = dem.ReadAsArray()
        aligned((z, dem.GetGeoTransform(), dem.GetProjection()), reference)
        if np.any((reference[0] != ND) & (z <= 0)):
            raise ValueError("Missing terrain on active surface cells")
        with gdal.DEMProcessing(
            "",
            dem,
            "hillshade",
            format="MEM",
            multiDirectional=True,
            computeEdges=True,
            zFactor=2,
        ) as shade_grid:
            light = shade_grid.ReadAsArray().astype(float)
    return np.clip((light - 181) * 0.48, -74, 34)


def encode(rgb, active):
    image = Image.fromarray(np.dstack((rgb, active.astype("u1") * 255)))
    output = io.BytesIO()
    image.save(output, format="WEBP", lossless=True, exact=True)
    encoded = base64.b64encode(output.getvalue()).decode("ascii")
    return "data:image/webp;base64," + encoded


def plates(folder):
    national = folder.parent / "national"
    runoff = folder.parent / "studies/runoff"
    sites = {"marindi": "ST-0516", "orvan": "ST-0904"}
    with ogr.Open(str(national / "national.gpkg")) as db:
        centres = {
            f["place_id"]: TO_UTM(*f.geometry().GetPoint_2D(0))
            for f in db.GetLayerByName("places")
            if f["place_id"] in sites.values()
        }
    results = {}
    for site, place_id in sites.items():
        ref = read(runoff / f"{site}_severe_depth.tif")
        depth, gt, _ = ref
        ranks, _, _ = aligned(read(runoff / f"{site}_severe_simwe_pct.tif"), ref)
        light = hillshade(national / f"{site}_25m.tif", ref)
        active = depth != ND
        anchor = gdal.ApplyGeoTransform(gdal.InvGeoTransform(gt), *centres[place_id])
        x, y = anchor
        h, w = depth.shape
        if not (0 <= x < w and 0 <= y < h and active[int(y), int(x)]):
            raise ValueError(f"{site} centre outside pulse mask")
        results[site] = dict(
            anchor=anchor,
            width=w,
            height=h,
            cell_m=gt[1],
            depth=encode(depth_rgb(depth, light * 0.55), active),
            simwe=encode(simwe_rgb(ranks, light * 0.45), active),
            overlap=encode(overlap_rgb(depth, ranks, light), active),
        )
    return results
