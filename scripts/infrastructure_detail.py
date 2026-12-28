"""Bounded local street context around A4 entrances. Coordinates in decimetres."""

from collections import defaultdict
from contextlib import closing
import sqlite3

import numpy as np
import shapely as sh

from hillside_overview import project
from map_districts import shapes
from place_setting import UTM
import population_households as ph

TILE = 2000
RANGE = 188.0


def address(x, y):
    return round(x * 10), round(-y * 10)


def xy_tile(x, y):
    return x // TILE, y // TILE


def commands(geom, a=0, b=0):
    """SVG path relative to one tile, retaining registered ring outlines."""
    if geom.is_empty:
        return ""
    if geom.geom_type == "Polygon":
        return "".join(commands(r, a, b) for r in sh.get_rings(geom))
    if hasattr(geom, "geoms"):
        return "".join(commands(g, a, b) for g in geom.geoms)
    if geom.geom_type == "Point":
        return ""
    vertices = [address(x, y) for x, y in geom.coords]
    end = geom.is_closed
    if end:
        vertices.pop()
    return (
        "M" + " ".join(f"{x - a},{y - b}" for x, y in vertices) + ("Z" if end else "")
    )


def region(tile):
    a, b = tile
    return a * 200.0, -(b + 1) * 200.0, (a + 1) * 200.0, -b * 200.0


def build(reference, out):
    svc = {s["site_id"]: s for s in ph.read_csv(out / "sites.csv") if s["door_id"]}
    door = {k: UTM(float(s["longitude"]), float(s["latitude"])) for k, s in svc.items()}
    focus = sh.points(list(door.values()))
    # Include the two bridge approaches for a wider Marindi context.
    radius = np.array([575.0 if k in ("MK-001", "AT-002") else RANGE for k in door])
    needed = {s["host_building_id"] for s in svc.values()}
    blocks = {}
    tiles = defaultdict(lambda: defaultdict(list))
    for (x, y), radius_m in zip(door.values(), radius, strict=True):
        margin = int(round(radius_m * 10))
        a, b = address(x, y)
        for i in range((a - margin) // TILE, (a + margin) // TILE + 1):
            for j in range((b - margin) // TILE, (b + margin) // TILE + 1):
                tiles[i, j]

    def put(tile, key, g):
        if tile not in tiles:
            return
        i, j = tile
        part = commands(g, i * TILE, j * TILE)
        if part:
            tiles[tile][key].append(part)

    def clipped(key, items):
        tree = sh.STRtree(items)
        for tile in tiles:
            bbox = region(tile)
            for i in sorted(tree.query(sh.box(*bbox))):
                put(tile, key, sh.clip_by_rect(items[i], *bbox))

    with closing(ph.open_db(reference / "addresses/addresses.gpkg")) as db:
        for group, table in [("buildings", "structures"), ("lanes", "lanes")]:
            rows = list(db.execute(f"SELECT id,geom FROM {table} ORDER BY fid"))
            geoms = shapes(r[1] for r in rows)
            selected = np.unique(
                sh.STRtree(geoms).query(focus, predicate="dwithin", distance=radius)[1]
            )
            bounds = sh.bounds(geoms[selected])
            for idx, (x0, y0, x1, y1) in zip(selected, bounds, strict=True):
                uid, g = rows[idx][0], geoms[idx]
                if uid in needed and table == "structures":
                    blocks[uid] = commands(g)
                a = xy_tile(*address(x0, y1))
                b = xy_tile(*address(x1, y0))
                if a == b:
                    put(a, group, g)
                else:
                    for i in range(a[0], b[0] + 1):
                        for j in range(a[1], b[1] + 1):
                            if (i, j) in tiles:
                                put((i, j), group, sh.clip_by_rect(g, *region((i, j))))
    if set(blocks) != needed:
        raise ValueError("Missing I1 host geometry")
    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        for key, table, condition in (
            ("land", "islands", ""),
            ("lakes", "lakes", ""),
            ("water", "rivers", ""),
            ("roads", "net_edges", "WHERE dry_vehicle=1 AND kind<>'approach'"),
            (
                "paths",
                "net_edges",
                "WHERE dry_vehicle=0 AND kind NOT IN ('approach','ferry')",
            ),
        ):
            items = project(
                db.execute(
                    f"SELECT geom FROM {table} {condition} ORDER BY rowid"
                ).fetchall()
            )
            clipped(key, sh.simplify(items, 0.15))
    result = {
        f"{i},{j}": {k: "".join(v) for k, v in values.items()}
        for (i, j), values in sorted(tiles.items())
    }
    points = {
        k: [*address(*door[k]), blocks[s["host_building_id"]]] for k, s in svc.items()
    }
    return dict(tiles=result, points=points, units="decimetres", tile=TILE)
