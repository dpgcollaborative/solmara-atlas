"""Settlement graphs on the sealed G2 national reference. Units in metres, UTM 44S."""

from collections import Counter
import csv
import gzip
import math
from types import SimpleNamespace
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
import shapely as sh
from address_build import projected
from growth_build import read
from map_districts import shapes
from mobility_graph import (
    ROOT,
    PILOTS,
    MARINDI,
    split_pairs,
    node_lines,
    subdivide,
    link,
    finite,
    clearance,
)
import mobility_data as pilot

# A4 paths in the illustrated bridge envelope. The 3D client and G2 agree
# on the two crossings but the width of side approaches has not been resolved.
BRIDGE_CHECKS = {
    "D-0516-" + s
    for s in "10966 11011 132177 11048 108640 11068 11080 11109 11111 11116 11137 11660 12277 114105 115761 128619 145475 114775".split()
}


class Inputs:
    def __init__(self):
        nat = read(ROOT / "solmara.gpkg")
        self.db = read(ROOT / "addresses/addresses.gpkg")
        housing = read(ROOT / "addresses/housing.gpkg")
        self.bases = dict(
            housing.execute("select id,base from homes where base in ('piers','stone')")
        )
        housing.close()
        self.survey = read(ROOT / "terraces/terraces.gpkg")
        self.sites = {
            r["door_id"]: r for r in self.survey.execute("select * from approaches")
        }
        counts = Counter(r["place_id"] for r in self.sites.values())
        with (ROOT / "climate/places.csv").open() as f:
            setting = {r["place_id"]: r for r in csv.DictReader(f)}
        stops = {
            r["id"]: g for r, g in projected(nat, "net_stops") if r["kind"] == "place"
        }
        self.places = {}
        for r, _ in projected(nat, "places"):
            k = r["place_id"]
            p = {
                i: r[i]
                for i in (
                    "name",
                    "commune_name",
                    "district_name",
                    "province_name",
                    "commune_code",
                    "zone",
                    "residents",
                    "households",
                    "place_type",
                    "elevation_m",
                )
            }
            p.update(
                {
                    i: float(setting[k][i])
                    for i in ("river_m", "sea_m", "centre_grade_pct", "home_p50_m")
                }
            )
            self.places[k] = dict(
                p,
                key=k,
                pilot=k in PILOTS,
                terraces=counts[k],
                x=stops[k].x,
                y=stops[k].y,
            )
        self.roads = [
            (r["id"], r["class"], r["name"], line)
            for r, line in projected(nat, "net_edges")
            if r["kind"] not in ("ferry", "approach") and r["dry_walk_min"] is not None
        ]
        self.tree = sh.STRtree([r[-1] for r in self.roads])
        nat.close()
        with gzip.open(ROOT / "walks/effective.csv.gz", "rt") as f:
            self.walks = {
                r["door_id"]: (
                    float(r["effective_m"]),
                    r["max_grade_pct"] == "",
                    int(r["steps"]),
                    r["edge_id"],
                )
                for r in csv.DictReader(f)
            }

    def close(self):
        self.db.close()
        self.survey.close()

    def rows(self, k, table):
        return list(
            self.db.execute(f"SELECT * FROM {table} WHERE place_id=? ORDER BY id", (k,))
        )


def original(key):
    d = pilot.load(ROOT.parent / "mobility", key)
    d["bridge_checks"] = []
    if key == MARINDI:
        for edge in d["edges"]:
            if edge[3] in BRIDGE_CHECKS:
                edge[6] = None
                d["bridge_checks"].append(edge[3])
        if set(d["bridge_checks"]) != BRIDGE_CHECKS:
            raise ValueError("Bridge audit does not match the register")
    return d


def flight_shape(r):
    mid = 0.9 if r["steps"] > 12 else 0
    return ((r["run_m"] - 1 - mid) / r["steps"], 0.5, mid)


