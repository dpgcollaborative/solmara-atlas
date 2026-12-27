"""Closed 100 m display contours from Solmara's national terrain model."""

from pathlib import Path

import numpy as np
from osgeo import gdal, ogr
from pyproj import Transformer
from scipy import ndimage
import shapely as geo

ELEVATION = Path(__file__).resolve().parents[1] / "data/national/elevation_100m.tif"
UTM = Transformer.from_crs(4326, 32744, always_xy=True)


def rounded(line):
    """Round grid bends once and simplify the resulting line in metres."""
    xy = geo.get_coordinates(line)
    step = (xy[1:] - xy[:-1]) * 0.25
    corners = np.empty((2 * len(step) + 1, 2))
    corners[:-1:2] = xy[:-1] + step
    corners[1::2] = xy[1:] - step
    corners[-1] = corners[0]
    return geo.LineString(corners).simplify(1.5, preserve_topology=False)


def trace(values, affine):
    """Bilinearly interpolate between WGS84 samples, then work in UTM 44S."""
    # Long chords through saddle cells can miss the contour by over 15 m.
    # Bisect each interval, keeping original centres at every other sample.
    west, dx, _, north, _, dy = affine
    scale = 2 - 1 / np.array(values.shape)
    fine = ndimage.zoom(values, scale, order=1, output=np.float32)
    raster = gdal.GetDriverByName("MEM").Create(
        "", *fine.shape[::-1], 1, gdal.GDT_Float32
    )
    raster.SetGeoTransform((west + dx / 4, dx / 2, 0, north + dy / 4, 0, dy / 2))
    band = raster.GetRasterBand(1)
    band.WriteArray(fine)
    memory = ogr.GetDriverByName("MEM").CreateDataSource("")
    layer = memory.CreateLayer("contours", geom_type=ogr.wkbLineString)
    layer.CreateField(ogr.FieldDefn("height_m", ogr.OFTReal))
    gdal.ContourGenerate(band, 100, 0, [], False, 0, layer, -1, 0)
    lines = []
    omitted = 0
    for feature in layer:
        height = int(feature["height_m"])
        if height <= 0:
            continue
        path = geo.from_wkb(bytes(feature.geometry().ExportToWkb()))
        line = geo.transform(path, UTM.transform, interleaved=False)
        if not line.is_closed:
            raise ValueError(f"Open contour at {height} m")
        # A spot summit exactly on a level can generate a microscopic ring.
        # Omit loops enclosing less than a single nominal terrain cell.
        if geo.Polygon(line).area < 10_000:
            omitted += 1
            continue
        lines.append((height, rounded(line)))
    paths = [line for _, line in lines]
    if paths and (
        not geo.is_ring(paths).all() or not geo.is_simple(geo.multilinestrings(paths))
    ):
        raise ValueError("Crossing or degenerate display contours")
    return lines, {
        "contours": len(lines),
        "index_contours": sum(h % 500 == 0 for h, _ in lines),
        "vertices": sum(len(g.coords) for g in paths),
        "subcell_loops_omitted": omitted,
    }


def refine(package: Path):
    """Return (height_m, EPSG:32744 LineString) pairs and counts for the map."""
    grid = gdal.Open(str(ELEVATION))
    # The complete archipelago has a sea margin. Set ocean to sea level
    # rather than interpolating the -9999 sentinel across coastal cells.
    lines, stats = trace(np.maximum(0, grid.ReadAsArray()), grid.GetGeoTransform())
    model = ogr.Open(str(package))

    def polygons(layer):
        area = geo.union_all(
            [
                geo.from_wkb(bytes(f.geometry().ExportToWkb()))
                for f in model.GetLayerByName(layer)
            ]
        )
        return geo.transform(area, UTM.transform, interleaved=False)

    land = polygons("islands") - polygons("lakes")
    geo.prepare(land)
    if not geo.contains(land, [line for _, line in lines]).all():
        raise ValueError("Contour leaves dry land")
    return lines, stats
