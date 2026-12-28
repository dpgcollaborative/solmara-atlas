"""Spread an outer row into groups along the roads rising out of town.

The street study and register remain independently reproducible. This last
pass only re-sites detached low-rise buildings already selected for design.
All geometry calculations use local projected metres. Elevation is the same
100 m regional grid as the viewer, not a survey of individual plots.
"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import zlib

import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import map_coordinates
import shapely as s

from navaro_layout import fronts, rotate, unit
from navaro_plan import CENTRE
from settlement_plan import (
    CAPITAL,
    fixed_walks,
    metres,
    obstacles,
    polygons,
    read_tile,
    registered,
    unpack,
)


def cm(points):
    return np.rint(points * 100).astype(int).ravel().tolist()


def local_roads(d, plan):
    extra = plan.get("links", [])
    if "newStreets" in plan:
        extra = [("lane", p) for p in plan["newStreets"]] + [
            ("path", p) for p in plan["passages"]
        ]
    return np.array(
        [
            s.LineString(metres(p))
            for p in [r[2] for r in d["lines"]] + [r[1] for r in extra]
        ]
    )


def layout(d, plan):
    """Reconstruct exactly the centimetre coordinates used in the map."""
    doors = d["doors"]
    lots = polygons(d["fabric"]["lots"])
    gates = np.array([v[2][-2:] for v in doors]) / 100
    changed = np.array([m[:5] for m in plan["moves"]], int)
    i = changed[:, 0]
    b = np.array([doors[j][1] for j in i])
    xy, idx = s.get_coordinates(lots[b], return_index=True)
    u, v = changed[:, 3:].T / 1e7
    rot = np.stack([u, v, -v, u], axis=1).reshape(-1, 2, 2)
    xy = np.einsum("ni,nij->nj", xy - gates[i[idx]], rot[idx]) + changed[idx, 1:3] / 100
    lots[b] = s.set_coordinates(lots[b].copy(), np.floor(100 * xy + 0.5) / 100)
    gates[i] = changed[:, 1:3] / 100
    return lots, gates


def approaches(d, plan, gates):
    if "paths" in plan:
        return [
            s.LineString(np.vstack([gates[i], np.array(r).reshape(-1, 2) / 10000]))
            for i, r in enumerate(plan["paths"])
            if r
        ]
    return [
        *fixed_walks(d, {m[0] for m in plan["moves"]}),
        *[s.LineString(metres(m[1:3] + m[-2:])) for m in plan["moves"]],
    ]


def samples(roads, step):
    lengths = s.length(roads)
    count = np.maximum(1, np.ceil(lengths / step).astype(int))
    segment = np.repeat(np.arange(len(roads)), count)
    along = (np.arange(len(segment)) - (count.cumsum() - count)[segment] + 0.5) / count[
        segment
    ]
    return s.get_coordinates(
        s.line_interpolate_point(roads[segment], along, normalized=True)
    ), segment


def fingers(streets, houses, occupied, height, rng, reach, eligible):
    """Follow open ground beyond an existing lane. Branch lengths respond
    to relief and obstructions, and neighbouring branches must stay apart.
    """
    starts, _ = samples(streets[eligible], 13)
    # A true urban edge has homes on one side and open land on the other.
    dist, indices = houses.query(starts, 18)
    field = starts - houses.data[indices].mean(axis=1)
    good = (
        (dist[:, 0] < 53) & (dist[:, -1] < 155) & (np.linalg.norm(field, axis=1) > 18)
    )
    starts, field = starts[good], unit(field[good])
    a = np.arctan2(field[:, 1], field[:, 0])
    x = (a[:, None] + np.array([-0.91, -0.48, 0, 0.48, 0.91])).ravel()
    v = np.stack([np.cos(x), np.sin(x)], axis=1)
    starts = np.repeat(starts, 5, axis=0)
    good = houses.query(starts + v * 80)[0] > 49
    starts, v = starts[good], v[good]
    if not len(v):
        return []
    steps = 8
    drift = rng.normal(size=(len(v), steps)).cumsum(axis=1) * 0.21
    directions = unit(v[:, None, :] + drift[:, :, None] * v[:, None, ::-1] * [1, -1])
    length = reach * rng.uniform(0.31, 1, len(v))
    step = length / steps
    lines = np.round(
        starts[:, None, :]
        + np.cumsum(
            np.concatenate(
                [np.zeros((len(v), 1, 2)), directions * step[:, None, None]], axis=1
            ),
            axis=1,
        ),
        2,
    )
    grades = np.abs(np.diff(height(lines), axis=1)) / step[:, None]
    segments = s.linestrings(
        np.stack([lines[:, :-1], lines[:, 1:]], axis=2).reshape(-1, 2, 2)
    )
    stop = (grades > 0.155).ravel()
    stop[occupied.query(segments, "dwithin", distance=2.65)[0]] = True
    # The first endpoint must touch the supplying street. Exempt only
    # that junction, keeping each later segment free of other roads.
    first = lines[:, :-1].copy()
    first[:, 0] += directions[:, 0] * 3
    interior = s.linestrings(np.stack([first, lines[:, 1:]], axis=2).reshape(-1, 2, 2))
    network = s.STRtree(streets)
    stop[network.query(interior, "dwithin", distance=1.5)[0]] = True
    throat = s.linestrings(
        np.stack([lines[:, 0] + directions[:, 0] * 0.05, lines[:, 1]], axis=1)
    )
    stop[np.unique(network.query(throat, "intersects")[0]) * steps] = True
    valid = (~stop.reshape(-1, steps)).cumprod(axis=1).sum(axis=1)
    score = (
        valid**0.72
        * step**0.53
        / (1 + grades.mean(axis=1) * 3)
        * rng.uniform(0.42, 1.45, len(v))
    )
    chosen = []
    for i in np.argsort(-score, kind="stable"):
        if valid[i] * step[i] < 52:
            continue
        row = s.LineString(lines[i, : valid[i] + 1])
        if chosen and s.dwithin(row, chosen, 65).any():
            continue
        chosen.append(row)
    return chosen


def crossings(branches, roads, occupied, height, rng):
    """Continue a residential lane where a nearby one can take its traffic.
    The two supporting lanes must both survive the plot fitting pass.
    """
    if len(branches) < 2:
        return []
    network = s.STRtree([*roads, *branches])
    pairs = s.STRtree(branches).query(branches, "dwithin", distance=190).T
    spans = []
    for i, j in sorted(map(tuple, pairs)):
        if i >= j:
            continue
        left, right = branches[i], branches[j]
        for fraction in (rng.uniform(0.55, 1), 1.0, rng.uniform(0.25, 0.55)):
            a = left.interpolate(fraction, normalized=True)
            b = s.get_point(s.shortest_line(a, right), -1)
            if right.project(b) < 38 or a.distance(b) > 202:
                continue
            start, end = s.get_coordinates([a, b])
            normal = (end - start)[::-1] * [1, -1]
            t = np.linspace(0, 1, 6)[:, None]
            xy = np.round(
                start
                + (end - start) * t
                + normal * np.sin(np.pi * t) * rng.uniform(-0.14, 0.14),
                2,
            )
            line = s.LineString(xy)
            if len(occupied.query(line, "dwithin", distance=2.65)):
                continue
            if (
                np.abs(np.diff(height(xy)))
                > 0.155 * np.linalg.norm(np.diff(xy, axis=0), axis=1)
            ).any():
                continue
            # Keep the new junctions distinct and meet both streets at
            # an angle. A crossing anywhere else needs its own node.
            if any(line.distance(other) < 29 for _, _, other in spans):
                continue
            inside = np.vstack(
                [
                    line.interpolate(0.15).coords[0],
                    xy[1:-1],
                    line.interpolate(-0.15).coords[0],
                ]
            )
            if len(network.query(s.LineString(inside), "intersects")) or len(
                network.query(s.LineString(xy[1:-1]), "dwithin", distance=7)
            ):
                continue
            spans.append((i, j, line))
            break
    return spans


def orchards(moves, obstacles, roads, space, trees, rng):
    """Small groups of trees between gardens on the outskirts."""
    centres = np.asarray([m[1:3] for m in moves]) / 100
    a = rng.uniform(-np.pi, np.pi, (len(moves), 9))
    radius = rng.uniform(10, 34, a.shape)
    xy = np.round(
        centres[:, None, :]
        + radius[:, :, None] * np.stack((np.cos(a), np.sin(a)), axis=2),
        2,
    ).reshape(-1, 2)
    points = s.points(xy)
    crowns = rng.uniform(1.7, 3.8, len(points))
    ok = np.ones(len(points), bool)
    for index, gap in [(obstacles, 0.45), (roads, 3.3), (s.STRtree(space), 0.4)]:
        ok[index.query(points, "dwithin", distance=crowns + gap)[0]] = False
    if len(trees):
        distance, idx = cKDTree(trees[:, :2]).query(xy)
        ok &= distance > crowns + trees[idx, 2]
    selected = []
    # Thin close pairs to leave irregular clumps rather than a hedge.
    candidates = np.flatnonzero(ok)
    close = cKDTree(xy[candidates]).query_pairs(4.5, output_type="ndarray")
    ok[candidates[close[:, 1]]] = False
    for point, r in zip(xy[ok], crowns[ok]):
        selected.append([*cm(point), int(round(r * 100))])
    return selected


def disperse(d, plan, reserved, height, reach):
    lots, gates = layout(d, plan)
    streets = local_roads(d, plan)
    doors = d["doors"]
    houses = cKDTree(gates)
    # Only small, single-entrance homes. The optional block comparison,
    # high-density buildings, public counters and compounds keep their sites.
    ids = np.array(
        [
            i
            for i, *_ in plan["moves"]
            if d["buildings"][doors[i][1]][2] <= 2
            and d["fabric"]["profiles"][doors[i][1]][1]
            in {
                "house",
                "farmhouse",
                "terrace house",
                "courtyard house",
                "coastal house",
            }
            and len(doors[i][2]) == 4
            and not doors[i][3]
            and doors[i][4] not in {"D-0649-264359", "D-0012-179826"}
        ],
        int,
    )
    if d["id"] == CAPITAL:
        # Preserve the measured Old Olive comparison at both layouts.
        ids = ids[np.max(np.abs(gates[ids] + d["origin"] - CENTRE), axis=1) > 800]
    if len(ids) < 6:
        return
    buildings = [doors[i][1] for i in ids]
    old = np.array([doors[i][2] for i in ids]) / 100
    rings = [metres(d["fabric"]["lots"][b]) for b in buildings]
    faces = fronts(
        [metres(d["buildings"][b][0]) for b in buildings],
        old[:, :2],
        old[:, 2:],
        polygons([d["fabric"]["lots"][b] for b in buildings]),
    )
    rng = np.random.default_rng(zlib.crc32(d["id"].encode()))
    # Keep private walks reserved even if an adjacent house moves later.
    local = streets[: len(d["lines"])]
    obstacles = s.STRtree(
        [*reserved, *lots, *approaches(d, plan, gates), *streets[len(local) :]]
    )
    eligible = np.array([line[0] != "jetty" for line in d["lines"]], bool)
    if not eligible.any():
        return
    branches = fingers(local, houses, obstacles, height, rng, reach, eligible)
    spans = crossings(branches, local, obstacles, height, rng)
    lanes = [*local, *branches, *[r for _, _, r in spans]]
    all_roads = s.STRtree([*streets, *lanes[len(local) :]])
    foot, road = samples(np.asarray(lanes), 20)
    dist = houses.query(foot)[0]
    # Field boundaries and the terrain set the end of the last row.
    mask = (dist > 17) & (dist < reach) & (height(foot) > 0)
    mask[obstacles.query(s.points(foot), "dwithin", distance=2.5)[0]] = False
    foot, road, distance = foot[mask], road[mask], dist[mask]
    if not len(foot):
        return
    nearby = np.asarray(lanes)[road]
    along = s.line_locate_point(nearby, s.points(foot))
    b = s.get_coordinates(s.line_interpolate_point(nearby, along + 1))
    a = s.get_coordinates(s.line_interpolate_point(nearby, np.maximum(0, along - 1)))
    normal = unit(b - a)[:, ::-1] * [1, -1]
    pool = cKDTree(gates[ids])
    # Sporadic gaps between the groups grow larger at the far ends.
    occupied = []
    used = set()
    by_road = {}
    scores = (distance + rng.uniform(-50, 50, len(foot))) * np.where(
        road < len(local), 1.25, 1
    )
    for k in np.argsort(-scores, kind="stable"):
        if rng.random() < distance[k] / reach * 0.24:
            continue
        point = np.round(foot[k], 2)
        section = road[k]
        if section < len(local) and d["lines"][section][0] == "jetty":
            continue
        # The local street can be represented by a separate centreline in
        # the overview. At each new gate meet only the local alignment.
        if lanes[section].distance(s.Point(point)) >= 0.008:
            continue
        for sign in rng.permutation([-1, 1]):
            if rng.random() < 0.12 + 0.49 * distance[k] / reach:
                continue
            inward = normal[k] * sign
            gate = np.round(point + inward * rng.uniform(6, 10), 2)
            step = s.LineString([point, gate])
            if len(obstacles.query(step, "dwithin", distance=0.4)):
                continue
            if len(
                all_roads.query(
                    s.LineString([point + inward * 0.05, gate]), "intersects"
                )
            ):
                continue
            around = gate + inward * 9
            terrain = height(around + np.array([[12, 0], [-12, 0], [0, 12], [0, -12]]))
            if np.hypot(*(terrain[::2] - terrain[1::2])) > 4.2:
                continue
            # Fit to the same part of town, leaving the denser centre intact.
            candidates = pool.query(around, 24, distance_upper_bound=reach + 60)[1]
            for j in candidates:
                if j >= len(ids):
                    break
                if j in used:
                    continue
                if np.linalg.norm(old[j, 2:] - gate) > reach + 65:
                    continue
                u, v = np.rint(rotate(faces[j], inward)[0] * 1e7).astype(int)
                matrix = np.array([[u, v], [-v, u]]) / 1e7
                xy = (rings[j] - old[j, 2:]) @ matrix + gate
                plot = s.Polygon(np.floor(xy * 100 + 0.5) / 100)
                if (
                    not plot.is_valid
                    or len(obstacles.query(plot, "dwithin", distance=0.4))
                    or len(all_roads.query(plot, "dwithin", distance=3.5))
                    or s.LineString([point, gate - 0.06 * inward]).intersects(plot)
                ):
                    continue
                if any(
                    s.dwithin(plot, z, 0.45) or s.dwithin(step, z, 0.45)
                    for z in recent(occupied, gate)
                ):
                    continue
                by_road.setdefault(section, []).append(
                    ([int(ids[j]), *cm(gate), int(u), int(v), *cm(point)], plot, step)
                )
                occupied.append((gate, s.union(plot, step)))
                used.add(j)
                break
    links = []
    moves = []
    space = []
    lived_in = {j for j, rows in by_road.items() if len(rows) >= 2}
    for j, p in enumerate(lanes):
        rows = by_road.get(j, [])
        if j >= len(local):
            cross = j - len(local) - len(branches)
            if cross >= 0:
                a, b, _ = spans[cross]
                if not {len(local) + a, len(local) + b} <= lived_in:
                    continue
            elif j not in lived_in:
                continue
            links.append(
                [
                    "lane" if len(rows) >= 4 or cross >= 0 else "path",
                    cm(s.get_coordinates(p)),
                ]
            )
            space.append(p.buffer(3.1))
        for move, plot, step in rows:
            moves.append(move)
            space.extend([plot, step.buffer(0.8)])
    if not moves:
        return
    # Thin only canopies that would now sit under eaves or on the new lanes.
    if "trees" in plan:
        trees = np.array(plan["trees"]) / 100
    else:
        trees = np.array([row[:3] for row in d["fabric"]["trees"]], float).reshape(
            -1, 3
        )
        trees = trees[np.delete(np.arange(len(trees)), plan["thin"])]
        trees[:, :2] -= d["origin"]
    conflicts = (
        []
        if not len(trees)
        else np.unique(
            s.STRtree(space).query(
                s.points(trees[:, :2]), "dwithin", distance=trees[:, 2] + 0.2
            )[0]
        ).tolist()
    )
    fringe = s.total_bounds(space) + np.tile(d["origin"], 2)
    return dict(
        moves=moves,
        links=links,
        thin=conflicts,
        trees=orchards(moves, obstacles, all_roads, space, trees, rng),
        bounds=fringe.round(2).tolist(),
    ), space


def recent(occupied, gate):
    for (x, y), z in occupied:
        if abs(x - gate[0]) < 65 and abs(y - gate[1]) < 65:
            yield z


def final_planting(output, origins, accepted):
    """A later settlement's plots and links take priority over scenery."""
    developments = s.STRtree(s.get_parts(accepted))
    for key, edge in output.items():
        if not edge["trees"]:
            continue
        trees = np.asarray(edge["trees"]) / 100
        clashes = developments.query(
            s.points(trees[:, :2] + origins[key]), "dwithin", distance=trees[:, 2] + 0.2
        )[0]
        if len(clashes):
            drop = set(clashes)
            edge["trees"] = [t for i, t in enumerate(edge["trees"]) if i not in drop]


