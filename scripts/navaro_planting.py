"""Planting for a proposed street plan, independent of the registered parks."""

import numpy as np
import shapely as s
from scipy.spatial import cKDTree


def _stations(lines, index, along):
    roads = lines[index]
    location = s.line_interpolate_point(roads, along)
    xy = s.get_coordinates(location)
    delta = s.get_coordinates(s.line_interpolate_point(roads, along + 1)) - xy
    direction = delta / np.maximum(1e-8, np.linalg.norm(delta, axis=1)[:, None])
    return xy, direction, np.column_stack([-direction[:, 1], direction[:, 0]])


def _spaced(xy, gap):
    """Keep the first eligible site in street order within each spacing."""
    if not len(xy):
        return []
    neighbours = cKDTree(xy).query_ball_point(xy, gap)
    used = np.zeros(len(xy), bool)
    kept = []
    for i, near in enumerate(neighbours):
        if not used[i]:
            used[near] = True
            kept.append(i)
    return kept


def _lawns(lines, lengths, width, homes, district, clear):
    # A chamfered corner keeps a small lawn legible beside the turn into a
    # court. Require nearby gates on the block so the verge stays rural beyond it.
    index = np.repeat(np.flatnonzero(lengths >= 24), 2)
    if not len(index):
        return [], []
    at = np.where(index % 2, lengths[index] - 12, 12)
    xy, u, v = _stations(lines, index, at)
    v[1::2] *= -1
    dist, nearest = homes.query(xy, k=2)
    kind = district[nearest[:, 0]]
    spacious = (kind == "courts") | (kind == "hills")
    depth = np.where(spacious, 10, 8)
    length = np.where(spacious, 14, 11)
    centre = xy + v * (width[index] + 1 + depth / 2)[:, None]
    corners = np.array(
        [
            [-0.5, -0.3],
            [-0.34, -0.5],
            [0.34, -0.5],
            [0.5, -0.3],
            [0.5, 0.3],
            [0.34, 0.5],
            [-0.34, 0.5],
            [-0.5, 0.3],
        ]
    )
    footprints = (
        centre[:, None]
        + corners[None, :, :1] * (u * length[:, None])[:, None]
        + corners[None, :, 1:] * (v * depth[:, None])[:, None]
    )
    shapes = s.polygons(np.round(footprints, 2))
    nearby = (dist[:, 1] < 38) & (s.area(shapes) > 40) & s.is_valid(shapes)
    candidates = np.flatnonzero(nearby & clear(shapes, 0))
    keep = candidates[_spaced(centre[candidates], 124)]
    greens = shapes[keep].tolist()
    trees = []
    for i in keep:
        # Keep a pair of full crowns within the lawn, leaving its centre open.
        for side, radius in [(-1, 2.2), (1, 1.6)]:
            p = centre[i] + side * (u[i] * 2.7 + v[i] * 0.7)
            trees.append([*np.round(p, 2).tolist(), radius])
    return trees, greens


