"""Build the national route graph, or query an existing package.

    python -B scripts/national_transport.py OUTPUT_DIRECTORY
    python -B scripts/national_transport.py national.gpkg LC-030310-01 HF-004 --season rainy

The public Router reads only the package. Building also needs the source geography,
the facility graph, NumPy, Shapely 2 and SciPy. See TRANSPORT.md for assumptions.
"""

import argparse
import hashlib
import heapq
import json
import math
from collections import defaultdict
from itertools import pairwise
from pathlib import Path

from osgeo import ogr, osr

ogr.UseExceptions()
DATA = Path(__file__).resolve().parents[1] / "data"
SEASONS = ("dry", "rainy")
MODES = ("walk", "drive", "mixed")
LAYERS = {
    "net_nodes": "Junctions, addresses and access points shared by both directions.",
    "net_edges": "Bidirectional legs. Null costs prohibit traversal. Minutes include waits.",
    "net_stops": "Gazetteer places, facilities, homes and ferry ports indexed by ID.",
    "net_crossings": "Bridge, footbridge and causeway nodes for closure scenarios.",
}


class Router:
    """Read-only snapshot. Use targets() once per set of candidate destinations."""

    def __init__(self, package, baseline=False):
        try:
            db = ogr.Open(str(package), 0)
        except RuntimeError as exc:
            raise ValueError(f"Cannot open {package}") from exc
        if db is None:
            raise ValueError(f"Cannot open {package}")
        if any(db.GetLayerByName(name) is None for name in LAYERS):
            raise ValueError("Missing national transport layers in this package")
        self.stops = {r["id"]: r.items() for r in db.GetLayerByName("net_stops")}
        self.crossings = {
            r["id"]: r["node_id"] for r in db.GetLayerByName("net_crossings")
        }
        self.at_node = {node: key for key, node in self.crossings.items()}
        self.edges = {}
        self.closures = set(self.crossings)
        for row in db.GetLayerByName("net_edges"):
            if baseline and row["modelled"]:
                continue
            edge = row.items()
            self.edges[row["id"]] = edge
            edge["coordinates"] = [list(p[:2]) for p in row.geometry().GetPoints()]
            self.closures.add(row["id"])
            if row["ferry_id"]:
                self.closures.add(row["ferry_id"])
        self.baseline = baseline

    def _graph(self, mode, season, closed):
        if mode not in MODES or season not in SEASONS:
            raise ValueError("Invalid mode or season")
        closed = set(closed)
        if unknown := closed - self.closures:
            raise ValueError(f"Unknown closure {sorted(unknown)}")
        blocked = {self.crossings[key] for key in closed if key in self.crossings}
        graph = defaultdict(list)
        for key, edge in self.edges.items():
            a, b = edge["from_node"], edge["to_node"]
            if (
                a in blocked
                or b in blocked
                or key in closed
                or edge["ferry_id"] in closed
            ):
                continue
            minutes = edge[f"{season}_{mode}_min"]
            if minutes is None:
                continue
            cost = minutes, edge["length_m"], edge[f"{season}_wait_min"]
            if not all(math.isfinite(x) and x >= 0 for x in cost):
                raise ValueError(f"Invalid cost on {key}")
            graph[a].append((b, key, cost))
            graph[b].append((a, key, cost))
        return graph, blocked

    def _node(self, stop):
        if stop not in self.stops:
            raise ValueError(f"Unknown stop {stop}")
        return self.stops[stop]["node_id"]

    def _search(self, destinations, mode, season, closed):
        graph, blocked = self._graph(mode, season, closed)
        best, parent, queue = {}, {}, []
        for target in sorted(set(destinations)):
            node = self._node(target)
            if node in blocked or node in best:
                continue
            best[node] = (0, 0, 0, target)
            heapq.heappush(queue, (best[node], node))
        while queue:
            cost, node = heapq.heappop(queue)
            if cost != best[node]:
                continue
            for other, key, (dt, dm, dw) in graph[node]:
                candidate = (cost[0] + dt, cost[1] + dm, cost[2] + dw, cost[3])
                if other not in best or candidate < best[other]:
                    best[other] = candidate
                    parent[other] = node, key
                    heapq.heappush(queue, (candidate, other))
        return best, parent

    def targets(self, destinations, mode="mixed", season="dry", closed=()):
        """Map reachable stop IDs to (minutes, metres, wait_minutes, nearest ID)."""
        best, _ = self._search(destinations, mode, season, closed)
        return {
            key: best[s["node_id"]]
            for key, s in self.stops.items()
            if s["node_id"] in best
        }

    def _instruction(self, edge, step):
        """Use initial compass directions. No turn restrictions or signage are known."""
        if step["ferry_id"]:
            return f"Allow {step['wait_minutes']} min to board {edge['name']}"
        a, b = step["coordinates"][:2]
        bearing = math.atan2((b[0] - a[0]) * SCALE[0], (b[1] - a[1]) * SCALE[1])
        direction = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[
            round(bearing * 4 / math.pi) % 8
        ]
        label = edge["name"] or f"the {edge['class']}"
        if edge["modelled"]:
            label = f"the modelled path serving {self.stops[edge['name']]['name']}"
        elif edge["kind"] == "approach":
            label = f"the approach to {self.stops[edge['name']]['name']}"
        elif edge["kind"] == "terminal_link":
            label = "the terminal approach"
        metres = f"{step['metres']:.0f} m" if step["metres"] >= 1 else "under 1 m"
        return f"{step['mode'].capitalize()} {direction} on {label} for {metres}"

    def route(self, origin, destination, mode="mixed", season="dry", closed=()):
        """Return ordered steps, each with geometry in the direction of travel."""
        node = self._node(origin)
        best, parent = self._search([destination], mode, season, closed)
        steps = []
        result = dict(
            origin=origin,
            destination=destination,
            mode=mode,
            season=season,
            baseline=self.baseline,
            closed=sorted(closed),
            steps=steps,
        )
        if node not in best:
            off = self.baseline and any(
                self.stops[k]["baseline_off"] for k in (origin, destination)
            )
            return result | dict(
                status="off-network" if off else "unreachable",
                minutes=None,
                metres=None,
                wait_minutes=None,
            )
        minutes, metres, wait, _ = best[node]
        while node in parent:
            end, key = parent[node]
            edge = self.edges[key]
            coords = edge["coordinates"]
            reverse = node == edge["to_node"]
            vehicle = mode != "walk" and edge[f"{season}_vehicle"]
            steps.append(
                dict(
                    id=key,
                    from_node=node,
                    to_node=end,
                    name=edge["name"],
                    kind=edge["kind"],
                    mode="ferry"
                    if edge["ferry_id"]
                    else "drive"
                    if vehicle
                    else "walk",
                    direction="reverse" if reverse else "forward",
                    modelled=bool(edge["modelled"]),
                    coordinates=coords[::-1] if reverse else coords,
                    crossing_id=self.at_node.get(end),
                    ferry_id=edge["ferry_id"],
                    metres=edge["length_m"],
                    minutes=edge[f"{season}_{mode}_min"],
                    wait_minutes=edge[f"{season}_wait_min"],
                )
            )
            steps[-1]["instruction"] = self._instruction(edge, steps[-1])
            node = end
        return result | dict(
            status="reachable", minutes=minutes, metres=metres, wait_minutes=wait
        )


