"""Fit local street fronts in all settlements outside Navaro.

Run on the unmodified map tile export. The register, journey graph, building
keys and service anchors stay fixed. All geometry calculations use metres
from the origin of each individual tile.
"""

import argparse
import base64
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re

import numpy as np
import shapely as s

from navaro_layout import fronts, frontage, rotate, unit
from settlement_fronts import fit
from settlement_links import links

ROOT = Path(__file__).resolve().parents[1]
CAPITAL = "ST-0649"


def unpack(encoded):
    return gzip.decompress(base64.b64decode(encoded, validate=True))


def read_tile(folder, key):
    line = (folder / f"{key}.js").read_text().strip()
    if not line.startswith("solmaraTile(") or not line.endswith(");"):
        raise ValueError(f"Bad tile {key}")
    ident, data, edition = json.loads("[" + line[12:-2] + "]")
    if ident != key:
        raise ValueError(f"Wrong tile at {key}")
    return data, edition


def candidates(homes, doors, protected):
    # Ancillary sheds or two doors on a lot make this a compound. Moving
    # only one component would leave the rest of the address behind.
    parcels = Counter(b[7] for b in homes)
    doors_per = Counter(d["b"] for d in doors)
    result = {}
    for i, d in enumerate(doors):
        j = d["b"]
        b = homes[j]
        if (
            d.get("site")
            or d.get("case")
            or d.get("notes")
            or d["id"] in protected
            or d.get("basis") != "generated"
            or len(d["path"]) != 4
            or b[3] not in ("housing", "mixed")
            or parcels[b[7]] != 1
            or doors_per[j] != 1
        ):
            continue
        result[j] = i
    return result


def contacts(gates, yards, streets, barriers):
    """Meet the nearest street, rejecting obstructed walks even after rounding."""
    network = s.STRtree(streets)
    points = s.points(gates)
    stops = network.geometries[network.nearest(points)]
    ends = np.round(
        s.get_coordinates(s.get_point(s.shortest_line(points, stops), -1)), 2
    )
    start = gates + 0.07 * unit(ends - gates)
    legs = s.linestrings(np.stack([start, ends], axis=1))
    ok = s.distance(s.points(ends), stops) < 0.008
    ok[s.STRtree(yards).query(legs, "intersects")[0]] = False
    ok[s.STRtree(barriers).query(legs, "dwithin", distance=0.1)[0]] = False
    return ends, ok


def thin(trees, origin, obstacles):
    if not trees or not len(obstacles):
        return []
    xyr = np.asarray([tree[:3] for tree in trees])
    previously_planted = s.points(xyr[:, :2] - origin)
    ids, _ = s.STRtree(obstacles).query(
        previously_planted, "dwithin", distance=xyr[:, 2] + 0.18
    )
    return np.unique(ids).tolist()


def metres(flat):
    return np.asarray(flat).reshape(-1, 2) / 100