def _avenues(lines, lengths, width, homes, district, clear, lawns):
    # Use a five-metre beat along the actual centreline. Paired civic rows,
    # staggered residential shade, small groups at the courts and in the hills,
    # and a light single row at the port leave deliberate breaks between runs.
    count = np.maximum(0, ((lengths - 9) // 5).astype(int))
    index = np.repeat(np.arange(len(count)), count)
    if not len(index):
        return []
    step = np.arange(len(index)) - np.repeat(np.cumsum(count) - count, count)
    at = (lengths[index] - 5 * (count[index] - 1)) / 2 + 5 * step
    xy, _, v = _stations(lines, index, at)
    distance, nearest = homes.query(xy)
    kind = district[nearest]
    # Alternate the planted verge by group on a hill or court. On residential
    # streets plant opposite sides in turn and leave a larger gap for entries.
    group = np.where(kind == "hills", step // 9, step // 7)
    group = np.where(kind == "port", 0, group)
    phase = np.where(kind == "residential", step, group)
    side = np.where((phase + index) % 2, 1, -1)
    civic = (kind == "civic") & (step % 2 == 0)
    plant = (
        civic
        | ((kind == "port") & (step % 3 == 0))
        | ((kind == "residential") & ((step + index) % 5 < 2))
        | ((kind == "courts") & (step % 7 < 2))
        | ((kind == "hills") & (step % 9 < 3))
    )
    primary = np.flatnonzero(plant & (distance < 37))
    paired = primary[civic[primary]]
    take = np.r_[primary, paired]
    side = np.r_[side[primary], -side[paired]]
    radius = np.select(
        [kind == "port", civic, kind == "courts", kind == "hills"],
        [1.4, 2.2, 1.8, 2.1],
        default=1.6,
    )[take]
    offset = width[index[take]] + radius + 0.42
    centre = np.round(xy[take] + (side * offset)[:, None] * v[take], 2)
    points = s.points(centre)
    free = clear(points, radius)
    if lawns:
        i, _ = s.STRtree(lawns).query(
            points, predicate="dwithin", distance=radius + 0.3
        )
        free[i] = False
    candidates = np.flatnonzero(free)
    # Retain groups at 5 m intervals, with clearance between 2.2 m crowns.
    keep = candidates[_spaced(centre[candidates], 4.8)]
    return np.column_stack([centre[keep], radius[keep]]).tolist()


def planting(city, lots, gates, lanes, paths):
    """Return full tree crowns [east, north, radius] and compact lawn polygons.

    All measures are in metres. Reserve existing park grounds, sensitive sites,
    the guide walk, water and neighbouring settlements through City.exclusions.
    The existing lanes come first, followed by any shared street proposals.
    """
    if not len(lanes) or not len(gates):
        return [], []
    lines = np.asarray(lanes)
    width = np.full(len(lines), 3.05)
    width[: len(city.types)] = np.select(
        [city.types == "road", city.types == "lane"], [4.6, 3.05], default=1.5
    )
    walks = [s.LineString(p) for p in paths if len(p) > 1]
    margins = [
        (s.STRtree([*lots, *city.exclusions]), 0.3),
        (s.STRtree(walks), 1.1),
        (s.STRtree([city.land.boundary]), 0.3),
    ]
    for gap in np.unique(width):
        margins.append((s.STRtree(lines[width == gap]), gap))

    def clear(shapes, radius):
        # Distance from a point to the exact obstacle protects the whole
        # circular crown, even at concave edges and between sampled vertices.
        ok = s.contains(city.land, shapes)
        for tree, gap in margins:
            i, _ = tree.query(shapes, predicate="dwithin", distance=radius + gap)
            ok[i] = False
        return ok

    args = lines, s.length(lines), width, cKDTree(gates), city.district, clear
    trees, greens = _lawns(*args)
    trees.extend(_avenues(*args, greens))
    return trees, greens


def shared_courts(lots, gates, face, character, paths, roads, land, avoid):
    """Mark small paved clearings shared by at least three inward-looking gates.

    Use the gaps people already approach. The surface adds no public right
    of way. A gate across a street cannot count toward another block.
    """
    if len(gates) < 3:
        return [], []
    candidates = np.flatnonzero((character == "courts") | (character == "hills"))
    if not len(candidates):
        return [], []
    neighbours = cKDTree(gates)
    _, near = neighbours.query(gates[candidates], k=min(len(gates), 7))
    midpoints = (gates[candidates, None] + gates[near[:, 1:]]) / 2
    centres = np.unique(
        np.vstack([midpoints.reshape(-1, 2), gates[near[:, :3]].mean(axis=1)]).round(2),
        axis=0,
    )
    points = s.points(centres)
    boundaries = s.STRtree([*lots, *avoid, land.boundary])
    paved = s.STRtree(roads)
    clearance = s.distance(points, boundaries.geometries[boundaries.nearest(points)])
    kerb = s.distance(points, paved.geometries[paved.nearest(points)])
    radius = np.minimum(6.1, np.minimum(clearance - 0.45, kerb - 3.5))
    valid = (radius >= 2.9) & s.contains(land, points)
    centres = centres[valid]
    radius = radius[valid]
    if not len(centres):
        return [], []
    dist, g = neighbours.query(centres, k=min(len(gates), 8))
    # Consider only front gates in the same open space, with an existing
    # entrance path on or alongside the proposed paving.
    facing = np.sum((gates[g] - centres[:, None]) * face[g], axis=2) > 0.12 * dist
    row, col = np.where((dist <= 17) & facing)
    door = g[row, col]
    if not len(row):
        return [], []
    # End the paving just outside the gate. Check the same centimetre
    # coordinates the map will show, including awkward oblique corners.
    towards = centres[row] - gates[door]
    tips = gates[door] + towards * (0.08 / np.maximum(0.08, dist[row, col]))[:, None]
    spokes = s.linestrings(np.round(np.stack([centres[row], tips], axis=1), 2))
    ok = np.ones(len(row), dtype=bool)
    ok[boundaries.query(spokes, predicate="intersects")[0]] = False
    ok[paved.query(spokes, predicate="intersects")[0]] = False
    legs = np.asarray(
        [
            s.LineString(paths[i]) if len(paths[i]) >= 2 else s.Point(gates[i])
            for i in door
        ]
    )
    ok &= s.distance(legs, s.points(centres[row])) <= radius[row] + 3.5
    count = np.bincount(row[ok], minlength=len(centres))
    ids = np.flatnonzero(count >= 3)
    if not len(ids):
        return [], []
    ids = ids[np.argsort(-count[ids] * 4 - radius[ids], kind="stable")]
    ids = ids[_spaced(centres[ids], 34)]
    angles = np.arange(8) * np.pi / 4 + np.pi / 8
    outline = np.column_stack([np.cos(angles), np.sin(angles)])
    courts = s.polygons(
        np.round(centres[ids, None] + outline[None] * radius[ids, None, None], 2)
    ).tolist()
    return courts, spokes[ok & np.isin(row, ids)].tolist()
