"""Measure the physical setting of each place in the national and A2 atlases."""

from contextlib import closing
import csv
from itertools import groupby
from operator import itemgetter
from pathlib import Path
import sqlite3

import numpy as np
from osgeo import gdal
from pyproj import Transformer
from scipy.ndimage import map_coordinates
import shapely as sh

from map_districts import PARENT, ROOT, register, shapes

UTM = Transformer.from_crs(4326, 32744, always_xy=True).transform
WGS = Transformer.from_crs(32744, 4326, always_xy=True).transform
SPANS = (10, 20, 30)


def levels(elevations, residents):
    """Return observed elevations at the 10th, 50th and 90th resident percentiles."""
    z = np.asarray(elevations, dtype=float)
    if not np.isfinite(z).all():
        raise ValueError("Missing occupied building elevation")
    order = np.argsort(z)
    cumulative = np.cumsum(np.asarray(residents)[order])
    ranks = np.searchsorted(10 * cumulative, cumulative[-1] * np.array([1, 5, 9]))
    return tuple(map(float, z[order[ranks]]))


def screen(grades):
    """Keep incomplete measurements separate from the sustained steep sites."""
    unknown = ~np.isfinite(grades).all(axis=1)
    return (grades > 25).all(axis=1) & ~unknown, unknown


def grid(name):
    path = ROOT / f"data/national/{name}_100m.tif"
    with gdal.ExceptionMgr(), gdal.Open(str(path)) as src:
        data = src.ReadAsArray().astype(float)
        data[data == src.GetRasterBand(1).GetNoDataValue()] = np.nan
        return data, gdal.InvGeoTransform(src.GetGeoTransform())


def indices(x, y, transform):
    lon, lat = WGS(x, y)
    return transform[3] + lat * transform[5], transform[0] + lon * transform[1]


def grades(centres, dem, transform):
    """Bilinear central differences at 10, 20 and 30 m half-spans in UTM."""
    span = np.asarray(SPANS)[:, None]
    x = sh.get_x(centres)[:, None, None] + span * [-1, 1, 0, 0]
    y = sh.get_y(centres)[:, None, None] + span * [0, 0, -1, 1]
    row, col = indices(x, y, transform)
    # Pixel centres carry heights. A missing neighbour invalidates interpolation.
    z = map_coordinates(dem, [row - 0.5, col - 0.5], order=1, cval=np.nan)
    change = np.hypot(z[:, :, 1] - z[:, :, 0], z[:, :, 3] - z[:, :, 2])
    return 100 * change / (2 * np.asarray(SPANS))


def distances(centres):
    with closing(sqlite3.connect(PARENT.as_uri() + "?mode=ro", uri=True)) as db:

        def projected(sql):
            return sh.transform(
                shapes(r[0] for r in db.execute(sql)), UTM, interleaved=False
            )

        coast = sh.get_exterior_ring(projected("SELECT geom FROM islands"))
        rivers = projected("SELECT geom FROM water_reaches WHERE kind='river'")
    return [
        sh.distance(centres, lines[sh.STRtree(lines).nearest(centres)])
        for lines in (coast, rivers)
    ]


def settings(review_path: Path | None = None) -> dict[str, dict]:
    """Summarise coast and channel distances, centre grade and occupied A2 homes.

    Distances and elevations are metres. Grade is percent. Review and unknown
    counts are residents. The optional CSV lists sustained steep sites only.
    """
    dem, transform = grid("elevation")
    slope, slope_transform = grid("slope")
    results = {}
    review_rows = []
    with register() as db:
        places = db.execute("SELECT id, residents, geom FROM localities ORDER BY id")
        keys, totals, blobs = zip(*places, strict=True)
        centres = shapes(blobs)
        sea, river = distances(centres)
        row, col = indices(sh.get_x(centres), sh.get_y(centres), slope_transform)
        degrees = slope[np.floor(row).astype(int), np.floor(col).astype(int)]
        if not np.isfinite(degrees).all():
            raise ValueError("Missing settlement slope")
        for key, coast, stream, grade in zip(
            keys, sea, river, 100 * np.tan(np.deg2rad(degrees)), strict=True
        ):
            results[key] = dict(
                sea_m=round(float(coast), 3),
                river_m=round(float(stream), 3),
                centre_grade_pct=round(float(grade), 4),
            )
        # A2 records the elevation at the footprint centre even for a shore door.
        homes = db.execute("""
            SELECT d.place_id, d.id, d.building_id, d.residents, d.elevation_m, s.geom
            FROM doors d JOIN structures s ON d.building_id=s.id
            WHERE d.residents>0 ORDER BY d.place_id, d.id
        """)
        groups = groupby(homes, itemgetter(0))
        for key, total, (place, rows) in zip(keys, totals, groups, strict=True):
            _, doors, buildings, weights, heights, blobs = zip(*rows, strict=True)
            if key != place or sum(weights) != total:
                raise ValueError(f"Unreconciled residential population at {key}")
            p10, p50, p90 = levels(heights, weights)
            values = grades(sh.centroid(shapes(blobs)), dem, transform)
            review, unknown = screen(values)
            people = np.asarray(weights)
            results[key].update(
                home_p10_m=p10,
                home_p50_m=p50,
                home_p90_m=p90,
                terrain_review_people=int(people[review].sum()),
                terrain_unknown_people=int(people[unknown].sum()),
            )
            for i in np.flatnonzero(review):
                review_rows.append(
                    (key, doors[i], buildings[i], weights[i], *values[i].round(4))
                )
    if review_path is not None:
        with review_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(
                ["place_id", "door_id", "building_id", "residents"]
                + [f"grade_{span}m_pct" for span in SPANS]
            )
            writer.writerows(review_rows)
    return results