def raised_shape(rise, run):
    """Test a direct stair only where a short flight fits between gate and door."""
    if not (0.18 <= rise <= 1.65 and 1.56 <= run <= 6):
        return None
    n = math.ceil(rise / 0.16)
    tread = min(0.4, (run - 1) / n)
    if tread < 0.28:
        return None
    return n, tread, (run - n * tread) / 2


def bridge_widths(d):
    d["bridge_links"] = []
    if d["bridges"]:
        distance = cKDTree(d["bridges"]).query(np.array(d["nodes"], float)[:, :2])[0]
        for i, e in enumerate(d["edges"]):
            if not e[3] and min(distance[e[0]], distance[e[1]]) < 0.05:
                e[6] = None
                d["bridge_links"].append(i)


def local(src, key, margin=280):
    if key in PILOTS:
        raise ValueError("Read pilot from M1")
    place = src.places[key]
    centre = np.array([place["x"], place["y"]])
    doors = {r["id"]: r for r in src.rows(key, "doors")}
    paths = src.rows(key, "walks")
    ids = [r["door_id"] for r in paths]
    lines = shapes(r["geom"] for r in paths)
    if set(ids) != doors.keys() or len(ids) != len(doors):
        raise ValueError("Door/walk mismatch")
    lengths = [src.walks[i][0] for i in ids]
    for j, i in enumerate(ids):
        site = src.sites.get(i)
        if site:
            lengths[j] -= site["length_m"] - site["run_m"]
    if not np.allclose(sh.length(lines), lengths, rtol=0, atol=0.011):
        raise ValueError(f"{key} first contact mismatch")
    starts = sh.get_coordinates(sh.get_point(lines, 0))
    gates = sh.get_coordinates(sh.get_point(lines, 1))
    if (
        sh.distance(sh.points(starts), shapes(doors[i]["geom"] for i in ids)).max()
        > 0.001
    ):
        raise ValueError("Door off walk")
    chunks = []
    for offset in range(0, len(lines), 1600):
        segments = split_pairs(lines[offset : offset + 1600], True)
        chunks.append(np.unique(np.round(segments.reshape(-1, 4), 3), axis=0))
    pairs = np.unique(np.vstack(chunks), axis=0).reshape(-1, 2, 2)
    tails = sh.linestrings(pairs[np.any(pairs[:, 0] != pairs[:, 1], axis=1)])
    lanes = src.rows(key, "lanes")
    local_lines = shapes(r["geom"] for r in lanes)
    box = (
        sh.box(*sh.total_bounds(np.r_[local_lines, lines, [sh.Point(centre)]]))
        .buffer(margin)
        .envelope
    )
    sources = {}
    for i in sorted(src.tree.query(box, predicate="intersects")):
        ref, kind, name, line = src.roads[i]
        sources[ref] = (kind, name, line.intersection(box))
    for row, line in zip(lanes, local_lines):
        sources[row["id"]] = (row["kind"], row["name"], line)
    geometry = [v[-1] for v in sources.values()]
    xy, pairs = node_lines(np.r_[geometry, tails])
    dist, nodes = cKDTree(xy).query(np.vstack([centre, gates]))
    if dist.max() > 0.04:
        raise ValueError((key, "contact displacement", dist[0], dist[1:].max()))
    components = connected_components(
        csr_matrix((np.ones(len(pairs)), pairs.T), shape=(len(xy), len(xy))),
        directed=False,
    )[1]
    if np.any(components[nodes] != components[nodes[0]]) and margin < 10000:
        return local(src, key, margin * 4)
    keep = np.isin(components, components[nodes])
    remap = keep.cumsum() - 1
    pairs = remap[pairs[keep[pairs[:, 0]]]]
    xy, nodes, groups = xy[keep], remap[nodes], components[keep]
    left, right = sh.STRtree(geometry).query(
        sh.points(xy[pairs].mean(axis=1)), predicate="dwithin", distance=0.014
    )
    index = np.full(len(pairs), len(sources))
    np.minimum.at(index, left, right)
    sources[""] = ("approach", "", None)
    refs = np.array(list(sources), object)[index]
    return SimpleNamespace(
        doors=doors,
        ids=ids,
        starts=starts,
        gates=nodes[1:],
        stop=int(nodes[0]),
        centre=centre,
        xy=xy,
        pairs=pairs,
        groups=groups,
        refs=refs,
        sources=sources,
        place=place,
    )