# Match the Atlas metric grid and its original centre, including the north-positive axis.
ORIGIN = [79.6, -10.4]
SCALE = [109450, 110610]


def metric(shape):
    return geo.transform(shape, lambda xy: (xy - ORIGIN) * SCALE)


def geographic(shape):
    return geo.transform(shape, lambda xy: np.round(xy / SCALE + ORIGIN, 10))


def layer(db, name):
    for row in db.GetLayerByName(name):
        yield row.items(), metric(geo.from_wkb(bytes(row.geometry().ExportToWkb())))


class Terrain:
    """Select low-cost walking corridors on a 200 m mesh of the 400 m DEM."""

    def __init__(self, db):
        from osgeo import gdal

        self.land = geo.union_all([g for _, g in layer(db, "islands")])
        self.land -= geo.union_all([g for _, g in layer(db, "lakes")])
        geo.prepare(self.land)
        self.reaches, rivers = zip(*layer(db, "water_reaches"))
        self.water = geo.STRtree(rivers)
        self.penalty = np.array(
            [1800 if r["season"] == "perennial" else 650 for r in self.reaches]
        )
        with gdal.ExceptionMgr():
            dem = gdal.Open(str(DATA / "geography/elevation.tif"))
            self.height = np.maximum(0, dem.ReadAsArray().astype(float))
            x, dx, _, y, _, dy = dem.GetGeoTransform()
            self.corner = (np.array([x + dx / 2, y + dy / 2]) - ORIGIN) * SCALE
            self.step = np.array([dx, dy]) * SCALE

    def elevation(self, points):
        x, y = ((points - self.corner) / self.step).T
        i, j = x.astype(int), y.astype(int)
        u, v = x - i, y - j
        h = self.height
        return (1 - v) * ((1 - u) * h[j, i] + u * h[j, i + 1]) + v * (
            (1 - u) * h[j + 1, i] + u * h[j + 1, i + 1]
        )

    def grades(self, a, b, samples):
        """Largest absolute and mean square longitudinal grades along each chord."""
        old = self.elevation(a)
        length = np.maximum(np.linalg.norm(b - a, axis=1), 1e-8)
        steep, squared = np.zeros(len(a)), np.zeros(len(a))
        for i in range(1, samples + 1):
            new = self.elevation(a + (b - a) * (i / samples))
            grade = np.abs(new - old) * samples / length
            steep = np.maximum(steep, grade)
            squared += grade**2 / samples
            old = new
        return length, steep, squared

    def costs(self, a, b, samples=6):
        lines = geo.linestrings(np.stack([a, b], axis=1))
        length, steep, squared = self.grades(a, b, samples)
        costs = length * (1 + 50 * squared)
        i, j = self.water.query(lines, predicate="intersects")
        np.add.at(costs, i, self.penalty[j])
        costs[(steep > 0.22) | ~geo.covers(self.land, lines)] = np.inf
        return costs

    def profile(self, line):
        samples = geo.get_coordinates(geo.segmentize(line, 40))
        length, grade, squared = self.grades(samples[:-1], samples[1:], 2)
        return 100 * grade.max(), float(np.sum(length * np.sqrt(squared)))

    def corridors(self, roads, origins):
        """Reverse least-cost search, seeded at public roads and paths on all three islands."""
        from scipy.sparse import csr_matrix
        from scipy.sparse.csgraph import dijkstra
        from scipy.spatial import cKDTree

        pitch = 200
        axis = np.arange(-71900, 72000, pitch)
        # Offset both axes differently to avoid lying on diagonal river centre lines.
        x, y = np.meshgrid(axis - 11, axis + 18)
        mask = geo.contains_xy(self.land, x, y)
        points = np.column_stack((x[mask], y[mask])).astype(float)
        # 16 directions include gentler diagonals across steep slopes.
        ids = np.full(mask.shape, -1)
        ids[mask] = np.arange(len(points))
        rows, cols, weights = [], [], []
        for dx, dy in (
            (1, 0),
            (0, 1),
            (1, 1),
            (1, -1),
            (2, 1),
            (2, -1),
            (1, 2),
            (1, -2),
        ):
            nbr = np.roll(ids, (dx, dy), axis=(0, 1))[mask]
            a = np.flatnonzero(nbr >= 0)
            b = nbr[a]
            cost = self.costs(points[a], points[b])
            rows.append(a)
            cols.append(b)
            weights.append(cost)
        # Each seed terminates on its closest eligible segment at the projected point.
        tree = geo.STRtree(roads)
        stops = geo.points(points)
        seeds, nearest = tree.query_nearest(
            stops, max_distance=pitch, all_matches=False
        )
        feet = geo.get_point(
            geo.shortest_line(stops[seeds], tree.geometries[nearest]), -1
        )
        ends = geo.get_coordinates(feet)
        terminal = len(points)
        rows.append(np.full(len(seeds), terminal))
        cols.append(seeds)
        weights.append(self.costs(points[seeds], ends))
        costs = np.concatenate(weights)
        valid = np.isfinite(costs)
        graph = csr_matrix(
            (costs[valid], (np.concatenate(rows)[valid], np.concatenate(cols)[valid])),
            shape=(terminal + 1, terminal + 1),
        )
        distance, previous = dijkstra(
            graph, directed=False, indices=terminal, return_predecessors=True
        )
        targets = dict(zip(seeds, ends))
        # Join each place to nearby cells or directly to the network for short walks.
        locations = geo.get_coordinates([p for _, p in origins])
        cells = cKDTree(points).query(locations, k=24)[1]
        starts = np.repeat(locations, cells.shape[1], axis=0)
        entry = self.costs(starts, points[cells.ravel()], samples=15).reshape(
            cells.shape
        )
        totals = entry + distance[cells]
        for (row, point), adjacent, costs in zip(origins, cells, totals, strict=True):
            i = costs.argmin()
            best = costs[i]
            coords = [point.coords[0]]
            for j in sorted(tree.query(point, predicate="dwithin", distance=700)):
                line = geo.shortest_line(point, roads[j])
                xy = geo.get_coordinates(line)
                direct = self.costs(xy[:1], xy[1:], samples=18)[0]
                if direct < best:
                    best = direct
                    coords = list(line.coords)
            if not math.isfinite(best):
                raise ValueError(f"No walkable corridor to {row['place_id']}")
            if len(coords) == 1:
                cell = adjacent[i]
                while previous[cell] != terminal:
                    coords.append(points[cell])
                    cell = previous[cell]
                coords.extend([points[cell], targets[cell]])
            yield best, row["place_id"], geo.LineString(coords)