def develop(folder, path, only):
    overview, edition = read_tile(folder, "overview")
    chart = json.loads(unpack(overview["overview"]))
    dem = overview["dem"]
    z = (
        np.frombuffer(unpack(overview["grid"]), dtype="<i2")
        .reshape(dem["height"], dem["width"])
        .astype(float)
    )
    chart["regions"] = {
        r["id"]: s.union_all([s.make_valid(s.Polygon(ring)) for ring in r["rings"]])
        for r in chart["regions"]
    }
    chart["coast"] = s.union_all(
        [s.make_valid(s.Polygon(i["xy"])) for i in chart["islands"]]
    )
    chart["network"] = s.STRtree(
        [
            s.LineString(r["xy"]).buffer(4 if r["type"] == "main road" else 2)
            for r in chart["roads"]
        ]
    )
    world = [
        *chart["network"].geometries,
        *[s.LineString(r["xy"]).buffer(16) for r in chart["rivers"]],
        *[s.Polygon(r["xy"]) for r in chart["lakes"] + chart["fields"]],
        *[s.Point(a["xy"]).buffer(6) for a in chart["sites"]],
        s.LineString(overview["capital"]["walk"]["xy"]).buffer(2),
    ]
    baseline = path.read_bytes()
    plans = json.loads(gzip.decompress(baseline))
    ranges = []
    owners = []
    for p in chart["places"]:
        key = p["id"]
        encoded, e = read_tile(folder, key)
        if e != edition:
            raise ValueError("Mixed inputs")
        d = json.loads(unpack(encoded))
        if "fronts" in d["fabric"] or "edge" in d["fabric"]:
            raise ValueError("Supply the raw street inputs")
        delta = np.tile(d["origin"], 2)
        plan = d["fabric"].get("plan") or plans[key]
        if plan["moves"]:
            lots, gates = layout(d, plan)
        else:
            lots = polygons(d["fabric"]["lots"])
            gates = np.array([v[2][-2:] for v in d["doors"]]) / 100
        bounds = s.bounds(lots) + delta
        ranges.extend(s.box(*(bounds + [-8, -8, 8, 8]).T))
        ranges.extend(s.transform(local_roads(d, plan), lambda xy: xy + d["origin"]))
        # A long shared tail may run into another settlement's outskirts.
        # Reserve it even if its own gate will move later in this pass.
        walks = approaches(d, plan, gates)
        if walks:
            ranges.extend(s.transform(walks, lambda xy: xy + d["origin"]))
        owners.extend([key] * (len(ranges) - len(owners)))
    protected = s.STRtree(world)
    other = s.STRtree(ranges)
    owners = np.array(owners)
    output = {}
    accepted = []
    origins = {}
    for p in sorted(chart["places"], key=lambda p: -p["residents"]):
        key = p["id"]
        if only and key not in only:
            continue
        tile = unpack(read_tile(folder, key)[0])
        d = json.loads(tile)
        plan = d["fabric"].get("plan") or plans[key]
        if len(d["doors"]) < 160 or len(plan["moves"]) < 24:
            continue
        if key != CAPITAL and plan["source"] != hashlib.sha256(tile).hexdigest():
            raise ValueError(key)
        origin = np.asarray(d["origin"])
        reach = min(350, 85 + len(d["doors"]) ** 0.5 * 2.7)
        clip = s.box(*(np.array(d["bounds"]) + [-520, -520, 520, 520]))
        near = other.query(clip)
        blockers = [
            *other.geometries[near[owners[near] != key]],
            *protected.geometries[protected.query(clip)],
            *[f for f in accepted if f.intersects(clip)],
        ]
        foreign = s.transform(blockers, lambda xy: xy - origin)
        raw = registered(key)
        barriers = obstacles(raw, d, chart, p, foreign)
        land = chart["regions"][p["communeId"]].intersection(chart["coast"])
        barriers.append(s.transform(clip.difference(land), lambda xy: xy - origin))
        if key == CAPITAL:
            barriers.append(
                s.box(*np.tile(CENTRE - origin, 2) + np.array([-800, -800, 800, 800]))
            )
            barriers.extend(
                s.Polygon(metres(r))
                for r in plan["lawns"]
                + plan["courts"]
                + [r for _, r in plan["gardens"]]
            )
            barriers.extend(s.LineString(metres(r)) for r in plan["courtLinks"])

        def height(xy):
            uv = (xy + origin - [dem["left"], dem["top"]]) / [
                dem["step"],
                -dem["step"],
            ] - 0.5
            return map_coordinates(
                z, np.moveaxis(uv[..., ::-1], -1, 0), order=1, cval=-100
            )

        result = disperse(d, plan, barriers, height, reach)
        if not result:
            continue
        edge, used = result
        edge["source"] = hashlib.sha256(tile).hexdigest()
        output[key] = edge
        origins[key] = origin
        accepted.append(s.transform(s.GeometryCollection(used), lambda xy: xy + origin))
        if key == CAPITAL or only or len(output) % 25 == 0:
            print(p["name"], len(edge["moves"]), len(edge["links"]), flush=True)
    final_planting(output, origins, accepted)
    print(
        "Edges",
        len(output),
        "homes",
        sum(len(p["moves"]) for p in output.values()),
        "links",
        sum(len(p["links"]) for p in output.values()),
        flush=True,
    )
    return dict(fronts=hashlib.sha256(baseline).hexdigest(), places=output)


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("tiles", type=Path)
    cmd.add_argument("fronts", type=Path)
    cmd.add_argument("output", type=Path)
    cmd.add_argument("--only", nargs="+")
    a = cmd.parse_args()
    result = develop(a.tiles, a.fronts, a.only)
    with a.output.open("xb") as fp:
        fp.write(
            gzip.compress(
                json.dumps(result, sort_keys=True, separators=(",", ":")).encode(),
                mtime=0,
            )
        )
