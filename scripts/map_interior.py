"""Cartographic strokes only. The administrative polygons remain authoritative."""

from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

import numpy as np
import shapely as geo
from osgeo import ogr
from pyproj import Transformer

import map_districts
from map_shores import stations_for

ogr.UseExceptions()
UTM = Transformer.from_crs(4326, 32744, always_xy=True)
MAX_TRIM = 400  # metres along each leg, at most 200 m displacement


def _shape(feature):
    wkb = bytes(feature.geometry().ExportToWkb())
    return geo.transform(geo.from_wkb(wkb), UTM.transform, interleaved=False)


def round_line(line, obstacles):
    """Replace each interior corner with a quadratic inscribed in its two legs."""
    points = geo.get_coordinates(line)
    result = [points[0]]
    for a, corner, b in zip(points, points[1:], points[2:]):
        legs = np.array([a - corner, b - corner])
        lengths = np.linalg.norm(legs, axis=1)
        # Stay inside disjoint corner disks. Neighbouring cuts may use at
        # most 45% each of the distance separating their original vertices.
        trim = min(MAX_TRIM, 0.45 * min(lengths))
        p = geo.Point(corner)
        for i in obstacles.query(p, predicate="dwithin", distance=trim / 0.45):
            other = obstacles.geometries[i]
            if other.geom_type == "LineString" and tuple(corner) in other.coords:
                continue
            trim = min(trim, 0.45 * p.distance(other))
        if trim == 0:
            result.append(corner)
            continue
        start, end = legs * (trim / lengths)[:, None]
        for t in (0, 0.25, 0.5, 0.75, 1):
            result.append(corner + (1 - t) ** 2 * start + t**2 * end)
    return geo.LineString([*result, points[-1]])


def refine(package: Path):
    """Return (level, exact, display) internal arcs in EPSG:32744 and a summary."""
    owners = defaultdict(list)
    with ogr.Open(str(package), 0) as db:
        for f in db.GetLayerByName("adm3"):
            codes = (f["adm1_pcode"], f["adm2_pcode"], f["adm3_pcode"])
            for part in _shape(f).geoms:
                for ring in [part.exterior, *part.interiors]:
                    for a, b in pairwise(ring.coords):
                        owners[tuple(sorted((a, b)))].append(codes)
        centres = [
            _shape(f)
            for name in ("places", "communities", "services")
            for f in db.GetLayerByName(name)
        ]
        # Address and residential anchors are already on the metric grid.
        centres.extend(
            geo.from_wkb(bytes(f.geometry().ExportToWkb()))
            for name in ("addresses", "residential_points")
            for f in db.GetLayerByName(name)
        )

    # Each edge is shared by exactly two communes or borders the sea.
    # The first differing parent code selects its highest visible level.
    levels = {}
    for edge, sides in owners.items():
        if len(sides) == 1:
            continue
        if len(sides) != 2 or sides[0] == sides[1]:
            raise ValueError(f"Invalid administrative edge ownership at {edge}")
        levels[edge] = next(
            n for n, (left, right) in enumerate(zip(*sides), 1) if left != right
        )

    # Merge all levels together so even minor junctions split major strokes.
    # A corner can clip a yard while missing every entrance and building.
    # Preserve the whole A2 lot in its assigned commune.
    lots = map_districts.geometries("lots")
    obstacles = geo.STRtree([*geo.linestrings(list(owners)), *centres, *lots])
    arcs = geo.line_merge(geo.MultiLineString(list(levels)))
    lines = []
    for arc in geo.get_parts(arcs):
        (level,) = {levels[tuple(sorted(pair))] for pair in pairwise(arc.coords)}
        lines.append((level, arc, round_line(arc, obstacles)))
    return lines, {
        "arcs": len(lines),
        "arcs_by_level": dict(Counter(str(n) for n, _, _ in lines)),
        "shared_segments": len(levels),
        "original_km": round(sum(a.length for _, a, _ in lines) / 1000, 3),
        "refined_km": round(sum(b.length for _, _, b in lines) / 1000, 3),
        "max_shift_m": round(max(a.hausdorff_distance(b) for _, a, b in lines), 3),
    }


def bank_paths(source, lake, vertices):
    """Map original lake edges to the corresponding runs of drawn vertices."""
    xy = geo.get_coordinates(source.exterior)
    stations, _, samples = stations_for(xy)
    bank = list(lake.exterior.coords)
    if len(bank) != len(samples) + 1:
        raise ValueError("Lake station count differs from the original sampling")
    offsets = np.searchsorted(samples, stations)
    # The source admin rings and the physical shores differ in digitising precision.
    corners = {}
    for i, j in zip(*vertices.query(geo.points(xy), predicate="dwithin", distance=0.1)):
        if i in corners:
            raise ValueError("Ambiguous administrative junction on lake bank")
        corners[i] = vertices.geometries[j].coords[0]
    paths = {}
    for i, (start, end) in enumerate(pairwise(offsets)):
        if i in corners and i + 1 in corners:
            a, b = corners[i], corners[i + 1]
            paths[a, b] = bank[start : end + 1]
            paths[b, a] = paths[a, b][::-1]
    return paths


def follow_banks(package, arcs, lakes, bounds):
    """Share the drawn lake edge and its junctions without moving other strokes."""
    edges = {edge for _, source, _ in arcs for edge in pairwise(source.coords)}
    vertices = geo.STRtree(geo.points(sorted({v for edge in edges for v in edge})))
    paths = {}
    with ogr.Open(str(package), 0) as db:
        for f in db.GetLayerByName("lakes"):
            paths.update(bank_paths(_shape(f), lakes[f["name"]], vertices))
    shared = {edge: paths[edge] for edge in edges if edge in paths}
    pins = {}
    for (a, b), path in shared.items():
        pins[a], pins[b] = path[0], path[-1]
    result = []
    for level, source, display in arcs:
        corners = list(source.coords)
        if any(v in pins for v in corners):
            # round_line stays inside disjoint corner disks. Associate the drawn
            # samples with their nearest source vertex to keep every off-bank
            # curve and any coastal join intact, including on the incoming arcs.
            tree = geo.STRtree(geo.points(corners))
            samples = geo.get_coordinates(display)
            owner = tree.nearest(geo.points(samples))
            if not np.array_equal(np.unique(owner), np.arange(len(corners))) or np.any(
                np.diff(owner) < 0
            ):
                raise ValueError("Cannot identify the ordered boundary corners")
            points = []
            for i, v in enumerate(corners):
                if i and (corners[i - 1], v) in shared:
                    points.extend(shared[corners[i - 1], v][1:])
                elif v in pins:
                    points.append(pins[v])
                else:
                    points.extend(samples[owner == i])
            display = geo.LineString(points)
        result.append((level, source, display))
    network = geo.MultiLineString([g for _, _, g in result])
    if not network.is_simple or any(
        not network.relate_pattern(lake, "F**F*****") for lake in lakes.values()
    ):
        raise ValueError("A boundary crosses another stroke or enters a lake")
    bounds.update(
        bank_segments=len(shared),
        bank_km=round(sum(geo.LineString(p).length for p in shared.values()) / 1000, 3),
        refined_km=round(network.length / 1000, 3),
        max_shift_m=round(max(a.hausdorff_distance(b) for _, a, b in result), 3),
    )
    return result