def source_properties(db, network):
    """Preserve the historical graph's exact costs, permissions and provenance."""
    regional = {r["edge_id"]: r for r, _ in layer(db, "transport_edges")}
    for index, edge in enumerate(network["edges"], 1):
        parent = regional.get(edge["edgeId"])
        foot, mixed = edge["foot"], edge["mixed"]
        if parent:
            road_class = parent["class"]
        else:
            road_class = (
                "trail"
                if math.isclose(edge["metres"] * 0.02, foot[0], abs_tol=1e-6)
                else "local road"
            )
        props = dict(
            kind=edge["kind"],
            name=edge["name"],
            modelled=0,
            source_index=index,
            source_edge=edge["edgeId"],
            ferry_id=edge["ferry"],
            length_m=edge["metres"],
        )
        props["class"] = road_class
        for i, season in enumerate(SEASONS):
            props[f"{season}_walk_min"] = foot[i]
            props[f"{season}_drive_min"] = mixed[i] if foot[i] is not None else None
            props[f"{season}_mixed_min"] = mixed[i]
            props[f"{season}_wait_min"] = edge["wait"][i]
            props[f"{season}_vehicle"] = int(foot[i] is not None and mixed[i] < foot[i])
        yield props, metric(geo.LineString(edge["points"]))