def step_design(run, rise):
    """Can this uninterrupted path section accommodate a short outdoor flight?"""
    if not (2.1 <= run <= 12 and 0.095 <= rise / run <= 0.42):
        return None
    count = math.ceil(rise / 0.16)
    if count < 2 or count > 12:
        return None
    tread = min(0.55, (run - 1) / count)
    landing = (run - tread * count) / 2
    if tread < 0.28 or landing > 2.2:
        return None
    return count, tread, landing


def demand(g):
    """Static geometric catchment for siting the exercise, independent of a profile."""
    a, b = g.pairs.T
    weights = np.linalg.norm(g.xy[a] - g.xy[b], axis=1)
    mat = csr_matrix((weights, (a, b)), shape=(len(g.xy), len(g.xy)))
    dist, prev = dijkstra(mat, indices=g.stop, directed=False, return_predecessors=True)
    if not np.all(np.isfinite(dist[g.gates])):
        raise ValueError(f"{g.place['key']} has unreachable origins")
    people = np.bincount(
        g.gates, weights=[g.doors[i]["residents"] for i in g.ids], minlength=len(dist)
    )
    for j in np.argsort(dist)[::-1]:
        if prev[j] >= 0:
            people[prev[j]] += people[j]
    return np.where(prev[a] == b, people[a], np.where(prev[b] == a, people[b], 0))


def point_target(src, key, g):
    """Use a service door or identify the nearest actual node by a local cue."""
    priority = ["HF", "HC", "SW", "PS", "SC", "PO", "ID", "BK"]
    sites = sorted(
        (priority.index(r["site_id"][:2]) if r["site_id"][:2] in priority else 99, i)
        for i, r in g.doors.items()
        if r["site_id"]
    )
    if sites:
        ref = sites[0][1]
        return ref, g.doors[ref]["label"]
    marks = src.rows(key, "landmarks")
    tree = cKDTree(g.xy)
    for r in sorted(
        marks,
        key=lambda r: (
            r["name"] not in ("The well", "The water stand", "The meeting tree")
        ),
    ):
        pt = shapes([r["geom"]])[0]
        dist, node = tree.query([pt.x, pt.y])
        if node != g.stop and dist <= 30:
            return int(node), "Path near " + r["name"].lower()
    # Use a public path junction, never an invented POI.
    degree = np.bincount(g.pairs.ravel(), minlength=len(g.xy))
    eligible = np.flatnonzero((degree >= 3) & (np.arange(len(degree)) != g.stop))
    if not len(eligible):
        eligible = np.unique(g.gates[g.gates != g.stop])
    if not len(eligible):
        eligible = np.flatnonzero(np.arange(len(degree)) != g.stop)
    j = eligible[
        np.argmin(np.abs(np.linalg.norm(g.xy[eligible] - g.centre, axis=1) - 120))
    ]
    return int(j), "Local junction" if degree[j] >= 3 else "Local path point"


