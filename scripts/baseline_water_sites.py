"""Find nearby alternatives at the same tank base, using the original study grids."""

from collections import Counter
import json
from math import ceil, pi, sqrt

import numpy as np
from osgeo import gdal
from scipy.ndimage import minimum_filter
import shapely as sh

from map_districts import shapes
from place_setting import UTM
from population_households import write_csv

BUFFER = 20


class Grid:
    def __init__(self, paths):
        maps = [gdal.Open(str(path)) for path in paths]
        transform = maps[0].GetGeoTransform()
        self.x, self.dx, _, self.y, _, self.dy = transform
        self.z, self.water, self.slope = [m.ReadAsArray().astype(float) for m in maps]
        for m in maps:
            if (
                transform != m.GetGeoTransform()
                or (m.RasterYSize, m.RasterXSize) != self.z.shape
            ):
                raise ValueError("Misaligned water study grids")
        self.z[self.z == maps[0].GetRasterBand(1).GetNoDataValue()] = np.nan
        self.lon = self.x + (np.arange(self.z.shape[1]) + 0.5) * self.dx
        self.lat = self.y + (np.arange(self.z.shape[0]) + 0.5) * self.dy
        self.dry = minimum_filter(
            (self.water == 0) & np.isfinite(self.z), size=3, mode="constant"
        )
        self.dry &= (self.slope >= 0) & (self.slope <= 8)

    def index(self, lon, lat):
        return np.floor((lat - self.y) / self.dy).astype(int), np.floor(
            (lon - self.x) / self.dx
        ).astype(int)

    def sample(self, lon, lat):
        return self.z[self.index(lon, lat)]

    def reserve(self, lon, lat):
        r, c = self.index(lon, lat)
        self.dry[r - 1 : r + 2, c - 1 : c + 2] = False

    def candidate(self, tank, seat, clear):
        """Pick the nearest replacement on the nominal 100 m grid, reserving its neighbours."""
        base = tank["tank_base_m"]
        support = 2 if tank["capacity_m3"] > 1000 else 12
        i, j = self.index(*seat)
        rows, cols = slice(max(0, i - 61), i + 62), slice(max(0, j - 61), j + 62)
        stand = base - self.z[rows, cols]
        rr, cc = np.where(self.dry[rows, cols] & (stand >= 1) & (stand <= support))
        rr += rows.start
        cc += cols.start
        if not len(rr):
            return
        x, y = UTM(self.lon[cc], self.lat[rr])
        tx, ty = UTM(tank["lon"], tank["lat"])
        sx, sy = UTM(*seat)
        travel = np.hypot(x - sx, y - sy)
        move = np.hypot(x - tx, y - ty)
        for k in np.argsort(move, kind="stable"):
            if travel[k] > 6000:
                continue
            r, c = rr[k], cc[k]
            lon, lat = float(self.lon[c]), float(self.lat[r])
            points = ceil(travel[k] / 25) + 1
            row, col = self.index(
                np.linspace(seat[0], lon, points), np.linspace(seat[1], lat, points)
            )
            heights, mask = self.z[row, col], self.water[row, col]
            if not (
                np.isfinite(heights).all()
                and heights.max() <= base - 1
                and np.isin(mask, [0, 1]).all()
            ):
                continue
            if not clear(sh.Point(x[k], y[k])):
                continue
            self.reserve(lon, lat)
            return dict(
                candidate_lon=lon,
                candidate_lat=lat,
                candidate_ground_m=round(float(self.z[r, c]), 6),
                candidate_stand_m=round(base - float(self.z[r, c]), 6),
                candidate_slope_deg=round(float(self.slope[r, c]), 6),
                candidate_distance_m=round(float(travel[k]), 3),
                candidate_crest_m=round(float(heights.max()), 6),
                channel_cells=len(set(zip(row[mask == 1], col[mask == 1]))),
                shift_m=round(float(move[k]), 3),
            )


def nearby(db, table, point, limit):
    """Use a generous R-tree box then measure distance to the actual geometry."""
    x, y = point.coords[0]
    query = f"""SELECT id,geom FROM {table} WHERE fid IN
             (SELECT id FROM rtree_{table}_geom WHERE minx<=? AND maxx>=? AND miny<=? AND maxy>=?)
             ORDER BY fid"""
    rows = db.execute(query, (x + limit, x - limit, y + limit, y - limit)).fetchall()
    if rows:
        geom = shapes(b for _, b in rows)
        for (key, _), distance in zip(rows, sh.distance(point, geom), strict=True):
            if distance < limit:
                yield key, float(distance)


def layer(db, name):
    return sh.transform(
        shapes(r[0] for r in db.execute(f"SELECT geom FROM {name}")),
        UTM,
        interleaved=False,
    )


