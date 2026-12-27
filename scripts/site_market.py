"""Marindi's noded Market Square, in WGS 84 / UTM 44S.

Build an overlay for the 2026.7 network, leaving the published graph intact.
Site and gazetteer coordinates identify premises and places. Their routing
stops identify the doors or public junction at which a journey ends.
"""

import argparse
from contextlib import closing
from dataclasses import dataclass, field
import hashlib
from itertools import pairwise
import json
from pathlib import Path
import sqlite3

import networkx as nx
import numpy as np
from osgeo import ogr, osr
import shapely as sh
from shapely.ops import substring

from map_districts import ADDRESS, PARENT, register, shapes
from map_shores import FROM_UTM, TO_UTM, heights

ogr.UseExceptions()
DATA = PARENT.parents[1]
PERIMETER = "SQ-MK-001"


@dataclass
class Market:
    """Replace remove_edges and remove_nodes, then upsert the three stops."""

    edges: dict = field(default_factory=dict)
    nodes: dict = field(default_factory=dict)
    stops: dict = field(default_factory=dict)
    node_map: dict = field(default_factory=dict)
    crosswalk: dict = field(default_factory=dict)

    @property
    def remove_edges(self):
        return set(self.crosswalk)

    @property
    def remove_nodes(self):
        return set(self.node_map)


def _node(point):
    x, y = FROM_UTM(*point.coords[0])
    return f"NN-{round(x * 1e10)}_{round(y * 1e10)}"


def _identity(line, row):
    # Same 10-decimal WGS84 identity used for the other national legs.
    geographic = sh.transform(line, FROM_UTM, interleaved=False)
    coords = np.round(sh.get_coordinates(geographic), 10)
    identity = (row["source_edge"], row["kind"], row["name"])
    payload = json.dumps(identity).encode() + sh.to_wkb(
        sh.LineString(coords), byte_order=1
    )
    return "NE-" + hashlib.sha256(payload).hexdigest()[:16]


def _properties(row, line, terrain, seasons):
    """Class speeds match the public graph. Door spurs are always walked."""
    fields = dict(row)
    samples = sh.get_coordinates(line.segmentize(20))
    distances = np.linalg.norm(np.diff(samples, axis=0), axis=1)
    change = np.abs(np.diff(terrain(samples)))
    fields.update(
        id=_identity(line, row),
        from_node=_node(sh.get_point(line, 0)),
        to_node=_node(sh.get_point(line, -1)),
        length_m=line.length,
        max_grade_pct=float(100 * (change / distances).max()),
        relief_m=float(change.sum()),
    )
    category = row["class"]
    for season in ("dry", "rainy"):
        speeds = seasons[season]
        vehicle = row.get(f"{season}_vehicle", category != "trail")
        walk = line.length * 0.06 / speeds["footKmh"][category]
        drive = line.length * 0.06 / speeds["roadKmh"][category] if vehicle else walk
        fields[f"{season}_vehicle"] = int(vehicle)
        fields[f"{season}_wait_min"] = 0
        fields[f"{season}_walk_min"] = walk
        fields[f"{season}_drive_min"] = fields[f"{season}_mixed_min"] = drive
    return fields


def _source():
    with ogr.Open(str(PARENT), 0) as db:
        (feature,) = db.GetLayerByName("market_perimeter")
        if feature["id"] != PERIMETER:
            raise ValueError("Missing Marindi perimeter")
        ring = sh.from_wkb(bytes(feature.geometry().ExportToWkb()))
        square = sh.Polygon(ring)
        arrivals = {}
        for f in db.GetLayerByName("net_edges"):
            g = sh.from_wkb(bytes(f.geometry().ExportToWkb()))
            line = sh.transform(g, TO_UTM, interleaved=False)
            if square.intersects(line):
                arrivals[f["id"]] = f.items(), line
        stops = {
            r["id"]: r.items()
            for r in db.GetLayerByName("net_stops")
            if r["id"] in {"MK-001", "ST-0516", "AT-002"}
        }
    # The ATM walk finishes along the eastern pavement. Retain the section
    # to the kerb, then use the shared perimeter street for the final part.
    with register() as db:
        walks = db.execute(
            "SELECT site_id, w.geom FROM doors d JOIN walks w ON d.id=w.door_id "
            "WHERE site_id IN ('MK-001', 'AT-002')"
        )
        paths = {site: shapes([blob])[0].difference(ring) for site, blob in walks}
    return ring, arrivals, stops, paths


