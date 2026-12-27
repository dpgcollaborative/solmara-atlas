"""National walking terrain on the G2 ground model, retaining the six M1 grids.

Call build(folder, places) with G2 locality IDs and their UTM 44S x/y centres.
Terrain(folder, key).at(x,y) samples ground. Use S1 approaches separately for
the 3D runs and risers, since a vertical step has two heights at one XY.
"""

from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
import shutil
import sqlite3

import numpy as np
from osgeo import gdal, osr
from scipy import ndimage as nd
import shapely as sh

from hillside_survey import Surface
from map_districts import shapes
import mobility_terrain as mt

M1 = mt.ROOT / "data/mobility"
M1_SEAL = "2bcc6592bce01bf7bef0b7a30c14bf493798a2b0908eb2f30ba0e8807f8035a4"
S1 = mt.G2 / "terraces/terraces.gpkg"


@lru_cache
def terraces():
    """Only these sites have explicit replacement ground, including rear levels."""
    sites = {}
    with closing(sqlite3.connect(S1.as_uri() + "?mode=ro", uri=True)) as db:
        for key, door, building, blob in db.execute(
            "SELECT place_id,door_id,building_id,geom FROM terraces ORDER BY door_id"
        ):
            (area,) = shapes([blob])
            faces = shapes(
                row[0]
                for row in db.execute(
                    "SELECT geom FROM surface WHERE building_id=? ORDER BY fid",
                    (building,),
                )
            )
            sites.setdefault(key, {})[door] = Surface(area, faces)
    return sites


def apply_sites(sites, x, y, z, exterior_key=None):
    """Use S1 planes directly. Never interpolate a retaining wall into a path."""
    if not sites:
        return
    near_any = np.zeros(x.shape, dtype=bool)
    inside = np.zeros(x.shape, dtype=bool)
    for mesh in sites.values():
        a, b, c, d = mesh.area.bounds
        near = (x >= a - 4) & (x <= c + 4) & (y >= b - 4) & (y <= d + 4)
        if not near.any():
            continue
        near_any |= near
        keep = np.flatnonzero(near)[sh.intersects_xy(mesh.area, x[near], y[near])]
        inside.flat[keep] = True
        xy = np.column_stack((x.flat[keep], y.flat[keep]))
        if len(xy):
            point, levels = mesh.incidence(xy)
            # At a discontinuity the raster records the upper face. Actual
            # riser traces, including both ends, live in S1's 3D approach.
            z.flat[keep] = -np.inf
            np.maximum.at(z.ravel(), keep[point], levels)
    if exterior_key is not None:
        # A local bilinear stencil can straddle the retaining edge. Restore
        # parent ground outside *all* sites, even where their buffers overlap.
        exterior = near_any & ~inside
        if exterior.any():
            z[exterior] = mt.parent(exterior_key, x[exterior], y[exterior])


class Terrain(mt.Terrain):
    """The M1 sampler extended to every G2 place, with exact S1 ground."""

    def __init__(self, folder, key):
        self.key = key
        self.local = mt.Grid(Path(folder) / "terrain" / f"{key}.tif")
        self.sites = terraces().get(key, {})

    def at(self, x, y):
        z = super().at(x, y)
        if not self.sites:
            return z
        x, y = np.broadcast_arrays(
            np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        )
        result = np.asarray(z)
        apply_sites(self.sites, x.ravel(), y.ravel(), result.ravel(), self.key)
        return result if result.shape else result.item()


def grid(place, sites):
    """Keep the original centre pixel, enlarging only on sides with distant S1 sites."""

    def axis(k, coordinate):
        centre = place[k]
        lo, hi = -mt.HALF, mt.HALF
        for mesh in sites.values():
            bounds = mesh.area.bounds
            lo = min(lo, bounds[coordinate] - centre - 76)
            hi = max(hi, bounds[coordinate + 2] - centre + 76)
        return centre + mt.STEP * np.arange(
            np.floor(lo / mt.STEP), np.ceil(hi / mt.STEP) + 1
        )

    return np.meshgrid(axis("x", 0), axis("y", 1)[::-1])


def design(x, y, dem, sites):
    """Small, hypothetical cross sections only along mapped alignments."""
    a, b, c, d = x[0, 0] - 20, y[-1, 0] - 20, x[0, -1] + 20, y[0, 0] + 20
    area = sh.box(a, b, c, d)
    roofs = mt.nearby("structures", area)
    protected = mt.mask(roofs, x, y, 2) | ~np.isfinite(dem)
    for name in ("water_reaches", "lakes"):
        water = mt.projected(name)
        protected |= mt.mask(water[sh.intersects(water, area)], x, y, 8)
    for mesh in sites.values():
        protected |= sh.intersects_xy(sh.box(*mesh.area.bounds).buffer(8), x, y)
    margin = np.minimum(
        np.minimum(x - x.min(), x.max() - x), np.minimum(y - y.min(), y.max() - y)
    )
    weight = mt.smooth((margin - 6) / 58)
    if protected.any():
        weight *= mt.smooth(nd.distance_transform_edt(~protected, sampling=mt.STEP) / 6)
    with closing(sqlite3.connect(mt.ADDRESS.as_uri() + "?mode=ro", uri=True)) as db:
        lanes = db.execute(
            """SELECT kind,geom FROM lanes WHERE fid IN
            (SELECT id FROM rtree_lanes_geom WHERE minx<=? AND maxx>=? AND miny<=? AND maxy>=?)
            ORDER BY fid""",
            (c, a, d, b),
        ).fetchall()
    change = np.zeros_like(dem)
    counts = {}
    for kind in ("path", "lane"):
        lines = shapes(blob for k, blob in lanes if k == kind)
        counts[kind] = len(lines)
        core = mt.mask(lines, x, y, 1.45)
        if not core.any():
            continue
        dist = nd.distance_transform_edt(~core, sampling=mt.STEP)
        if kind == "path":
            change -= 0.02 * np.exp(-((dist / 2.5) ** 2))
        else:
            crown = 0.05 * np.exp(-((dist / 3) ** 2)) - 0.075 * np.exp(
                -(((dist - 4) / 2.1) ** 2)
            )
            change = change * mt.smooth(dist / 6) + crown
    return weight * change, len(roofs), int(protected.sum()), counts


