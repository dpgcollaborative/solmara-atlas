"""Six fictional G2 pedestrian studies in EPSG:32744. No edits to the register."""

import csv
import gzip
import json
import math
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
import shapely as sh
from shapely.ops import substring

from address_build import projected
from growth_build import read
from map_districts import shapes
from mobility_terrain import Terrain

ROOT = Path(__file__).resolve().parents[1] / "data/reference"
ORVAN, TAMVA, ARNYR, PYR, MARINDI, NAVARO = (
    "ST-0904",
    "LC-040305-05",
    "ST-0905",
    "ST-0739",
    "ST-0516",
    "ST-0649",
)
PILOTS = {
    ORVAN: (
        "Orvan",
        "Garden steps",
        "A longer turn",
        "Build a level turn and two graded runs beside the garden steps.",
    ),
    TAMVA: (
        "Tamva",
        "The only way out",
        "Stabilise the trail",
        "Test a drained, retained section at the simulated slide. The journey still takes several kilometres.",
    ),
    ARNYR: (
        "Arnyr",
        "Clinic on the ridge",
        "Regrade the entry",
        "Test a level approach and widened gate to the visiting clinic.",
    ),
    PYR: (
        "Pyr Village",
        "From shore to deck",
        "Renew the deck",
        "Fit a wider, firm deck with rails. Storm closure stays in force. Boarding and sailing are outside this model.",
    ),
    MARINDI: (
        "Marindi",
        "Market day",
        "Drop the kerb",
        "Remove a simulated lip at the south door. Follow the first contact with Market Square.",
    ),
    NAVARO: (
        "Navaro",
        "The last turn",
        "Clear the entrance",
        "Test a wider, drained entrance at the welfare office. The hospital is a separate destination.",
    ),
}
FACILITIES = {
    ARNYR: [("D-0905-16588", "Visiting clinic")],
    PYR: [("D-0739-16477", "Pyr Nursing Station")],
    MARINDI: [
        ("D-0516-10948", "Market Square · south door"),
        ("D-0516-10749", "Community health centre"),
    ],
    NAVARO: [
        ("D-0649-14547", "District welfare office"),
        ("D-0649-14901", "Referral hospital"),
    ],
}
TRAIL = "NP-LC-040305-05-7848828998e157f5"


def split_pairs(lines, skip_first=False):
    coords, index = sh.get_coordinates(lines, return_index=True)
    mask = index[:-1] == index[1:]
    if skip_first:
        mask[0] = False
        mask[1:] &= index[:-2] == index[1:-1]
    return np.stack((coords[:-1][mask], coords[1:][mask]), axis=1)


def unique_pairs(values):
    values = np.sort(values, axis=1)
    values = values[values[:, 0] != values[:, 1]]
    return np.unique(values, axis=0)


def node_lines(lines):
    """Node exact intersections on a 1 mm grid. Collapse only near-coincident vertices."""
    network = sh.get_parts(sh.union_all(lines, grid_size=0.001))
    vertices = split_pairs(network).reshape(-1, 2)
    xy, idx = np.unique(vertices, return_inverse=True, axis=0)
    nearby = cKDTree(xy).query_pairs(0.012, output_type="ndarray")
    if len(nearby):
        links = csr_matrix((np.ones(len(nearby)), nearby.T), shape=(len(xy), len(xy)))
        _, groups = connected_components(links, directed=False)
        _, starts = np.unique(groups, return_index=True)
        xy, idx = xy[starts], groups[idx]
    return xy, unique_pairs(idx.reshape(-1, 2))