def select_flights(g, terrain, use, marks, buildings):
    """Site a few explicit scenario flights, never treating a sampled grade as proof."""
    if g.place["terraces"]:
        return {}
    z = terrain.at(*g.xy.T)
    run = np.linalg.norm(g.xy[g.pairs[:, 0]] - g.xy[g.pairs[:, 1]], axis=1)
    rise = np.abs(z[g.pairs[:, 0]] - z[g.pairs[:, 1]])
    garden = next(
        (shapes([r["geom"]])[0] for r in marks if r["name"] == "The garden steps"), None
    )
    candidates = []
    for i in np.flatnonzero((run >= 2.1) & (rise >= run * 0.095)):
        if g.sources[g.refs[i]][0] != "path":
            continue
        shape = step_design(run[i], rise[i])
        if not shape:
            continue
        mid = g.xy[g.pairs[i]].mean(axis=0)
        close = garden is not None and sh.Point(mid).distance(garden) < 50
        if not (close or (use[i] > 0 and rise[i] / run[i] > 0.145)):
            continue
        candidates.append((not close, -use[i], -rise[i] / run[i], int(i), shape))
    flights = {}
    if candidates:
        roofs = sh.STRtree(shapes(r["geom"] for r in buildings))
        for _, _, _, i, shape in sorted(candidates):
            a, b = g.pairs[i]
            line = sh.LineString(g.xy[[a, b]])
            if len(roofs.query(line, predicate="dwithin", distance=0.86)):
                continue
            if any(line.distance(sh.LineString(g.xy[list(ab)])) < 60 for ab in flights):
                continue
            if z[a] > z[b]:
                a, b = b, a
            flights[int(a), int(b)] = shape
            if len(flights) == 3:
                break
    return flights


def works(g, use, terrain, flights):
    """Prioritise a used corridor near the stop. Use local terrain and shore distances."""
    p = g.place
    a, b = g.pairs.T
    z = terrain.at(*g.xy.T)
    length = np.linalg.norm(g.xy[a] - g.xy[b], axis=1)
    slope = np.abs(z[a] - z[b]) / length
    mid = g.xy[g.pairs].mean(axis=1)
    dist = np.linalg.norm(mid - g.centre, axis=1)
    valid = (use > 0) & (length > 0.10)
    if flights:
        valid &= np.array(
            [
                tuple(sorted(row)) not in {tuple(sorted(ab)) for ab in flights}
                for row in g.pairs
            ]
        )
    if not valid.any():
        raise ValueError(f"No public approach {p['key']}")
    remote = (
        p["place_type"].startswith("highland")
        or p["home_p50_m"] >= 500
        or p["centre_grade_pct"] >= 6
    )
    shore = p["sea_m"] < 800
    town = p["place_type"] == "town" or p["zone"] in (
        "metropolitan",
        "industrial-port",
        "peri-urban",
    )
    # Explicit stress sites on low coastal ground, or on an inclined highland way.
    low = valid & (np.maximum(z[a], z[b]) < 5) & (dist < 450) & shore
    hill = valid & (slope > 0.075) & (dist < 500) & remote
    if low.any():
        pool = low
        design = "drainage"
    elif hill.any():
        pool = hill
        design = "retaining"
    elif town:
        pool = valid
        design = "pavement"
    elif remote:
        pool = valid
        design = "mountain"
    else:
        pool = valid
        design = "surface"
    score = (use + 0.1) * np.minimum(length, 8) ** 0.35 / (1 + dist / 260)
    for k in np.argsort(-np.where(pool, score, -1), kind="stable"):
        if not pool[k]:
            break
        chosen = span_links(g, valid, length, mid, design, int(k))
        if not bypass(g, chosen):
            return design, chosen, remote, town
    # If all special sites overlap other paths, fall back to ordinary surfacing.
    for k in np.argsort(-np.where(valid, score, -1), kind="stable"):
        if not valid[k]:
            break
        if not bypass(g, {int(k)}):
            return "surface", {int(k)}, remote, town
    raise ValueError(f"No distinct work site at {p['key']}")