def _ring_legs(ring, points):
    """Cut the closed line at every approach, keeping its corners intact."""
    if not ring.is_ring or any(not ring.covers(p) for p in points):
        raise ValueError("Disconnected perimeter approach")
    cuts = sorted({ring.project(p) for p in points})
    if len(cuts) < 3:
        raise ValueError("Expected at least three perimeter junctions")
    for a, b in pairwise(cuts):
        yield substring(ring, a, b)
    # The first corner of the source ring is not itself a junction.
    last = substring(ring, cuts[-1], ring.length)
    first = substring(ring, 0, cuts[0])
    yield sh.LineString([*last.coords, *list(first.coords)[1:]])


def replacement():
    ring, original, stops, paths = _source()
    terrain = heights(DATA / "national/elevation_100m.tif")
    seasons = json.loads((DATA / "geography/catalog.json").read_text())["travel"][
        "seasons"
    ]
    square = sh.Polygon(ring)
    patch = Market()
    legs = []
    cuts = []
    # Route the former shared stop from River Road on the east side.
    # The other interior junctions move out to their approach's kerb.
    hub = stops["MK-001"]["node_id"]
    for row, line in original.values():
        if row["kind"] == "approach":
            if row["name"] != "AT-002":
                raise ValueError("Unexpected private approach in Market Square")
            continue
        outside = line.difference(square)
        if outside.is_empty:
            continue
        junction = line.intersection(ring)
        if junction.geom_type != "Point" or outside.geom_type != "LineString":
            raise ValueError(f"Ambiguous perimeter cut on {row['id']}")
        cuts.append(junction)
        legs.append((row, outside))
        if row["name"] == "River Road" and row["from_node"] == hub:
            patch.node_map[hub] = _node(junction)
        elif (
            row["kind"] == "alignment"
            and row["to_node"] != hub
            and square.contains(sh.get_point(line, -1))
        ):
            patch.node_map[row["to_node"]] = _node(junction)

    common = dict(modelled=0, source_index=None, source_edge=None, ferry_id=None)
    for site, path in paths.items():
        cuts.append(sh.get_point(path, -1))
        legs.append(
            (common | {"kind": "approach", "name": site, "class": "trail"}, path)
        )
    patch.node_map[stops["AT-002"]["node_id"]] = _node(sh.get_point(paths["AT-002"], 0))
    street = common | {"kind": "street", "name": "Market Square", "class": "local road"}
    legs.extend((street, g) for g in _ring_legs(ring, cuts))

    graph = nx.Graph()
    for row, line in legs:
        props = _properties(row, line, terrain, seasons)
        patch.edges[props["id"]] = props, line
        for field_name, index in (("from_node", 0), ("to_node", -1)):
            point = sh.get_point(line, index)
            node = props[field_name]
            if square.covers(point):
                record, _ = patch.nodes.setdefault(
                    node, (dict(id=node, degree=0), point)
                )
                record["degree"] += 1
        graph.add_edge(
            props["from_node"], props["to_node"], id=props["id"], length=line.length
        )
    for key, row in stops.items():
        node = (
            _node(sh.get_point(paths[key], 0)) if key in paths else patch.node_map[hub]
        )
        patch.stops[key] = dict(row, node_id=node), patch.nodes[node][1]

    # Replaying old legs is useful for study comparisons. New journeys use
    # the complete network and can choose a shorter way around the square.
    for key, (row, _) in original.items():
        a, b = [patch.node_map.get(row[k], row[k]) for k in ("from_node", "to_node")]
        path = nx.shortest_path(graph, a, b, weight="length")
        patch.crosswalk[key] = tuple(graph[u][v]["id"] for u, v in pairwise(path))
    return patch