def source_data(key):
    db = read(ROOT / "addresses/addresses.gpkg")
    nat = read(ROOT / "solmara.gpkg")

    def query(table):
        return list(
            db.execute(f"SELECT * FROM {table} WHERE place_id=? ORDER BY id", (key,))
        )

    doors = {r["id"]: r for r in query("doors")}
    lanes = query("lanes")
    paths = query("walks")
    ids = [r["door_id"] for r in paths]
    if set(ids) != doors.keys() or len(ids) != len(doors):
        raise ValueError("Missing or repeated walk")
    with gzip.open(ROOT / "walks/effective.csv.gz", "rt") as f:
        effective = {r["door_id"]: r for r in csv.DictReader(f) if r["place_id"] == key}
    walks = shapes(r["geom"] for r in paths)
    if key == MARINDI:
        with (ROOT / "walks/market_joins.csv").open() as f:
            joins = list(csv.DictReader(f))
        if len(joins) != 10:
            raise ValueError("Market contact inventory changed")
        for join in joins:
            i = ids.index(join["door_id"])
            end = sh.Point(float(join["easting"]), float(join["northing"]))
            tail = sh.LineString(walks[i].coords[1:])
            if tail.distance(end) > 0.001:
                raise ValueError("Market join off walk")
            clipped = substring(tail, 0, tail.project(end))
            walks[i] = sh.LineString([walks[i].coords[0], *clipped.coords])
    lengths = np.array([float(effective[i]["effective_m"]) for i in ids])
    if not np.allclose(sh.length(walks), lengths, rtol=0, atol=0.011):
        raise ValueError("Wrong walk length")
    starts = sh.get_coordinates(sh.get_point(walks, 0))
    gates = sh.get_coordinates(sh.get_point(walks, 1))
    if (
        sh.distance(sh.points(starts), shapes(doors[i]["geom"] for i in ids)).max()
        > 0.001
    ):
        raise ValueError("Door off walk")
    # Millions of tail vertices reuse the same local paths. Deduplicate before noding.
    chunks = []
    for offset in range(0, len(walks), 2000):
        segments = split_pairs(walks[offset : offset + 2000], True)
        chunks.append(np.unique(np.round(segments.reshape(-1, 4), 3), axis=0))
    pairs = np.unique(np.vstack(chunks), axis=0).reshape(-1, 2, 2)
    tails = sh.linestrings(pairs[np.any(pairs[:, 0] != pairs[:, 1], axis=1)])
    local = shapes(r["geom"] for r in lanes)
    bbox = sh.box(*sh.total_bounds(np.r_[local, walks])).buffer(280).envelope
    roads = {}
    for r, line in projected(nat, "net_edges"):
        if r["kind"] in ("ferry", "approach") or r["dry_walk_min"] is None:
            continue
        if key == TAMVA:
            if r["id"] != TRAIL:
                continue
        else:
            if not line.intersects(bbox):
                continue
            line = line.intersection(bbox)
        roads[r["id"]] = (r["class"], line, r["name"])
    peaks = shapes(r["geom"] for r in lanes)
    sources = {
        **roads,
        **{r["id"]: (r["kind"], g, r["name"]) for r, g in zip(lanes, peaks)},
    }
    buildings = query("structures")
    db.close()
    nat.close()
    return ids, doors, starts, gates, tails, sources, buildings


def topology(key, spec):
    ids, doors, starts, gates, tails, sources, buildings = source_data(key)
    geometry = [v[1] for v in sources.values()]
    anchor = None
    if spec.get("stair"):
        bank = spec["stair"]
        line = sources[bank["lane"]][1]
        station = bank["station_m"]
        anchor = sh.get_coordinates(
            sh.line_interpolate_point(line, [station - 2, station + 2])
        )
        geometry.append(sh.LineString(anchor))
    xy, pairs = node_lines(np.r_[geometry, tails])
    tree = cKDTree(xy)
    dist, gi = tree.query(gates)
    if dist.max() > 0.04:
        raise ValueError((key, "gate displacement", dist.max()))
    # Exclude isolated drawing fragments without any attached doors.
    components = connected_components(
        csr_matrix((np.ones(len(pairs)), pairs.T), shape=(len(xy), len(xy))),
        directed=False,
    )[1]
    keep = np.isin(components, components[gi])
    pairs = pairs[keep[pairs[:, 0]]]
    remap = keep.cumsum() - 1
    xy, pairs, gi = xy[keep], remap[pairs], remap[gi]
    # Source priority is national network, then named local ways, then shared walk tails.
    names = list(sources)
    midpoint = sh.points(xy[pairs].mean(axis=1))
    left, right = sh.STRtree(geometry[: len(names)]).query(
        midpoint, predicate="dwithin", distance=0.014
    )
    index = np.full(len(pairs), len(names))
    np.minimum.at(index, left, right)
    names.append("")
    sources[""] = ("approach", None, "")
    source = np.asarray(names, dtype=object)[index]
    flight = None
    if anchor is not None:
        gap, ab = cKDTree(xy).query(anchor)
        if max(gap) > 0.03:
            raise ValueError("Stair endpoints missing")
        a, b = ab
        axis = sh.LineString(xy[ab])
        inside = sh.distance(sh.points(xy), axis) < 0.025
        internal = inside[pairs].all(axis=1)
        # Preserve any true side access. Never silently disconnect a gate.
        inside[ab] = False
        if inside[gi].any() or inside[pairs[~internal]].any():
            raise ValueError((key, "Side access at flight", xy[inside]))
        pairs = np.vstack([pairs[~internal], ab])
        source = np.append(source[~internal], spec["stair"]["lane"])
        flight = (int(a), int(b))
    return ids, doors, starts, gi, xy, pairs, source, sources, flight, buildings