def bypass(g, chosen):
    """Reject works if a near-coincident alignment would bypass them."""
    work = g.pairs[sorted(chosen)]
    ends = np.flatnonzero(np.bincount(work.ravel()) == 1)
    if len(ends) != 2:
        return True
    start, goal = ends
    a, b = np.delete(g.pairs, sorted(chosen), axis=0).T
    mat = csr_matrix(
        (np.linalg.norm(g.xy[a] - g.xy[b], axis=1), (a, b)), shape=(len(g.xy),) * 2
    )
    dist, prev = dijkstra(mat, indices=start, directed=False, return_predecessors=True)
    if not np.isfinite(dist[goal]):
        return False
    chain = [goal]
    while chain[-1] != start:
        chain.append(prev[chain[-1]])
    alt = sh.LineString(g.xy[chain])
    path = sh.union_all(sh.linestrings(g.xy[work]))
    return sh.hausdorff_distance(alt, path, densify=0.05) < 1.5


def span_links(g, valid, length, mid, design, k):
    a, b = g.pairs.T
    # Bound repairs to contiguous segments on the same path. Do not repair
    # a parallel path, an unrelated yard or a crossing on the opposite bank.
    span = {
        "drainage": 25,
        "retaining": 18,
        "pavement": 14,
        "mountain": 24,
        "surface": 32,
    }[design]
    permitted = np.flatnonzero(
        valid & (g.refs == g.refs[k]) & (np.linalg.norm(mid - mid[k], axis=1) <= span)
    )
    chosen = {k}
    for node in g.pairs[k]:
        available = span / 2
        while available > 0 and node != g.stop:
            adj = [int(j) for j in permitted if j not in chosen and node in g.pairs[j]]
            if len(adj) != 1 or length[adj[0]] > available:
                break
            j = adj[0]
            chosen.add(j)
            node = a[j] if b[j] == node else b[j]
            available -= length[j]
    return chosen


DESIGNS = {
    "drainage": (
        "Low ground",
        "Drain the approach",
        "Test a firm, drained path on low coastal ground. The storm closes the exposed section in the baseline.",
    ),
    "retaining": (
        "Hillside access",
        "Retain the slope",
        "Test a supported path and a rail at a simulated slip. Its gradient remains unchanged.",
    ),
    "pavement": (
        "Street access",
        "Clear a pinch point",
        "Compare a narrow passage with a clear, firm walking strip along the same street.",
    ),
    "mountain": (
        "Upland paths",
        "Improve the trail",
        "Give the busiest section a firm surface, more room and a rail. The climb stays in place.",
    ),
    "surface": (
        "Local access",
        "Surface the approach",
        "Test a firm walking surface and drainage along a shared approach to the settlement stop.",
    ),
}


def public_links(g, data, terrain, buildings, marks):
    use = demand(g)
    flights = select_flights(g, terrain, use, marks, buildings)
    design, chosen, remote, town = works(g, use, terrain, flights)
    data["design"] = design
    data["title"], data["work"], data["description"] = DESIGNS[design]
    retained = {tuple(sorted(ab)) for ab in flights}
    mask = (
        np.array([tuple(row) not in retained for row in g.pairs])
        if flights
        else np.ones(len(g.pairs), bool)
    )
    # Subdivide with the original edge indices, so the intervention stays on its corridor.
    xy, pairs, indices = subdivide(
        g.xy,
        g.pairs[mask],
        np.flatnonzero(mask),
        2 if remote or g.place["terraces"] else 8,
        None,
    )
    z = terrain.at(*xy.T)
    data["nodes"] = [[float(x), float(y), finite(h, 5)] for (x, y), h in zip(xy, z)]
    for (a, b), (count, tread, level) in flights.items():
        ref = g.refs[np.flatnonzero((g.pairs == sorted((a, b))).all(axis=1))[0]]
        rise = data["nodes"][b][2] - data["nodes"][a][2]
        data["flights"].append([a, b, ref, count, 1.12, rise, tread, level])
        link(data, a, b, "stairs", ref, 1.12, count, 1, 1, 0)
    for (a, b), i in zip(pairs, indices):
        ref = g.refs[int(i)]
        kind = g.sources[ref][0]
        if i in chosen:
            hazard = {"drainage": 1, "retaining": 2}.get(design, 0)
            width = {"pavement": 0.78, "mountain": 0.93, "retaining": 1.05}.get(
                design, 1.12
            )
            surface = {"pavement": 1, "retaining": 4, "drainage": 2}.get(design, 3)
            link(data, a, b, kind, ref, width, 0, surface, 3, 0, hazard, 1)
            link(
                data,
                a,
                b,
                kind,
                ref,
                1.5,
                0,
                1,
                1.6,
                int(design in ("retaining", "mountain")),
                0,
                2,
            )
        else:
            if kind in ("trail", "path"):
                spec = (1.15, 3, 2.4) if remote else (1.22, 2, 1.9)
            elif kind == "approach":
                spec = (
                    (1.24, 1, 1.8)
                    if town
                    else ((1.05, 3, 2.6) if remote else (1.15, 2, 2))
                )
            else:
                spec = (1.62, 1, 1.5)
            link(data, a, b, kind, ref, spec[0], 0, spec[1], spec[2])
    return remote, town


