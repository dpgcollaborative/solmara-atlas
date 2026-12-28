"""Generate small synthetic ground models for walking scenarios in the G2 atlas.

Build with mobility_terrain.py FOLDER. Terrain(FOLDER, place_id).at(x,y)
accepts broadcastable UTM 44S coordinates in metres. Stair treads, bridges,
decks and occupied floors are separate from this continuous ground model.
"""

from contextlib import closing
import csv
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

import numpy as np
from osgeo import gdal, osr
from pyproj import Transformer
from scipy import ndimage as nd
import shapely as sh

from map_districts import shapes

ROOT = Path(__file__).resolve().parents[1]
G2 = ROOT / "data/reference"
SEAL = "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b"
NATIONAL = G2 / "solmara.gpkg"
ADDRESS = G2 / "addresses/addresses.gpkg"
DEM = G2 / "basemaps/elevation_100m.tif"
TILES = {
    "ST-0904": ROOT / "data/national/orvan_25m.tif",
    "ST-0516": ROOT / "data/national/marindi_25m.tif",
}
TILE_HASH = {
    "ST-0904": "d5f190725890007fb74d8ffb73f9abcb4a50d5000d1b3b711f02b6f1ac0ac225",
    "ST-0516": "ea2811752e7584e75f43d90a0c308154f00e86cc5fcbabbaa6e7a46f17bf0056",
}
# Lane station, total height change over the bank and typical garden bench interval.
BANKS = {
    "ST-0904": ("ST-0904-G00045", 13, 0.80, 0.90),
    "ST-0905": ("ST-0905-G00051", 25, 0.95, 1.15),
    "LC-040305-05": ("LC-040305-05-G00001", 25, 0.60, 0.65),
}
STOPS = {"ST-0516": "MK-001", "ST-0649": "HF-001", "ST-0739": "PT-0739"}
STEP = 2
HALF = 500
NODATA = -9999
PROJECT = Transformer.from_crs(4326, 32744, always_xy=True)
INVERSE = Transformer.from_crs(32744, 4326, always_xy=True)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path, query, args=()):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return shapes(row[0] for row in db.execute(query, args))


@lru_cache
def projected(table):
    return sh.transform(
        read(NATIONAL, f"SELECT geom FROM {table} ORDER BY rowid"),
        PROJECT.transform,
        interleaved=False,
    )


@lru_cache
def land():
    geom = sh.union_all(projected("islands"))
    sh.prepare(geom)
    return geom


def smooth(s):
    u = np.clip(s, 0, 1)
    return u * u * (3 - 2 * u)


class Grid:
    """Normalise coastal stencils by their land weight. Never extend into sea."""

    def __init__(self, path):
        with gdal.ExceptionMgr(), gdal.Open(str(path)) as src:
            self.x, self.dx, _, self.y, _, self.dy = src.GetGeoTransform()
            data = src.ReadAsArray().astype(float)
            self.valid = (data != src.GetRasterBand(1).GetNoDataValue()).astype(float)
            self.z = data * self.valid

    def sample(self, x, y):
        indices = [(y - self.y) / self.dy - 0.5, (x - self.x) / self.dx - 0.5]
        weight = nd.map_coordinates(self.valid, indices, order=1)
        z = nd.map_coordinates(self.z, indices, order=1)
        z[weight <= 0] = np.nan
        return z / np.where(weight > 0, weight, 1)

    def margin(self, x, y):
        """Signed inset from the outer sample centres in pixel spacings."""
        col = (x - self.x) / self.dx - 0.5
        row = (y - self.y) / self.dy - 0.5
        height, width = self.z.shape
        return np.minimum.reduce([col, row, width - 1 - col, height - 1 - row])


@lru_cache
def base(path):
    return Grid(path)


def parent(key, x, y):
    u, v = INVERSE.transform(x, y)
    grid = base(TILES.get(key, DEM))
    z = grid.sample(u, v)
    if key in TILES:
        # The nested tile and the national surface agree at shared nodes.
        # Between nodes they can differ by metres even on the last row.
        blend = smooth(grid.margin(u, v) / 8)
        edge = (blend < 1) | np.isnan(z)
        if edge.any():
            coarse = base(DEM).sample(u[edge], v[edge])
            fine = z[edge]
            weight = np.where(np.isnan(fine), 0, blend[edge])
            z[edge] = np.where(
                np.isfinite(coarse),
                coarse + weight * (np.where(np.isfinite(fine), fine, coarse) - coarse),
                fine,
            )
    return np.where(sh.intersects_xy(land(), x, y), z, np.nan)


