"""Short illustrated cross streets in gaps in the registered settlement fabric."""

import numpy as np
import shapely as s


URBAN = {"Urban infill", "Industrial streets", "Market streets", "Port approaches"}
MOTOR = {"road", "lane"}


def _crossings(lines, network, reach):
    """Project potential junctions across a block to a second centreline."""
    length = s.length(lines)
    # Lay stations evenly, including the middle of shorter blocks. Regional
    # roads can extend many kilometres beyond the last local building.
    counts = np.minimum(101, 2 * (length // 20).astype(int) + 1)
    source = np.repeat(np.arange(len(lines)), counts)
    station = np.arange(len(source)) - (counts.cumsum() - counts)[source] + 0.5
    station *= length[source] / counts[source]
    points = s.line_interpolate_point(lines[source], station)
    i, j = network.query(points, predicate="dwithin", distance=reach)
    valid = source[i] != j
    i, j = i[valid], j[valid]
    chords = s.shortest_line(points[i], lines[j])
    keep = s.length(chords) >= 26
    i, j, chords = i[keep], j[keep], chords[keep]
    # Meet the originating street transversely. Along-street extensions
    # between successive sections would simply redraw the existing road.
    a = s.line_interpolate_point(lines[source[i]], np.maximum(0, station[i] - 4))
    b = s.line_interpolate_point(lines[source[i]], station[i] + 4)
    tangent = s.get_coordinates(b) - s.get_coordinates(a)
    direction = s.get_coordinates(chords).reshape(-1, 2, 2)
    dot = np.sum(tangent * (direction[:, 1] - direction[:, 0]), axis=1)
    keep = np.abs(dot) <= 0.4 * np.linalg.norm(tangent, axis=1) * s.length(chords)
    return chords[keep], source[i[keep]], j[keep]


def links(lines, kinds, lots, barriers, style, population):
    """Return decorative (kind, LineString) pairs in local metres. No routing edits."""
    if len(lots) < 4 or len(lines) < 2:
        return []
    town = style in URBAN or style == "Outer neighbourhoods"
    reach = 115 if town else 76 if style in {"Farm tracks", "Irrigated plots"} else 88
    lines = np.asarray(lines)
    network = s.STRtree(lines)
    candidates, a, b = _crossings(lines, network, reach)
    kinds = np.asarray(kinds)
    clear = (kinds[a] != "jetty") & (kinds[b] != "jetty")
    # Include shoulders and a rounding allowance at the display precision.
    blocked = s.STRtree([*lots, *barriers])
    clear[blocked.query(candidates, "dwithin", distance=1.2)[0]] = False
    candidates, a, b = candidates[clear], a[clear], b[clear]
    if not len(candidates):
        return []

    # Discard corner cuts, duplicate alignments and third-street crossings.
    # Limit contact with the network to the two intersection aprons.
    ends = s.get_coordinates(candidates).reshape(-1, 2, 2)
    step = (ends[:, 1] - ends[:, 0]) / s.length(candidates)[:, None]
    middle = s.linestrings(ends + step[:, None, :] * np.array([9, -9])[None, :, None])
    clear = np.ones(len(candidates), bool)
    # A short spur can cross inside the apron. Exclude only the snapped
    # junctions themselves, with a tiny tolerance for projected coordinates.
    interior = s.linestrings(
        ends + step[:, None, :] * np.array([1e-5, -1e-5])[None, :, None]
    )
    clear[network.query(interior, "intersects")[0]] = False
    clear[network.query(middle, "dwithin", distance=7)[0]] = False
    candidates, a, b = candidates[clear], a[clear], b[clear]
    if not len(candidates):
        return []

    # Require nearby yards throughout, then favour the gaps with the most
    # frontages. This keeps a pair of regional roads from enclosing a new
    # block far out in fields, even where no explicit crop mask exists.
    yards = s.STRtree(lots)
    support = np.zeros(len(candidates), int)
    settled = np.ones(len(candidates), bool)
    for fraction in (0.15, 0.5, 0.85):
        points = s.line_interpolate_point(candidates, fraction, normalized=True)
        hits = yards.query(points, "dwithin", distance=24)[0]
        counts = np.bincount(hits, minlength=len(candidates))
        support += counts
        settled &= counts > 0

    motor = np.isin(kinds, list(MOTOR))
    wide = motor[a] & motor[b] & town & (population >= 1600)
    wide[blocked.query(candidates, "dwithin", distance=3.1)[0]] = False
    score = support + 3 * wide - s.length(candidates) / 14
    result = []
    limit = min(72, 1 + len(lots) // (85 if town else 160))
    for idx in np.argsort(-score, kind="stable"):
        if not settled[idx] or support[idx] < 6:
            continue
        line = candidates[idx]
        if result and s.dwithin(line, [x for _, x in result], 48 if town else 62).any():
            continue
        # Reserve motor connections for a subset of blocks. Keep multiple
        # nearby cuts walkable even when every gap is physically wide enough.
        lane = wide[idx] and len(result) < (limit + 1) // 2
        result.append(("lane" if lane else "path", line))
        if len(result) == limit:
            break
    return result