def construct(src, folder, key):
    from mobility_n_terrain import Terrain

    g = local(src, key)
    marks = src.rows(key, "landmarks")
    buildings = src.rows(key, "structures")
    p = g.place
    d = dict(
        key=key,
        name=p["name"],
        nodes=[],
        edges=[],
        doors=[],
        targets=[[g.stop, p["name"] + " · settlement stop"]],
        flights=[],
        centre=g.centre.tolist(),
        bridge_checks=[],
        names={ref: name for ref, (_, name, _) in g.sources.items() if name},
        missing=[],
        narrowed=[],
    )
    terrain = Terrain(folder, key)
    remote, town = public_links(g, d, terrain, buildings, marks)
    target, label = point_target(src, key, g)
    heights = terrain.at(*g.starts.T)
    for ident, start, gate, h in zip(g.ids, g.starts.tolist(), g.gates, heights):
        r = g.doors[ident]
        node = len(d["nodes"])
        gate = int(gate)
        d["doors"].append(
            [node, ident, r["label"], r["residents"], r["households"], r["building_id"]]
        )
        d["nodes"].append([*start, finite(h, 5)])
        if target == ident:
            target = node
        _, unknown, count, _ = src.walks[ident]
        if unknown:
            d["missing"].append(ident)
        if ident in src.sites:
            row = src.sites[ident]
            coordinates = sh.get_coordinates(shapes([row["geom"]]), include_z=True)
            a, b = coordinates[[0, -1]]
            if math.dist(a[:2], start) > 0.001 or math.dist(b[:2], g.xy[gate]) > 0.015:
                raise ValueError("S1 endpoints")
            d["nodes"][node][2] = float(a[2])
            # Use the exact S1 gate as a shared graph node.
            was = d["nodes"][gate]
            if math.dist(was[:2], b[:2]) > 0.015:
                raise ValueError("S1 gate mismatch")
            d["nodes"][gate] = b.tolist()
            for e in d["edges"]:
                if gate in e[:2]:
                    link(d, *e[:4], e[6], *e[7:])
                    e[:] = d["edges"].pop()
            if count != row["steps"]:
                raise ValueError("S1 count mismatch")
            if count:
                tread, landing, mid = flight_shape(row)
                flight = [
                    node,
                    gate,
                    ident,
                    count,
                    1.0,
                    abs(float(a[2] - b[2])),
                    tread,
                    landing,
                ]
                if mid:
                    flight.append(mid)
                d["flights"].append(flight)
                link(d, node, gate, "stairs", ident, 1.0, count, 1, 1, -1)
            else:
                chain = [node]
                for point in coordinates[1:-1]:
                    chain.append(len(d["nodes"]))
                    d["nodes"].append(point.tolist())
                for u, v in zip(chain, chain[1:] + [gate]):
                    link(d, u, v, "gate", ident, 1.0, 0, 1, 1, -1)
            continue
        if count:
            raise ValueError("Exterior steps outside S1")
        seed = int(ident.split("-")[-1].removesuffix("X"))
        unchecked = (
            r["number_state"] != "assigned" and not r["site_id"] and seed % 13 == 0
        )
        width = (
            None
            if unchecked
            else (1.45 if r["site_id"] else [0.86, 1.12, 1.22, 1.08, 1.32][seed % 5])
        )
        surface = 1 if town or r["site_id"] else (3 if remote else 2)
        chain = [node]
        length = math.dist(start, g.xy[gate])
        if length > 2 and (remote or p["terraces"]):
            grid = np.linspace(start, g.xy[gate], math.ceil(length / 2) + 1)[1:-1]
            for point, elev in zip(grid, terrain.at(*grid.T)):
                chain.append(len(d["nodes"]))
                d["nodes"].append([*point.tolist(), finite(elev, 5)])
        for u, v in zip(chain, chain[1:] + [gate]):
            link(d, u, v, "gate", ident, width, -1 if unchecked else 0, surface, 1.7)
            if unknown:
                d["edges"][-1][5] = None
    d["targets"].append([target, label])
    # Keep null elevations in the payload. Pass a numeric XY view to the
    # planar clearance calculation even on a causeway over masked terrain.
    planar = dict(d, nodes=np.asarray(d["nodes"], float)[:, :2])
    clearance(planar, buildings)
    d["narrowed"] = planar["narrowed"]
    if any(d["edges"][i][2] == "stairs" for i in d["narrowed"]):
        raise ValueError(f"{key} stair clearance")
    return d, buildings