class Terrain:
    def __init__(self, folder, key):
        if key not in BANKS and key not in STOPS:
            raise ValueError(f"No pilot terrain for {key}")
        self.key = key
        self.local = Grid(Path(folder) / "terrain" / f"{key}.tif")

    def at(self, x, y):
        x, y = np.broadcast_arrays(
            np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        )
        size = x.shape
        x, y = x.ravel(), y.ravel()
        z = parent(self.key, x, y)
        margin = self.local.margin(x, y)
        inside = (margin > 0) & np.isfinite(z)
        if inside.any():
            local = self.local.sample(x[inside], y[inside])
            local = np.where(np.isfinite(local), local, z[inside])
            z[inside] += (local - z[inside]) * smooth(margin[inside])
        return z.reshape(size) if size else z.item()


def focus(key):
    if key in STOPS:
        (point,) = read(
            NATIONAL, "SELECT geom FROM net_stops WHERE id=?", (STOPS[key],)
        )
        return sh.transform(point, PROJECT.transform, interleaved=False), None
    lane, station, rise, interval = BANKS[key]
    (line,) = read(
        ADDRESS,
        "SELECT geom FROM lanes WHERE id=? AND place_id=? AND kind='path'",
        (lane, key),
    )
    point = line.interpolate(station)
    axis = np.diff(
        sh.get_coordinates([line.interpolate(station + d) for d in (-2, 2)]), axis=0
    )[0]
    axis /= np.linalg.norm(axis)
    return point, dict(
        lane=lane,
        station_m=station,
        uphill=axis.tolist(),
        rise_m=rise,
        interval_m=interval,
    )


def nearby(table, box):
    a, b, c, d = box.bounds
    return read(
        ADDRESS,
        f"""SELECT geom FROM {table} WHERE fid IN
        (SELECT id FROM rtree_{table}_geom WHERE minx<=? AND maxx>=? AND miny<=? AND maxy>=?)
        ORDER BY fid""",
        (c, a, d, b),
    )


def mask(items, x, y, radius):
    if not len(items):
        return np.zeros(x.shape, dtype=bool)
    geom = sh.union_all(sh.buffer(items, radius, quad_segs=3))
    sh.prepare(geom)
    return sh.intersects_xy(geom, x, y)


def controls(point, x, y):
    area = point.buffer(HALF + 40).envelope
    roofs = nearby("structures", area)
    protected = mask(roofs, x, y, 2)
    for table in ("water_reaches", "lakes"):
        water = projected(table)
        protected |= mask(water[sh.intersects(water, area)], x, y, 8)
    protected |= mask(read(NATIONAL, "SELECT geom FROM market_perimeter"), x, y, 3)
    # S1's engineered sites require a separate surface if a pilot ever moves.
    with (G2 / "terraces/terraces.csv").open() as f:
        for site in csv.DictReader(f):
            p = sh.Point(
                *PROJECT.transform(float(site["longitude"]), float(site["latitude"]))
            )
            if area.intersects(p):
                raise ValueError(f"Pilot intersects an S1 site: {site['building_id']}")
    return roofs, protected