def smooth(terrain, line):
    """Soften mesh corners only where that preserves land, grade and water constraints."""
    if len(line.coords) < 3:
        return line
    xy = geo.get_coordinates(line.simplify(55))
    corners = np.stack(
        [0.75 * xy[:-1] + 0.25 * xy[1:], 0.25 * xy[:-1] + 0.75 * xy[1:]], axis=1
    )
    fitted = geo.LineString(np.vstack([xy[0], corners.reshape(-1, 2), xy[-1]]))
    if not fitted.is_simple or not terrain.land.covers(fitted):
        return line

    def rivers(g):
        return sorted(terrain.water.query(g, predicate="intersects"))

    if rivers(line) != rivers(fitted):
        return line
    if terrain.profile(fitted)[0] > 22:
        return line
    return fitted


def avoid_roofs(index, line):
    """Take a short walk around nearby building corners when a chord is obstructed."""
    from scipy.sparse.csgraph import dijkstra

    if not len(index.query(line, predicate="dwithin", distance=2)):
        return line
    points = geo.points(geo.get_coordinates(line))
    # Keep fixed endpoints, even where an address already lies within two metres.
    blocked = set(index.query(points, predicate="dwithin", distance=2.2)[0])
    anchors = [
        p for i, p in enumerate(points) if i not in blocked or i in (0, len(points) - 1)
    ]
    result = [anchors[0]]
    for start, end in pairwise(anchors):
        segment = geo.LineString([start, end])
        if not len(index.query(segment, predicate="dwithin", distance=2)):
            result.append(end)
            continue
        obstacles = index.geometries[
            sorted(index.query(segment, predicate="dwithin", distance=25))
        ]
        clearance = min(2, min(geo.distance(obstacles, segment.boundary)) * 0.9)
        corners = geo.get_coordinates(
            geo.buffer(obstacles, clearance + 0.1, join_style="mitre")
        )
        vertices = np.vstack(
            [start.coords[0], end.coords[0], np.unique(corners, axis=0)]
        )
        i, j = np.triu_indices(len(vertices), 1)
        legs = geo.linestrings(np.stack([vertices[i], vertices[j]], axis=1))
        lengths = geo.length(legs)
        lengths[index.query(legs, predicate="dwithin", distance=clearance)[0]] = np.inf
        graph = np.full((len(vertices), len(vertices)), np.inf)
        graph[i, j] = lengths
        distance, parent = dijkstra(
            graph, directed=False, indices=0, return_predecessors=True
        )
        if not np.isfinite(distance[1]):
            raise ValueError(f"No walk around roofs from {start} to {end}")
        path = [1]
        while parent[path[-1]] != 0:
            path.append(parent[path[-1]])
        result.extend(geo.points(vertices[path[::-1]]))
    return geo.LineString(result)