def finite(number, places=4):
    return round(float(number), places) if np.isfinite(number) else None


def subdivide(xy, pairs, source, spacing, flight):
    lengths = np.linalg.norm(xy[pairs[:, 1]] - xy[pairs[:, 0]], axis=1)
    if flight:
        lengths[np.all(pairs == flight, axis=1)] = 0
    long = np.flatnonzero(lengths > spacing)
    points = xy.tolist()
    extra = []
    links = []
    for i in long:
        a, b = pairs[i]
        n = math.ceil(lengths[i] / spacing)
        cut = np.linspace(xy[a], xy[b], n + 1)[1:-1]
        nodes = [a, *range(len(points), len(points) + len(cut)), b]
        extra.extend(zip(nodes, nodes[1:]))
        links.extend([source[i]] * n)
        points.extend(cut.tolist())
    if not extra:
        return xy, pairs, source
    return (
        np.array(points),
        np.vstack([np.delete(pairs, long, axis=0), extra]),
        np.r_[np.delete(source, long), links],
    )


def link(
    data,
    a,
    b,
    kind,
    ref,
    width,
    steps=0,
    surface=1,
    cross=1.5,
    rail=0,
    hazard=0,
    phase=0,
):
    x, y, z = data["nodes"][a]
    u, v, w = data["nodes"][b]
    plan = math.hypot(u - x, v - y)
    dz = None if z is None or w is None else w - z
    if plan <= 0:
        raise ValueError(f"{ref} has no horizontal run")
    grade = finite(100 * dz / plan) if dz is not None else None
    length = plan + abs(dz or 0) if steps > 0 else math.hypot(plan, dz or 0)
    data["edges"].append(
        [
            int(a),
            int(b),
            kind,
            ref,
            round(length, 5),
            grade,
            width,
            steps,
            surface,
            cross,
            rail,
            hazard,
            phase,
        ]
    )


def turn(data, a, b, xy, buildings, pairs):
    """Two inclined runs connected by a level return. Keep both stair landings."""
    n = np.diff(xy[[a, b]], axis=0)[0][::-1] * [1, -1]
    normal = n / np.linalg.norm(n)
    z, w = (data["nodes"][i][2] for i in (a, b))
    # 8.3 m runs, level connectors 1.8 m long at each end.
    near, far = [xy[[a, b]] + normal * d for d in (1.8, 10.1)]
    line = sh.LineString([xy[a], far[0], far[1], xy[b]])
    if sh.distance(line, shapes(r["geom"] for r in buildings)).min() < 1.2:
        raise ValueError("Proposed turn crosses a building")
    cuts = sh.intersection(sh.linestrings(xy[pairs]), line)
    if any(
        not sh.MultiPoint(xy[[a, b]]).buffer(0.001).covers(g)
        for g in cuts[~sh.is_empty(cuts)]
    ):
        raise ValueError("Proposed turn conflicts with another path")
    mid = round((z + w) / 2, 5)
    nodes = [a]
    for coord, level in [(near[0], z), (far[0], mid), (far[1], mid), (near[1], w)]:
        nodes.append(len(data["nodes"]))
        data["nodes"].append([*coord.tolist(), level])
    nodes.append(b)
    for i, (left, right) in enumerate(zip(nodes, nodes[1:])):
        ramp = i in (1, 3)
        link(
            data,
            left,
            right,
            "ramp" if ramp else "landing",
            "Garden turn",
            1.35 if ramp else 1.8,
            rail=1,
            phase=2,
        )


