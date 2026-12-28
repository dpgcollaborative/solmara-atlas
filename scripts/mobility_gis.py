"""Export the pilot graph without merging links, scenarios or stair geometry.

Graph indices are zero-based within a place. Heights are attributes in metres
so that missing terrain remains SQL NULL. The link direction defines grade.
Each step line marks the uphill face at the start of one horizontal tread.
"""

from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr
import shapely as sh

from address_build import package, put
from reference_register import index_layers


COMMON = "id place_id place_name"
FLIGHT = (
    "flight_index:i edge_index:i lane_id from_node:i to_node:i phase:i "
    "steps:i width_m:r rise_m:r tread_m:r landing_m:r"
)
LAYERS = {
    "links": (
        "LineString",
        f"{COMMON} edge_index:i from_node:i to_node:i kind source_id length_m:r "
        "grade_pct:r width_m:r steps:i surface:i crossfall_pct:r handrail:i "
        "barrier:i phase:i from_m:r to_m:r",
    ),
    "doors": (
        "Point",
        f"{COMMON} door_index:i node:i label residents:i households:i building_id elevation_m:r",
    ),
    "destinations": ("Point", f"{COMMON} target_index:i node:i label elevation_m:r"),
    "step_edges": ("LineString", f"{COMMON} {FLIGHT} step_no:i base_m:r top_m:r"),
    "landings": ("Polygon", f"{COMMON} {FLIGHT} side node:i elevation_m:r"),
}


def stair(data, index):
    """Keep graph orientation in the join, number the risers uphill."""
    a, b, lane, count, width, rise, tread, landing = data["flights"][index]
    label = f"{data['key']}/{lane}"
    if count < 1 or min(width, rise, tread, landing) <= 0:
        raise ValueError(f"{label}: invalid stair dimensions")
    p, q = np.array([data["nodes"][a], data["nodes"][b]], dtype=float)
    if not np.isfinite([p, q]).all() or abs(abs(q[2] - p[2]) - rise) > 0.005:
        raise ValueError(f"{label}: inconsistent flight rise")
    low, high = a, b
    if p[2] > q[2]:
        p, q = q, p
        low, high = b, a
    vector = q[:2] - p[:2]
    length = np.linalg.norm(vector)
    if abs(length - (count * tread + 2 * landing)) > 0.005:
        raise ValueError(f"{label}: inconsistent flight run")
    matches = [
        (i, edge)
        for i, edge in enumerate(data["edges"])
        if edge[7] == count
        and ((edge[0] == a and edge[1] == b) or (edge[0] == b and edge[1] == a))
    ]
    if len(matches) != 1:
        raise ValueError(f"{label}: expected one matching stair link")
    edge_index, edge = matches[0]
    axis = vector / length
    half = np.array([-axis[1], axis[0]]) * width / 2
    key = data["key"]
    prefix = f"{key}/F{index}"
    common = (
        key,
        data["name"],
        index,
        edge_index,
        lane,
        a,
        b,
        edge[-1],
        count,
        width,
        rise,
        tread,
        landing,
    )

    def across(station):
        centre = p[:2] + axis * station
        return [centre - half, centre + half]

    steps = []
    elevations = np.linspace(p[2], q[2], count + 1)
    for i in range(count):
        line = sh.LineString(across(landing + i * tread))
        steps.append(
            (
                line,
                f"{prefix}/S{i + 1}",
                *common,
                i + 1,
                float(elevations[i]),
                float(elevations[i + 1]),
            )
        )
    pads = []
    for side, node, pos in [("lower", low, 0), ("upper", high, length - landing)]:
        geom = sh.Polygon(across(pos) + across(pos + landing)[::-1])
        pads.append(
            (geom, f"{prefix}/{side}", *common, side, node, data["nodes"][node][2])
        )
    return steps, pads


class Writer:
    """One new GeoPackage per batch. Only publish after successful indexing."""

    def __init__(self, folder):
        self.path = Path(folder) / "mobility.gpkg"
        self.stage = self.path.with_name("mobility.incomplete.gpkg")
        self.keys = set()

    def __enter__(self):
        if self.path.exists() or self.path.is_symlink():
            raise FileExistsError(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with gdal.ExceptionMgr(), ogr.ExceptionMgr(), osr.ExceptionMgr():
            self.db = package(self.stage, LAYERS, parents={})
        return self

    def add(self, data):
        key, name = data["key"], data["name"]
        if key in self.keys:
            raise ValueError(f"Duplicate pilot {key}")
        self.keys.add(key)
        nodes = data["nodes"]
        xy = np.asarray(nodes, dtype=float)[:, :2]
        if not np.isfinite(xy).all():
            raise ValueError(f"Missing horizontal coordinate in {key}")
        edges = data["edges"]
        # The largest pilot has hundreds of thousands of edges. Keep only a
        # small batch of WKB and feature tuples in memory at once.
        batch = 16384
        for start in range(0, len(edges), batch):
            block = edges[start : start + batch]
            pairs = np.array([edge[:2] for edge in block], dtype=int)
            if np.min(pairs) < 0 or np.max(pairs) >= len(nodes):
                raise ValueError(f"Invalid node in {key}")
            lines = sh.linestrings(xy[pairs])
            put(
                self.db,
                "links",
                [
                    (
                        line,
                        f"{key}/E{i}",
                        key,
                        name,
                        i,
                        *edge,
                        nodes[edge[0]][2],
                        nodes[edge[1]][2],
                    )
                    for i, (line, edge) in enumerate(
                        zip(lines, block, strict=True), start
                    )
                ],
            )
        put(
            self.db,
            "doors",
            [
                (
                    sh.Point(xy[node]),
                    door,
                    key,
                    name,
                    i,
                    node,
                    label,
                    residents,
                    households,
                    building,
                    nodes[node][2],
                )
                for i, (
                    node,
                    door,
                    label,
                    residents,
                    households,
                    building,
                ) in enumerate(data["doors"])
            ],
        )
        put(
            self.db,
            "destinations",
            [
                (
                    sh.Point(xy[node]),
                    f"{key}/T{i}",
                    key,
                    name,
                    i,
                    node,
                    label,
                    nodes[node][2],
                )
                for i, (node, label) in enumerate(data["targets"])
            ],
        )
        for i in range(len(data["flights"])):
            steps, pads = stair(data, i)
            put(self.db, "step_edges", steps)
            put(self.db, "landings", pads)

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self.db.execute(
                    "CREATE UNIQUE INDEX links_edge ON links(place_id,edge_index)"
                )
                self.db.commit()
        finally:
            self.db.close()
        if exc_type is None:
            index_layers(self.stage)
            self.stage.rename(self.path)