def extend(terrain, ways, origins):
    """Grow one branch per new origin, stopping at its first existing junction."""
    from shapely.ops import substring

    public = [
        g
        for r, g in ways
        if r["kind"] != "approach"
        and r["dry_walk_min"] is not None
        and r["name"] != "Edor visiting office path"
    ]
    paths = sorted(terrain.corridors(public, origins))
    buildings = json.loads((DATA / "country/roofs.geojson").read_text())
    roofs = geo.STRtree(
        geo.get_parts(
            [metric(geo.geometry.shape(f["geometry"])) for f in buildings["features"]]
        )
    )
    cuts = [{0.0, g.length} for _, g in ways]
    for _, key, raw in paths:
        line = avoid_roofs(roofs, smooth(terrain, raw))
        index = geo.STRtree([g for _, g in ways])
        hits = []
        for j in index.query(line, predicate="dwithin", distance=0.0001):
            props, target = ways[j]
            end = geo.Point(line.coords[-1])
            # A foot projected on a segment can miss it by a floating point ulp.
            if end.distance(target) < 0.0001:
                hits.append((line.length, j, end))
            for part in geo.get_parts(target.intersection(line)):
                for xy in part.coords:
                    point = geo.Point(xy)
                    dist = line.project(point)
                    if dist > 0.0001:
                        hits.append((dist, j, point))
        if not hits:
            raise ValueError(f"Unconnected path from {key}")
        dist, j, junction = min(hits, key=lambda x: x[:2])
        props, target = ways[j]
        if (
            props["kind"] == "approach"
            and target.length - target.project(junction) > 0.0001
        ) or props.get("dry_walk_min", 0) is None:
            raise ValueError(f"Non-public junction from {key}: {props['name']}")
        at = target.project(junction)
        cuts[j].add(at)
        branch = substring(line, 0, dist)
        branch = geo.LineString([*list(branch.coords)[:-1], target.interpolate(at)])
        if not branch.is_simple or not terrain.land.covers(branch):
            raise ValueError(f"Invalid land path from {key}")
        ways.append(
            (
                {"kind": "access_path", "class": "trail", "name": key, "modelled": 1},
                branch,
            )
        )
        cuts.append({0.0, branch.length})
    return cuts


