"""Optional H3 temporary site destinations. No household, capacity or activation links."""

from contextlib import closing
from itertools import pairwise
import math
from pathlib import Path
import sqlite3

from shapely import LineString, Point

from address_build import geom
import mobility_n_data

TOLERANCE = 0.05


def _join(data, path):
    """Follow the nearer public endpoint to the path start, keeping any small gap."""
    start = Point(path[0])
    x, y = path[0]
    bridges = set(data["bridge_links"])
    best = None
    for index, edge in enumerate(data["edges"]):
        # H3 paths start on an A4 lane or path. Only use shared alignments
        # present in both M2 layouts. Never snap to a door, step or bridge.
        if edge[2] not in ("lane", "path") or edge[-1] != 0 or index in bridges:
            continue
        a, b = (data["nodes"][i][:2] for i in edge[:2])
        if not (
            min(a[0], b[0]) - TOLERANCE <= x <= max(a[0], b[0]) + TOLERANCE
            and min(a[1], b[1]) - TOLERANCE <= y <= max(a[1], b[1]) + TOLERANCE
        ):
            continue
        line = LineString([a, b])
        gap = line.distance(start)
        if gap > TOLERANCE or (best and gap >= best["join_gap_m"]):
            continue
        offset = line.project(start)
        node = edge[0] if offset <= line.length / 2 else edge[1]
        projection = list(line.interpolate(offset).coords[0])
        approach = [data["nodes"][node][:2], projection, *path]
        best = dict(
            node=node,
            edge=index,
            join_gap_m=gap,
            approach=approach,
            approach_m=sum(math.dist(a, b) for a, b in pairwise(approach)),
        )
    if best is None:
        raise ValueError(f"No matching public M2 link for {data['key']}")
    return best


_QUERY = """
SELECT s.id, s.place_id, s.geom, p.geom, pads.initial, pads.recovery
FROM shelter_sites AS s
JOIN shelter_paths AS p USING (place_id)
JOIN (
    SELECT place_id, SUM(initial IN ('tent','tarp')) AS initial,
           SUM(recovery='core') AS recovery
    FROM shelter_pads GROUP BY place_id
) AS pads USING (place_id)
ORDER BY s.id
"""


def shelters(reference: Path, m2: Path) -> list[dict]:
    """Join each exercise aisle to M2. Distances are horizontal EPSG:32744 metres."""
    uri = (reference / "addresses/housing.gpkg").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if db.execute("SELECT version,parent FROM housing_edition").fetchall() != [
            ("2026.8-H3", "2026.8-A4")
        ]:
            raise ValueError("Expected H3 on A4")
        records = db.execute(_QUERY).fetchall()
    if len(records) != 9 or len({r[1] for r in records}) != 9:
        raise ValueError("Expected nine distinct H3 exercise sites")
    sites = []
    for site, key, area, line, initial, recovery in records:
        path = [list(p) for p in geom(line).coords]
        if not geom(area).covers(Point(path[-1])):
            raise ValueError(f"Path does not end in {site}")
        data = mobility_n_data.load(m2, key)
        sites.append(
            dict(
                site_id=site,
                id="shelter:" + site,
                category="shelter",
                kind="temporary",
                source="H3",
                place_id=key,
                name=data["name"] + " temporary shelter",
                label=data["name"] + " · exercise site",
                door_id="",
                building_id="",
                address_id="",
                note="Exercise only. Pad counts do not establish capacity. Access, activation and safety are unknown. No households assigned.",
                days="",
                opens="",
                closes="",
                initial=initial,
                recovery=recovery,
                **_join(data, path),
            )
        )
    return sites