def patch(out, key, place):
    sites = terraces().get(key, {})
    x, y = grid(place, sites)
    dem = mt.parent(key, x, y)
    change, roofs, protected, counts = design(x, y, dem, sites)
    surface = dem + change
    apply_sites(sites, x, y, surface)
    if not np.isfinite(surface).any() or not np.array_equal(
        np.isfinite(surface), np.isfinite(dem)
    ):
        raise ValueError(f"Missing ground or changed shoreline in {key}")
    step = mt.STEP
    left, top = x.min() - step / 2, y.max() + step / 2
    path = out / (key + ".tif")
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
        ds.SetGeoTransform((left, step, 0, top, 0, -step))
        band = ds.GetRasterBand(1)
        band.SetUnitType("m")
        band.SetDescription(f"{key} synthetic walking terrain, G2, not surveyed")
        band.SetNoDataValue(mt.NODATA)
        band.WriteArray(np.where(np.isfinite(surface), surface, mt.NODATA))
    delta = surface - dem
    return dict(
        centre=[place["x"], place["y"]],
        anchor=key,
        extent=[left, y.min() - step / 2, x.max() + step / 2, top],
        source=str(mt.DEM.relative_to(mt.ROOT)),
        source_spacing_m=100,
        design="Mapped lane crowns, side drains and path wear",
        stair=None,
        terrace_doors=list(sites),
        alignments=counts,
        roofs=roofs,
        protected_cells=protected,
        valid_cells=int(np.isfinite(surface).sum()),
        mean_delta_m=float(np.nanmean(delta)),
        rms_delta_m=float(np.nanmean(delta**2) ** 0.5),
        max_abs_delta_m=float(np.nanmax(abs(delta))),
        max_slope_pct=float(np.nanmax(np.hypot(*np.gradient(surface, step))) * 100),
        min_m=float(np.nanmin(surface)),
        max_m=float(np.nanmax(surface)),
        sha256=mt.digest(path),
    )


def verified(root, seal, paths):
    manifest = root / "SHA256SUMS"
    if mt.digest(manifest) != seal:
        raise ValueError(f"Unexpected {root.name} manifest")
    hashes = {s[66:]: s[:64] for s in manifest.read_text().splitlines()}
    result = {}
    for path in paths:
        expected = hashes[str(path.relative_to(root))]
        if mt.digest(path) != expected:
            raise ValueError(f"Changed input {path.name}")
        result[str(path.relative_to(mt.ROOT))] = expected
    return result


def build(folder, places):
    out = Path(folder) / "terrain"
    if out.exists():
        raise FileExistsError(out)
    sources = verified(mt.G2, mt.SEAL, [mt.NATIONAL, mt.ADDRESS, mt.DEM, S1])
    with closing(sqlite3.connect(mt.ADDRESS.as_uri() + "?mode=ro", uri=True)) as db:
        keys = {k for (k,) in db.execute("SELECT id FROM localities")}
    if not places or set(places) - keys:
        raise ValueError("Expected G2 localities")
    m1 = M1 / "terrain"
    pilots = set(mt.BANKS) | set(mt.STOPS)
    sources.update(
        verified(
            M1,
            M1_SEAL,
            [m1 / "terrain.json", *(m1 / (k + ".tif") for k in sorted(pilots))],
        )
    )
    original = json.loads((m1 / "terrain.json").read_text())
    if original["seal"] != mt.SEAL:
        raise ValueError("Mismatched pilot geography")
    for key, path in mt.TILES.items():
        if mt.digest(path) != mt.TILE_HASH[key]:
            raise ValueError(f"Changed input {path.name}")
    out.mkdir(parents=True, exist_ok=False)
    report = dict(
        edition=original["edition"],
        seal=mt.SEAL,
        pilot_seal=M1_SEAL,
        sources={**original["sources"], **sources},
        crs=original["crs"],
        resolution_m=mt.STEP,
        vertical=original["vertical"],
        nodata=mt.NODATA,
        pilot_method=original["method"],
        method="Six original M1 grids copied unchanged. Other patches sample the G2 100 m model at 2 m spacing, normalising for land weights and clipping to the vector shoreline. Modelled 5 cm lane crowns, 7.5 cm side drains and 2 cm path wear fade at roofs, channels, S1 sites and patch margins. At S1 sites the G2 PolygonZ faces replace the parent. Retaining edges can dominate raster gradients. Use the 3D approaches for actual model steps and lengths.",
        limits=original["limits"],
        patches={},
    )
    for key, place in sorted(places.items()):
        if key in pilots:
            shutil.copyfile(m1 / (key + ".tif"), out / (key + ".tif"))
            report["patches"][key] = original["patches"][key]
        else:
            report["patches"][key] = patch(out, key, place)
    (out / "terrain.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    return report