def crossings(db, terrain, ways, cuts):
    index = geo.STRtree([g for _, g in ways])
    for name in ("crossings", "street_crossings"):
        for r, point in layer(db, name):
            nearest = index.nearest(point)
            line = ways[nearest][1]
            if name == "crossings":
                # Regional crossings were already split. Use the rounded facility endpoint.
                hit = geo.Point(
                    min(
                        (line.coords[0], line.coords[-1]),
                        key=lambda xy: point.distance(geo.Point(xy)),
                    )
                )
            else:
                hit = line.interpolate(line.project(point))
            if point.distance(hit) > 0.001:
                raise ValueError(f"Unmatched crossing {r['crossing_id']}")
            at = line.project(hit)
            cuts[nearest].add(at)
            yield (
                dict(
                    id=r["crossing_id"],
                    kind=r["kind"],
                    reach_id=r["reach_id"],
                    season=r["season"],
                    modelled=0,
                ),
                line.interpolate(at),
            )
    for i, (row, line) in enumerate(ways):
        if not row["modelled"]:
            continue
        hits = []
        for j in terrain.water.query(line, predicate="intersects"):
            river = terrain.water.geometries[j]
            for pt in geo.get_parts(line.intersection(river)):
                if pt.geom_type != "Point" or not line.crosses(river):
                    raise ValueError(f"Ambiguous crossing at {row['name']}")
                hits.append((line.project(pt), j))
        for at, j in sorted(hits):
            cuts[i].add(at)
            reach = terrain.reaches[j]
            point = line.interpolate(at)
            key = fingerprint(geographic(point), reach["reach_id"])
            yield (
                dict(
                    id=f"NX-{row['name']}-{key}",
                    kind="footbridge",
                    reach_id=reach["reach_id"],
                    season=reach["season"],
                    modelled=1,
                ),
                point,
            )


def fingerprint(shape, *identity):
    """Keep row order out of closure identifiers. A changed alignment gets a new ID."""
    data = json.dumps(identity).encode() + geo.to_wkb(shape, byte_order=1)
    return hashlib.sha256(data).hexdigest()[:16]


def segments(terrain, ways, cuts, seasons):
    from shapely.ops import substring

    for (props, line), stops in zip(ways, cuts, strict=True):
        # At a recorded bridge two unrounded source coordinates can differ by microns.
        distances = [0]
        for d in sorted(stops):
            if distances[-1] + 0.0001 < d < line.length - 0.0001:
                distances.append(d)
        distances.append(line.length)
        for a, b in pairwise(distances):
            part = substring(line, a, b)
            row = props.copy()
            shape = geographic(part)
            key = fingerprint(shape, row.get("source_edge"), row["kind"], row["name"])
            if props["modelled"]:
                grade, change = terrain.profile(part)
                if grade > 25:
                    raise ValueError(f"Excessive grade on {props['name']}: {grade}")
                row.update(
                    id=f"NP-{props['name']}-{key}",
                    length_m=part.length,
                    max_grade_pct=grade,
                    relief_m=change,
                )
                # Same effective cost both ways. An extra hour per 600 m climbed
                # on one leg averages to 0.05 min per metre of change each way.
                for season in SEASONS:
                    speed = seasons[season]["footKmh"]["trail"]
                    minutes = part.length * 0.06 / speed + change * 0.05
                    row[f"{season}_vehicle"] = row[f"{season}_wait_min"] = 0
                    for mode in MODES:
                        row[f"{season}_{mode}_min"] = minutes
            else:
                share = part.length / line.length
                row["id"] = f"NE-{key}"
                row["length_m"] *= share
                for season in SEASONS:
                    for mode in MODES:
                        key = f"{season}_{mode}_min"
                        if row[key] is not None:
                            row[key] *= share
            yield row, shape


def stops(db, network, country):
    for r, point in layer(db, "places"):
        key = r["place_id"]
        off = key in network["offNetwork"] or key not in network["points"]
        yield (
            dict(id=key, kind="place", name=r["name"], baseline_off=int(off)),
            geographic(point),
        )
    for kind in ("sites", "homes"):
        for item in country[kind]:
            key = item["id"]
            off = item["settlementId"] in network["offNetwork"]
            yield (
                dict(
                    id=key,
                    kind="facility" if kind == "sites" else "home",
                    name=item["name"],
                    baseline_off=int(off),
                ),
                geo.Point(network["points"][key]),
            )
    for r, point in layer(db, "transport_nodes"):
        if r["port_id"]:
            yield (
                dict(id=r["port_id"], kind="port", name=r["name"], baseline_off=0),
                geographic(point),
            )