def entries(src, d):
    """Apply the same H3 raised-floor sensitivity across all 415 graphs.

    Keep direct S1 measurements and explicit pilot threshold projects.
    A straight flight inherits the tightest clearance along the sampled gate.
    """
    uses = {r["id"]: r["use"] for r in src.rows(d["key"], "doors")}
    candidates = {
        ident: (node, label, src.bases[building])
        for node, ident, label, _, _, building in d["doors"]
        if building in src.bases
        and uses[ident] in ("housing", "mixed")
        and ident not in src.sites
    }
    d["entry_unknown"] = []
    chains = {}
    for i, e in enumerate(d["edges"]):
        if e[2] == "gate" and e[3] in candidates:
            chains.setdefault(e[3], []).append(i)
    remove = set()
    for ident, indices in chains.items():
        node, label, base = candidates[ident]
        edges = [d["edges"][j] for j in indices]
        gate = edges[-1][1]
        if node != edges[0][0] or any(a[1] != b[0] for a, b in zip(edges, edges[1:])):
            raise ValueError(f"Gate order {ident}")
        start = d["nodes"][node]
        end = d["nodes"][gate]
        run = math.dist(start[:2], end[:2])
        design = None
        if all(e[5] is not None and e[6] and e[7] == 0 for e in edges):
            floor = round(start[2] + (0.75 if base == "piers" else 0.35), 5)
            rise = floor - end[2]
            design = raised_shape(rise, run)
        if not design:
            d["entry_unknown"].append(ident)
            for e in edges:
                e[7] = -1
            continue
        n, tread, level = design
        ref = "ENTRY:" + ident
        width = min(1.1, min(e[6] for e in edges))
        start[2] = floor
        link(d, gate, node, "stairs", ref, width, n, 1, 1, -1)
        edges[0][:] = d["edges"].pop()
        remove.update(indices[1:])
        d["names"][ref] = (
            ("Pier entry" if base == "piers" else "Stone entry") + " · " + label
        )
        d["flights"].append([gate, node, ref, n, width, rise, tread, level])
    if remove:
        narrow = set(d["narrowed"])
        keep = [i for i in range(len(d["edges"])) if i not in remove]
        d["narrowed"] = [i for i, j in enumerate(keep) if j in narrow]
        d["edges"] = [d["edges"][i] for i in keep]