def garden(dem, dx, dy, bank, weight):
    # Small cultivation benches follow contours. Limit their extent to the
    # neighbourhood. At the lane a short retaining bank replaces the bench.
    r = np.hypot(dx, dy)
    level = dem[HALF // STEP, HALF // STEP]
    interval = bank["interval_m"]
    phase = (dem - level) / interval
    benches = -interval * 0.13 * np.sin(2 * np.pi * phase) * smooth((300 - r) / 150)
    ux, uy = bank["uphill"]
    run, cross = ux * dx + uy * dy, uy * dx - ux * dy
    field = smooth((29 - np.abs(run)) / 22) * smooth((19 - np.abs(cross)) / 14)
    # Resolve the elevation at both landings after interpolation on the 2 m grid.
    # This avoids making the rise depend on the angle of the lane to the grid.
    face = np.tanh(run / 1.15) * field
    profile = (1 - field) * benches
    centre = HALF // STEP

    def difference(grid):
        offset = np.array([[-uy], [ux]]) * [-1, 1]
        z = nd.map_coordinates(grid, centre + offset, order=1)
        return z[1] - z[0]

    amplitude = (bank["rise_m"] - difference(dem + weight * profile)) / difference(
        weight * face
    )
    return profile + face * amplitude


def design(key, point, bank, dem, x, y):
    roofs, protected = controls(point, x, y)
    dx, dy = x - point.x, y - point.y
    margin = HALF - np.maximum(np.abs(dx), np.abs(dy))
    weight = smooth((margin - 6) / 58)
    if protected.any():
        weight *= smooth(nd.distance_transform_edt(~protected, sampling=STEP) / 6)
    if bank:
        bank["roof_distance_m"] = round(float(sh.distance(point, roofs).min()), 3)
        if bank["roof_distance_m"] < 8:
            raise ValueError(f"Insufficient clearance at {bank['lane']}")
        change = garden(dem, dx, dy, bank, weight)
        style = "Contour garden benches with a short retaining bank across the existing path"
    elif key == "ST-0739":
        # The coast stops at the beach. The jetty deck has its own level.
        r = np.hypot(dx, dy)
        apron = smooth((29 - r) / 26)
        change = (1.60 - dem) * apron + (1 - apron) * 0.09 * np.sin(
            1.8 * dem + 0.04 * dy
        ) * smooth((220 - r) / 140)
        style = (
            "Low beach ridges with a 1.60 m landing and an approach graded over 26 m"
        )
    else:
        area = point.buffer(HALF + 10).envelope
        lanes = nearby("lanes", area)
        distance = nd.distance_transform_edt(~mask(lanes, x, y, 1.45), sampling=STEP)
        width = 3 if key == "ST-0516" else 4
        change = 0.05 * np.exp(-((distance / width) ** 2)) - 0.075 * np.exp(
            -(((distance - width - 1) / 2.1) ** 2)
        )
        style = f"Formed lane crowns and shallow side drains at about {width + 1} m from the road core"
    delta = weight * change
    surface = dem + delta
    slope = np.hypot(*np.gradient(surface, STEP))
    return surface, dict(
        design=style,
        stair=bank,
        roofs=len(roofs),
        protected_cells=int(protected.sum()),
        protected_max_delta_m=float(np.max(np.abs(delta[protected]), initial=0)),
        valid_cells=int(np.isfinite(surface).sum()),
        mean_delta_m=float(np.nanmean(delta)),
        rms_delta_m=float(np.nanmean(delta**2) ** 0.5),
        max_abs_delta_m=float(np.nanmax(np.abs(delta))),
        max_slope_pct=float(np.nanmax(slope) * 100),
        min_m=float(np.nanmin(surface)),
        max_m=float(np.nanmax(surface)),
    )


def patch(out, key):
    point, bank = focus(key)
    axis = np.arange(-HALF, HALF + STEP, STEP)
    x, y = np.meshgrid(point.x + axis, point.y - axis)
    dem = parent(key, x, y)
    surface, meta = design(key, point, bank, dem, x, y)
    path = out / f"{key}.tif"
    left, top = x.min() - STEP / 2, y.max() + STEP / 2
    with (
        gdal.ExceptionMgr(),
        osr.ExceptionMgr(),
        gdal.GetDriverByName("GTiff").Create(
            str(path),
            *surface.shape[::-1],
            1,
            gdal.GDT_Float32,
            options=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3"],
        ) as ds,
    ):
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(32744)
        ds.SetSpatialRef(crs)
        ds.SetGeoTransform((left, STEP, 0, top, 0, -STEP))
        band = ds.GetRasterBand(1)
        band.SetUnitType("m")
        band.SetDescription(f"{key} synthetic walking terrain, G2, not surveyed")
        band.SetNoDataValue(NODATA)
        band.WriteArray(np.where(np.isfinite(surface), surface, NODATA))
    return dict(
        **meta,
        centre=[point.x, point.y],
        anchor=bank["lane"] if bank else STOPS[key],
        extent=[left, y.min() - STEP / 2, x.max() + STEP / 2, top],
        source=str(TILES.get(key, DEM).relative_to(ROOT)),
        source_spacing_m=25 if key in TILES else 100,
        sha256=digest(path),
    )


def build(folder):
    if digest(G2 / "SHA256SUMS") != SEAL:
        raise ValueError("Unexpected G2 manifest")
    manifest = {s[66:]: s[:64] for s in (G2 / "SHA256SUMS").read_text().splitlines()}
    sources = {}
    for path in [NATIONAL, ADDRESS, DEM, G2 / "terraces/terraces.csv", *TILES.values()]:
        expected = (
            manifest[str(path.relative_to(G2))]
            if path.is_relative_to(G2)
            else TILE_HASH[next(k for k, v in TILES.items() if v == path)]
        )
        if digest(path) != expected:
            raise ValueError(f"Changed input {path.name}")
        sources[str(path.relative_to(ROOT))] = expected
    out = Path(folder) / "terrain"
    out.mkdir(parents=True, exist_ok=False)
    report = dict(
        edition="2026.8-G2",
        seal=SEAL,
        sources=sources,
        crs="EPSG:32744",
        resolution_m=STEP,
        vertical="Metres above fictional mean sea level",
        nodata=NODATA,
        method="Simulated ground, no new observations. Interpolate parent centres bilinearly with partial land weights at the vector shore. Blend the outer eight spacings of each 25 m tile into the national surface. Fade changes to zero at the last 6 m of each local patch, along mapped channels and under buildings. Deltas compare with this interpolated parent. Slopes use central differences over the modelled surface.",
        limits="Ground only. Decks, bridge levels, individual stair treads and building floors require separate geometry. Do not infer accessibility, hydrology or construction suitability.",
        patches={key: patch(out, key) for key in [*BANKS, *STOPS]},
    )
    (out / "terrain.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    return report


if __name__ == "__main__":
    build(Path(sys.argv[1]))