def write_layer(db, name, rows, geom):
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(4326)
    output = db.CreateLayer(name, crs, geom, options=[f"DESCRIPTION={LAYERS[name]}"])
    fields = {}
    for row, _ in rows:
        for key, value in row.items():
            kind = ogr.OFTString
            if isinstance(value, int):
                kind = ogr.OFTInteger
            elif isinstance(value, float):
                kind = ogr.OFTReal
            if value is not None:
                fields.setdefault(key, kind)
    for key, kind in fields.items():
        field = ogr.FieldDefn(key, kind)
        if key == "id":
            field.SetUnique(True)
            field.SetNullable(False)
        output.CreateField(field)
    output.StartTransaction()
    for row, shape in rows:
        feature = ogr.Feature(output.GetLayerDefn())
        for key, value in row.items():
            if value is not None:
                feature.SetField(key, value)
        feature.SetGeometry(ogr.CreateGeometryFromWkb(shape.wkb))
        output.CreateFeature(feature)
    output.CommitTransaction()


def build(out):
    global geo, np
    import numpy as np
    import shapely as geo

    source = ogr.Open(str(DATA / "geography/solmara.gpkg"), 0)
    catalog = json.loads((DATA / "geography/catalog.json").read_text())
    network = json.loads((DATA / "country/network.json").read_text())
    country = json.loads((DATA / "country/map.json").read_text())
    terrain = Terrain(source)
    ways = list(source_properties(source, network))
    origins = [
        (r, p)
        for r, p in layer(source, "places")
        if r["place_id"] not in network["points"]
        or r["place_id"] in network["offNetwork"]
    ]
    cuts = extend(terrain, ways, origins)
    bridges = [(r, geographic(g)) for r, g in crossings(source, terrain, ways, cuts)]
    edges = list(segments(terrain, ways, cuts, catalog["travel"]["seasons"]))
    labels = list(stops(source, network, country))
    nodes = {}
    for r, line in edges:
        for field, xy in [("from_node", line.coords[0]), ("to_node", line.coords[-1])]:
            key = f"NN-{round(xy[0] * 1e10)}_{round(xy[1] * 1e10)}"
            node = nodes.setdefault(xy, dict(id=key, degree=0))
            node["degree"] += 1
            r[field] = node["id"]
    for row, point in labels + bridges:
        if point.coords[0] not in nodes:
            raise ValueError(f"Missing node {row['id']} at {point}")
        row["node_id"] = nodes[point.coords[0]]["id"]
    points = [(row, geo.Point(xy)) for xy, row in nodes.items()]
    out.mkdir(exist_ok=True, parents=True)
    package = out / "transport.gpkg"
    db = ogr.GetDriverByName("GPKG").CreateDataSource(str(package))
    write_layer(db, "net_nodes", points, ogr.wkbPoint)
    write_layer(db, "net_edges", edges, ogr.wkbLineString)
    write_layer(db, "net_crossings", bridges, ogr.wkbPoint)
    write_layer(db, "net_stops", labels, ogr.wkbPoint)
    db = None
    summary = dict(
        geography_version=catalog["version"],
        layers=LAYERS,
        counts=dict(
            net_nodes=len(points),
            net_edges=len(edges),
            net_stops=len(labels),
            net_crossings=len(bridges),
        ),
        modelled_paths=len(origins),
        modelled_crossings=sum(r["modelled"] for r, _ in bridges),
    )
    (out / "transport.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary["counts"]))


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("path", type=Path)
    parser.add_argument("origin", nargs="?")
    parser.add_argument("destination", nargs="?")
    parser.add_argument("--season", choices=SEASONS, default="dry")
    parser.add_argument("--mode", choices=MODES, default="mixed")
    parser.add_argument("--close", action="append", default=[])
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    if args.origin is None:
        build(args.path)
    elif args.destination is None:
        parser.error("Provide both origin and destination")
    else:
        try:
            trip = Router(args.path, args.baseline).route(
                args.origin, args.destination, args.mode, args.season, args.close
            )
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(trip, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