def polygons(rings):
    """Create polygons in source order without padding unequal rings."""
    counts = np.array([len(ring) // 2 for ring in rings])
    index = np.repeat(np.arange(len(rings)), counts)
    xy = np.concatenate(rings).reshape(-1, 2) / 100
    return s.polygons(s.linearrings(xy, indices=index))


def registered(key):
    file = ROOT / "data/reference/addresses/places" / f"{key}.js"
    return json.loads(unpack(file.read_text().split('"')[3]))


def obstacles(raw, d, chart, place, foreign):
    origin = np.asarray(d["origin"])

    def local(flat):
        return np.asarray(flat).reshape(-1, 2) - origin

    f = d["fabric"]
    barriers = list(foreign)
    for k, _, ring in raw["areas"]:
        if k in {"lake", "park", "field"}:
            barriers.append(s.Polygon(local(ring)))
    for k, _, line in raw["lines"]:
        if k == "river":
            barriers.append(s.LineString(local(line)).buffer(14))
    if raw.get("site"):
        barriers.append(s.Polygon(local(raw["site"]["outline"])))
        barriers.append(s.LineString(local(raw["site"]["path"])).buffer(1))
    if f.get("quay"):
        barriers.append(s.Polygon(local(f["quay"]["apron"])))
        barriers.extend(
            s.LineString(local(w)).buffer(0.7) for w in f["quay"].get("walks", [])
        )
    for _, ring in f.get("gardens", []):
        barriers.append(s.Polygon(metres(ring)))
    fields = f.get("fields", {})
    barriers.extend(s.Polygon(metres(p)) for _, p, _ in fields.get("strips", []))
    barriers.extend(s.Polygon(metres(p)) for p in fields.get("ponds", []))
    barriers.extend(
        s.LineString(metres(p)).buffer(1.0) for p in fields.get("channels", [])
    )
    barriers.extend(s.Point(a[:2] - origin).buffer(1.6) for a in f.get("life", []))
    barriers.extend(
        s.Point(p["xy"] - origin).buffer(3)
        for p in chart["sites"]
        if p["place"] == d["id"] and not p.get("door")
    )
    # Bounds are generous enough to include any candidate plot or passage.
    west, b, r, t = d["bounds"]
    clip = s.box(west - 80, b - 80, r + 80, t + 80)
    valid = chart["regions"][place["communeId"]]
    outside = clip.difference(valid.intersection(chart["coast"].intersection(clip)))
    if not outside.is_empty:
        barriers.append(s.transform(outside, lambda a: a - origin))
    return barriers


def terrace_doors():
    with (ROOT / "data/reference/terraces/terraces.csv").open() as fp:
        return {row["door_id"] for row in csv.DictReader(fp)}


def chart_roads(d, chart):
    # Regional cartography and local streets have distinct simplifications.
    # Reserve both alignments but only attach doors to the local geometry.
    west, b, r, t = d["bounds"]
    network = chart["network"]
    near = network.query(s.box(west - 80, b - 80, r + 80, t + 80))
    return s.transform(network.geometries[near], lambda xy: xy - d["origin"])


def fixed_walks(d, changed):
    # A tail may carry many neighbours. Preserve every segment still in use.
    nodes = d["nodes"]
    used = set()
    pairs = []
    for i, door in enumerate(d["doors"]):
        j = door[5]
        if i in changed or j is None:
            continue
        pairs.append([door[2][-2:], nodes[j][:2]])
        while j not in used:
            used.add(j)
            k = nodes[j][2]
            if k is None:
                break
            pairs.append([nodes[j][:2], nodes[k][:2]])
            j = k
    return s.linestrings(np.asarray(pairs) / 100) if pairs else []


def arrange(d, chart, place, style, foreign, protected):
    raw = registered(d["id"])
    if [v["id"] for v in raw["doors"]] != [v[4] for v in d["doors"]]:
        raise ValueError(f"Door order changed at {d['id']}")
    n = len(d["buildings"])
    plots = polygons(d["fabric"]["lots"])
    original = plots.copy()
    occupied = candidates(raw["buildings"], raw["doors"], protected)
    barriers = obstacles(raw, d, chart, place, foreign)
    kinds = [row[0] for row in d["lines"]]
    roads = [s.LineString(metres(row[2])) for row in d["lines"]]
    plan = {"moves": [], "links": [], "thin": []}
    if not roads or not n:
        return plan, (0, 0, 0)
    regional = chart_roads(d, chart)
    reserved = [*barriers, *regional]
    extra = links(roads, kinds, plots, reserved, style, place["residents"])
    masks = []
    for kind, line in extra:
        coords = np.rint(s.get_coordinates(line) * 100).astype(int).ravel().tolist()
        plan["links"].append([kind, coords])
        kinds.append(kind)
        roads.append(s.LineString(metres(coords)))
        masks.append(roads[-1].buffer(2.9 if kind == "lane" else 1.1))
    lanes = np.asarray(roads)
    locked = np.ones(n, dtype=bool)
    ids = np.asarray(list(occupied), dtype=int)
    locked[ids] = False
    gates = s.get_coordinates(s.centroid(plots))
    face = np.zeros_like(gates)
    face[:, 0] = 1.0
    if len(ids):
        steps = np.array([d["doors"][i][2] for i in occupied.values()]) / 100
        gates[ids] = steps[:, 2:]
        face[ids] = fronts(
            [metres(d["buildings"][j][0]) for j in ids],
            steps[:, :2],
            gates[ids],
            plots[ids],
        )
    old = frontage(gates, face, lanes[: len(d["lines"])])
    dest, bearing = fit(
        lanes,
        kinds,
        plots,
        barriers,
        gates,
        face,
        locked,
        style,
        place["residents"],
        regional=regional,
    )
    turns = np.rint(rotate(face, bearing) * 1e7).astype(int)
    movers = np.flatnonzero(
        np.any(gates != dest, axis=1) | np.any(turns[:, 0] != [10000000, 0], axis=1)
    )
    if np.any(locked[movers]):
        raise ValueError("Protected building moved")
    # Validate exactly the quantised geometry read by the JS renderer. Resolve
    # dependencies to a fixed point: returning one lot can block another bid.
    if len(movers):
        xy, idx = s.get_coordinates(plots[movers], return_index=True)
        xyz = (
            np.einsum("ni,nij->nj", xy - gates[movers[idx]], turns[movers[idx]] / 1e7)
            + dest[movers[idx]]
        )
        plots[movers] = s.set_coordinates(
            plots[movers].copy(), np.floor(xyz * 100 + 0.5) / 100
        )
    while len(movers):
        proposed = plots[movers]
        ends, ok = contacts(dest[movers], plots, roads, barriers)
        ok &= s.is_valid(proposed)
        ok &= s.area(s.symmetric_difference(original[movers], proposed)) > 0.1
        a, b = s.STRtree(plots).query(proposed, "dwithin", distance=0.09)
        ok[a[movers[a] != b]] = False
        walks = fixed_walks(d, {occupied[j] for j in movers})
        network = s.STRtree(walks)
        ok[network.query(proposed, "dwithin", distance=0.18)[0]] = False
        # Paths may share the same street contact. Avoid cutting through
        # another approach more than a metre back from the kerb.
        delta = ends - dest[movers]
        dist = np.linalg.norm(delta, axis=1)
        stop = ends - unit(delta) * np.minimum(1, dist)[:, None]
        interior = s.linestrings(np.stack([dest[movers], stop], axis=1))
        ok[network.query(interior, "crosses")[0]] = False
        ok[s.STRtree(regional).query(proposed, "dwithin", distance=0.2)[0]] = False
        if ok.all():
            break
        plots[movers[~ok]] = original[movers[~ok]]
        movers = movers[ok]
    if len(movers):
        walks = s.linestrings(np.stack([dest[movers], ends], axis=1))
        masks.extend(s.buffer(walks, 0.65))
        masks.extend(plots[movers])
        for j, end in zip(movers, ends, strict=True):
            i = occupied[j]
            x, y = np.rint(dest[j] * 100).astype(int)
            u, v = turns[j][0]
            a, b = np.rint(end * 100).astype(int)
            plan["moves"].append([i, int(x), int(y), int(u), int(v), int(a), int(b)])
    plan["thin"] = thin(d["fabric"]["trees"], np.asarray(d["origin"]), masks)
    final_gates, final_face = gates.copy(), face.copy()
    final_gates[movers] = dest[movers]
    final_face[movers] = bearing[movers]
    final = frontage(final_gates, final_face, lanes)
    return plan, (len(ids), int(old[ids].sum()), int(final[ids].sum()))


def national(folder, only):
    overview, edition = read_tile(folder, "overview")
    chart = json.loads(unpack(overview["overview"]))
    chart["network"] = s.STRtree(
        [
            s.LineString(r["xy"]).buffer(
                3 if r["type"] == "main road" else 0.8 if r["type"] == "trail" else 2
            )
            for r in chart["roads"]
            if r["type"] != "ferry"
        ]
    )
    chart["regions"] = {
        r["id"]: s.make_valid(
            s.union_all([s.make_valid(s.Polygon(ring)) for ring in r["rings"]])
        )
        for r in chart["regions"]
    }
    chart["coast"] = s.union_all(
        [s.make_valid(s.Polygon(i["xy"])) for i in chart["islands"]]
    )
    with (ROOT / "data/growth/national/settlements.csv").open() as fp:
        styles = {p["place_id"]: p["style"] for p in csv.DictReader(fp)}
    protected = set(re.findall(r"D-[A-Z0-9-]+", json.dumps(overview["villages"])))
    protected.update(terrace_doors())
    protected.update(p["door"] for p in chart["sites"] if p.get("door"))
    # Nearby settlements interlock. Reserve boundary strips on both sides
    # rather than making adjacent layouts depend on their processing order.
    places = chart["places"]
    bounds = []
    owners = []
    for p in places:
        key = p["id"]
        encoded, e = read_tile(folder, key)
        if e != edition:
            raise ValueError("Mixed source tiles")
        d = json.loads(unpack(encoded))
        if "fronts" in d["fabric"]:
            raise ValueError("Supply the raw street inputs")
        boxes = s.bounds(polygons(d["fabric"]["lots"])) + np.tile(d["origin"], 2)
        bounds.append(boxes)
        owners.extend([key] * len(boxes))
    rectangles = np.vstack(bounds)
    owners = np.asarray(owners)
    search = s.STRtree(s.box(*rectangles.T))
    plans = {}
    stats = Counter()
    for p in sorted(places, key=lambda p: -p["residents"]):
        key = p["id"]
        if key == CAPITAL or (only and key not in only):
            continue
        tile = unpack(read_tile(folder, key)[0])
        d = json.loads(tile)
        x, y = d["origin"]
        west, b, r, t = d["bounds"]
        near = search.query(s.box(west - 85, b - 85, r + 85, t + 85))
        other = rectangles[near[owners[near] != key]]
        foreign = s.box(*(other - [x + 38, y + 38, x - 38, y - 38]).T)
        plan, quality = arrange(d, chart, p, styles[key], foreign, protected)
        plan["source"] = hashlib.sha256(tile).hexdigest()
        plans[key] = plan
        count = Counter(
            places=1,
            eligible=quality[0],
            moved=len(plan["moves"]),
            alignedBefore=quality[1],
            alignedAfter=quality[2],
            paths=sum(k == "path" for k, _ in plan["links"]),
            lanes=sum(k == "lane" for k, _ in plan["links"]),
            thinned=len(plan["thin"]),
        )
        if not (count["moved"] or plan["links"]):
            count["unchanged"] = 1
        stats.update(count)
        if (
            len(plans) % 100 == 0
            or key in ("ST-0012", "ST-0516", "ST-0739", "ST-0901", "ST-0692", "ST-0904")
            or only
        ):
            print(key, p["name"], dict(count), flush=True)
    print("National totals", dict(stats), flush=True)
    if not only and len(plans) != len(places) - 1:
        raise ValueError("Missing street plans")
    return plans


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tiles", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--only", nargs="+")
    args = parser.parse_args()
    result = national(args.tiles, args.only)
    with args.output.open("xb") as fp:
        fp.write(
            gzip.compress(
                json.dumps(result, separators=(",", ":"), sort_keys=True).encode(),
                mtime=0,
            )
        )