def reanchor(address_copy_path, patch):
    """Update only public edge references and fractions in an A2 working copy."""
    target = Path(address_copy_path).resolve()
    if target.samefile(ADDRESS) or target.samefile(PARENT):
        raise ValueError("Use a working copy of the address register")
    placeholders = ",".join("?" for _ in patch.crosswalk)
    updates = []
    with closing(sqlite3.connect(target.as_uri() + "?mode=rw", uri=True)) as db, db:
        source = db.execute(
            f"SELECT id, edge_id, geom FROM walks WHERE edge_id IN ({placeholders})",
            tuple(patch.crosswalk),
        )
        for key, old, blob in source:
            end = sh.get_point(shapes([blob])[0], -1)
            candidates = []
            for leg in patch.crosswalk[old]:
                row, line = patch.edges[leg]
                if row["kind"] != "approach":
                    candidates.append(
                        (line.distance(end), row["name"] == "Market Square", leg, line)
                    )
            if not candidates or min(candidates)[0] > 0.001:
                raise ValueError(f"Walk {key} no longer meets its approach")
            _, _, leg, line = min(candidates)
            fraction = line.project(end, normalized=True)
            updates.append((leg, fraction, key))
        db.executemany("UPDATE walks SET edge_id=?, fraction=? WHERE id=?", updates)
    return len(updates)


def _write_spatial(db, parent, name, records):
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32744)
    source = parent.GetLayerByName(name)
    layer = db.CreateLayer(name, crs, source.GetGeomType())
    schema = source.GetLayerDefn()
    for i in range(schema.GetFieldCount()):
        layer.CreateField(schema.GetFieldDefn(i))
    for row, g in records.values():
        feature = ogr.Feature(layer.GetLayerDefn())
        for field_name, value in row.items():
            if value is not None:
                feature.SetField(field_name, value)
        feature.SetGeometry(ogr.CreateGeometryFromWkb(g.wkb))
        layer.CreateFeature(feature)


def _attributes(db, name, fields, records):
    layer = db.CreateLayer(name, geom_type=ogr.wkbNone)
    for field_name in fields:
        kind = ogr.OFTInteger if field_name == "sequence" else ogr.OFTString
        layer.CreateField(ogr.FieldDefn(field_name, kind))
    for values in records:
        feature = ogr.Feature(layer.GetLayerDefn())
        for field_name, value in zip(fields, values, strict=True):
            feature.SetField(field_name, value)
        layer.CreateFeature(feature)


def _links(parent, patch):
    source = parent.GetLayerByName("net_edges")
    for f in source:
        old = f["id"]
        if old not in patch.crosswalk:
            continue
        node = patch.node_map.get(f["from_node"], f["from_node"])
        for ix, leg in enumerate(patch.crosswalk[old], 1):
            row, _ = patch.edges[leg]
            a, b = row["from_node"], row["to_node"]
            end = b if node == a else a
            yield old, ix, leg, node, end
            node = end


def build(folder):
    """Export a patch rather than a second copy of the country network."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    patch = replacement()
    target = folder / "market.gpkg"
    with (
        ogr.Open(str(PARENT), 0) as parent,
        ogr.GetDriverByName("GPKG").CreateDataSource(str(target)) as db,
    ):
        _write_spatial(db, parent, "net_edges", patch.edges)
        _write_spatial(db, parent, "net_nodes", patch.nodes)
        _write_spatial(db, parent, "net_stops", patch.stops)
        _attributes(
            db,
            "market_links",
            ("old_edge", "sequence", "new_edge", "from_node", "to_node"),
            _links(parent, patch),
        )
        _attributes(
            db, "market_nodes", ("old_node", "new_node"), patch.node_map.items()
        )
    return patch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder)