def sites(out, atlas, db, tanks, terrain):
    ids, blobs = zip(*atlas.execute("SELECT place_id,geom FROM places"))
    seats = {k: g.coords[0] for k, g in zip(ids, shapes(blobs), strict=True)}
    obstacles = {
        name: sh.STRtree(
            shapes(r[0] for r in atlas.execute(f"SELECT geom FROM {name}"))
        )
        for name in ("parcels", "buildings")
    }
    obstacles.update(
        {
            name: sh.STRtree(layer(atlas, name))
            for name in (
                "water_reaches",
                "lakes",
                "net_edges",
                "services",
                "farm_plots",
            )
        }
    )
    land = sh.union_all(layer(atlas, "islands"))
    sh.prepare(land)
    occupied = dict(
        db.execute(
            "SELECT building_id,sum(residents) FROM doors WHERE residents>0 GROUP BY building_id"
        )
    )
    points = shapes(t["geom"] for t in tanks.values())
    for tank, geom in zip(tanks.values(), points, strict=True):
        if geom.coords[0] != (tank["lon"], tank["lat"]):
            raise ValueError("Inconsistent tank coordinates")
        terrain.reserve(tank["lon"], tank["lat"])
    rows, features, conflicts = [], [], []
    for key, tank in tanks.items():
        radius = sqrt(tank["capacity_m3"] / (8 * pi))
        point = sh.Point(*UTM(tank["lon"], tank["lat"]))
        limit = radius + BUFFER
        local = []
        for bid, d in nearby(db, "structures", point, limit):
            local.append(
                dict(
                    zone_id=key,
                    building_id=bid,
                    residents=occupied.get(bid, 0),
                    centre_distance_m=round(d, 6),
                    clearance_m=round(d - radius, 6),
                    overlap=int(d < radius),
                )
            )
        conflicts.extend(local)

        def issues(pt, distance):
            if not land.contains(pt.buffer(distance)):
                yield "coast"
            for name, tree in obstacles.items():
                if len(tree.query(pt, predicate="dwithin", distance=distance)):
                    yield name
            for table in ("structures", "lots", "lanes", "walks"):
                if next(nearby(db, table, pt, distance), None):
                    yield table

        constraints = "|".join(issues(point, limit))
        candidate = (
            terrain.candidate(
                tank, seats[tank["source_id"]], lambda pt: not any(issues(pt, limit))
            )
            if constraints
            else None
        )
        row = {
            k: tank[k]
            for k in (
                "zone_id",
                "source_id",
                "capacity_m3",
                "tank_base_m",
                "lon",
                "lat",
                "ground_m",
                "stand_m",
                "distance_m",
            )
        }
        row.update(
            radius_m=round(radius, 6),
            within_buffer=len(local),
            overlaps=sum(c["overlap"] for c in local),
            affected_residents=sum(c["residents"] for c in local if c["overlap"]),
            current_intrusions="|".join(issues(point, radius)),
            current_constraints=constraints,
            action="candidate"
            if candidate
            else "unresolved"
            if constraints
            else "retain",
        )
        row.update(candidate or {})
        rows.append(row)
        for version, loc in (
            ("current", (tank["lon"], tank["lat"])),
            (
                "candidate",
                None
                if not candidate
                else (candidate["candidate_lon"], candidate["candidate_lat"]),
            ),
        ):
            if loc:
                attrs = {
                    k: row[k]
                    for k in (
                        "zone_id",
                        "source_id",
                        "capacity_m3",
                        "tank_base_m",
                        "radius_m",
                        "action",
                    )
                }
                attrs.update(
                    version=version,
                    overlaps=row["overlaps"] if version == "current" else 0,
                )
                features.append(
                    dict(
                        type="Feature",
                        geometry=dict(type="Point", coordinates=loc),
                        properties=attrs,
                    )
                )
    fields = dict.fromkeys(k for r in rows for k in r)
    write_csv(out / "tanks.csv", (fields | r for r in rows))
    write_csv(out / "clearance.csv", conflicts)
    with (out / "sites.geojson").open("x") as f:
        json.dump(dict(type="FeatureCollection", features=features), f, allow_nan=False)
    touched = {c["building_id"] for c in conflicts if c["overlap"]}
    return dict(
        tanks=len(rows),
        buffer_m=BUFFER,
        sites_under_15m=len({c["zone_id"] for c in conflicts if c["clearance_m"] < 15}),
        buffer_sites=sum(r["within_buffer"] > 0 for r in rows),
        overlapping_sites=sum(r["overlaps"] > 0 for r in rows),
        structures=len(touched),
        occupied=sum(k in occupied for k in touched),
        residents=sum(occupied.get(k, 0) for k in touched),
        covered_centres=len(
            {c["zone_id"] for c in conflicts if c["centre_distance_m"] == 0}
        ),
        actions=dict(Counter(r["action"] for r in rows)),
        candidate_channel_routes=sum(bool(r.get("channel_cells")) for r in rows),
        candidates_for_buffer_sites=sum(
            r["within_buffer"] > 0 and r["action"] == "candidate" for r in rows
        ),
        unresolved_overlaps=sum(
            r["overlaps"] > 0 and r["action"] == "unresolved" for r in rows
        ),
    )