def clearance(data, buildings):
    """Conservative symmetric half-width to the nearest other structure."""
    xy = np.asarray(data["nodes"])[:, :2]
    lines = sh.linestrings(xy[np.array([e[:2] for e in data["edges"]])])
    roofs = shapes(r["geom"] for r in buildings)
    own = {d[1]: d[-1] for d in data["doors"]}
    i, j = sh.STRtree(roofs).query(lines, predicate="dwithin", distance=0.91)
    cap = np.full(len(lines), np.inf)
    other = np.array(
        [own.get(data["edges"][a][3]) != buildings[b]["id"] for a, b in zip(i, j)], bool
    )
    np.minimum.at(cap, i[other], 2 * sh.distance(lines[i[other]], roofs[j[other]]))
    data["narrowed"] = []
    for k in np.flatnonzero(np.isfinite(cap)):
        e = data["edges"][k]
        if e[6] is not None and e[6] > cap[k]:
            e[6] = math.floor(cap[k] * 1000) / 1000
            data["narrowed"].append(int(k))


def construct(folder, key):
    spec = json.loads((folder / "terrain/terrain.json").read_text())["patches"][key]
    ids, doors, starts, gi, xy, pairs, source, sources, flight, buildings = topology(
        key, spec
    )
    xy, pairs, source = subdivide(xy, pairs, source, 2 if flight else 12, flight)
    name, title, work, description = PILOTS[key]
    data = dict(
        key=key,
        name=name,
        title=title,
        work=work,
        description=description,
        nodes=[],
        edges=[],
        doors=[],
        targets=[],
        flights=[],
        centre=spec["centre"],
        names={i: n for i, (_, _, n) in sources.items() if n},
    )
    terrain = Terrain(folder, key)
    z = terrain.at(*xy.T)
    if key == PYR:
        deck = np.unique(pairs[source == "ST-0739-G00208"])
        z[deck] = 1.60
        tip = sources["ST-0739-G00208"][1].coords[-1]
        data["targets"].append([int(cKDTree(xy).query(tip)[1]), "Jetty · outer deck"])
    if key == TAMVA:
        trail = sources[TRAIL][1]
        data["targets"].append(
            [int(cKDTree(xy).query(trail.coords[-1])[1]), "Far trail junction"]
        )
    if flight:
        a, b = flight
        # Round the small interpolation residual at each end to a surveyed-design scenario.
        z[b] = z[a] + spec["stair"]["rise_m"]
    data["nodes"] = [
        [round(x, 5), round(y, 5), finite(h, 5)] for (x, y), h in zip(xy.tolist(), z)
    ]
    remote = key in (ORVAN, TAMVA, ARNYR)
    if flight:
        a, b = flight
        rise = spec["stair"]["rise_m"]
        count = math.ceil(rise / 0.15)
        lane = spec["stair"]["lane"]
        tread = 0.31
        landing = (math.dist(*xy[[a, b]]) - count * tread) / 2
        data["flights"].append([a, b, lane, count, 1.14, rise, tread, landing])
        link(data, a, b, "stairs", lane, 1.14, count, 1, 1, 0)
        if key == ORVAN:
            turn(data, a, b, xy, buildings, pairs)
            data["targets"].append([b, "Garden steps · upper landing"])
            stop = cKDTree(xy).query([384695.946, 8835569.613])
            if stop[0] > 0.05:
                raise ValueError("Orvan stop drift")
            data["targets"].append([int(stop[1]), "Orvan trail junction"])
    for (a, b), ref in zip(pairs, source):
        if flight == (a, b):
            continue
        kind, line, _ = sources[ref]
        if kind == "jetty":
            link(data, a, b, kind, ref, 0.76, 0, 1, 2.4, 0, 1, 1)
            link(data, a, b, kind, ref, 1.55, 0, 1, 1, 1, 1, 2)
            continue
        if ref == TRAIL and 200 <= trail.project(sh.Point((xy[a] + xy[b]) / 2)) <= 240:
            link(data, a, b, "slide", ref, 0.97, 0, 4, 3.8, 0, 2, 1)
            link(data, a, b, "retained", ref, 1.55, 0, 2, 2, 1, 0, 2)
            continue
        if kind == "approach":
            width, surface, cross = (
                (1.03, 3, 2.5) if remote else (1.22, 2 if key == PYR else 1, 1.9)
            )
        elif kind == "path" or kind == "trail":
            width, surface, cross = (1.24, 2, 1.9) if remote else (1.34, 2, 1.7)
            if ref == TRAIL:
                width, surface, cross = 1.28, 3, 2.5
        else:
            width, surface, cross = 1.65, 1, 1.5
        # Shared access outside a private gate is assumed passable in both directions.
        # Terrain alone cannot identify steps.
        link(data, a, b, kind, ref, width, 0, surface, cross)
    heights = terrain.at(*starts.T)
    register = {}
    db = read(ROOT / "addresses/addresses.gpkg")
    missing = {
        row[0]
        for row in db.execute(
            "SELECT door_id FROM walks WHERE place_id=? AND max_grade_pct IS NULL",
            (key,),
        )
    }
    data["missing"] = sorted(missing)
    db.close()
    for id_, start, gate, h in zip(ids, starts.tolist(), gi, heights):
        record = doors[id_]
        node = len(data["nodes"])
        register[id_] = node
        zg = data["nodes"][gate][2]
        if id_ in ("D-0905-16588", "D-0516-10948"):
            h = zg + (0.06 if key == ARNYR else 0.098)
        data["nodes"].append([*start, finite(h, 5)])
        data["doors"].append(
            [
                node,
                id_,
                record["label"],
                record["residents"],
                record["households"],
                record["building_id"],
            ]
        )
        if id_ in ("D-0905-16588", "D-0516-10948", "D-0649-14547"):
            if key == NAVARO:
                link(data, node, gate, "pinch", id_, 0.72, 0, 1, 3, 0, 1, 1)
            else:
                link(data, node, gate, "threshold", id_, 0.94, 1, 1, 1, 0, 0, 1)
            link(data, node, gate, "entry", id_, 1.25, 0, 1, 1.4, 1, 0, 2)
        else:
            # Retain uncertainty at a sample of unnumbered gates.
            seed = int(id_.split("-")[-1].removesuffix("X"))
            informal = record["number_state"] != "assigned" and not record["site_id"]
            unchecked = informal and seed % 13 == 0
            width = (
                None
                if unchecked
                else (
                    1.45
                    if record["site_id"]
                    else [0.86, 1.12, 1.22, 1.08, 1.32][seed % 5]
                )
            )
            steps = -1 if unchecked else 0
            surface = 3 if remote and not record["site_id"] else 1
            if id_ == "D-0516-10584":
                width, steps = 1.2, 0
            chain = [node]
            if remote:
                n = math.ceil(math.dist(start, xy[gate]) / 2)
                grid = np.linspace(start, xy[gate], n + 1)[1:-1]
                if len(grid):
                    for point, elev in zip(grid, terrain.at(*grid.T)):
                        chain.append(len(data["nodes"]))
                        data["nodes"].append([*point.tolist(), finite(elev, 5)])
            for a, b in zip(chain, chain[1:] + [gate]):
                link(data, a, b, "gate", id_, width, steps, surface, 1.7, 0)
                if id_ in missing:
                    data["edges"][-1][5] = None
    for id_, label in FACILITIES.get(key, []):
        data["targets"].append([register[id_], label])
    if key in (TAMVA, ARNYR):
        data["targets"].append([flight[1], "Upper garden landing"])
    clearance(data, buildings)
    return data, buildings
