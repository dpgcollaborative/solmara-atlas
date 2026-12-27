"""Rebuild regional journeys and the facility graph from the geography GeoPackage.

Run with QGIS Python (GDAL and Shapely 2), then run build_travel.py. Regional
destinations are settlement centres. The facility graph also includes individual
address points, local streets and walking approaches in the fictional country.
"""

import argparse
import csv
import json
import math
from collections import defaultdict
from itertools import pairwise, product
from pathlib import Path

import shapely as geo
from osgeo import ogr
from shapely.ops import substring

from simulate_access import SEASONS, fastest, regional_graph, travel_cost

ogr.UseExceptions()
DATA = Path(__file__).resolve().parents[1] / "data"
COUNTRY = DATA / "country"
CONTEXT = DATA / "context"
TRAVEL = json.loads((DATA / "source/travel.json").read_text())
LEVELS = {
    "hospital": {"district-hospital", "referral-hospital"},
    "office": {"cr-office", "civil-registration-office"},
}


def layer(db, name):
    for row in db.GetLayerByName(name):
        yield row.items(), geo.from_wkb(bytes(row.geometry().ExportToWkb()))


def project(point):
    """Match the atlas terrain's local metric grid."""
    return ((point[0] - 79.6) * 109450, (point[1] + 10.4) * 110610)


def geographic(point):
    x, y = point
    return [round(79.6 + x / 109450, 10), round(-10.4 + y / 110610, 10)]


def route_line(path, mode, season):
    points, durations = [], []
    details = {"segmentMinutes": durations}
    for node, edge in path:
        coords = edge["coordinates"]
        if node == edge["from_node"]:
            coords = coords[::-1]
        if points and points[-1] != coords[0]:
            raise ValueError(f"Discontinuous regional route at {edge['edge_id']}")
        if edge["kind"] == "ferry":
            details["sailing"] = [len(durations), len(durations) + len(coords) - 1]
        points.extend(coords[1:] if points else coords)
        minutes, metres, wait = travel_cost(edge, season, mode)
        for a, b in pairwise(map(project, coords)):
            distance = math.dist(a, b)
            durations.append(round((minutes - wait) * distance / metres, 8))
    return points, details


def feature(kind, coords, props):
    return dict(
        type="Feature", geometry=dict(type=kind, coordinates=coords), properties=props
    )


def context_trips(edges, nodes, communities):
    sites = []
    for path, field, category in (
        (DATA / "health/facilities.csv", "level", "hospital"),
        (COUNTRY / "services.csv", "kind", "office"),
        (COUNTRY / "registration-offices.csv", "kind", "office"),
    ):
        with path.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                if row[field] in LEVELS[category]:
                    sites.append(dict(row, level=row[field]))
    for kind, n in [("hospital", 14), ("office", 22)]:
        ids = [r["id"] for r in sites if r["level"] in LEVELS[kind]]
        if len(ids) != n or len(set(ids)) != n:
            raise ValueError("Incomplete " + kind + " network")
    modes = ("road", "foot", "ferry")
    networks = {(m, s): regional_graph(edges, m, s) for m in modes for s in SEASONS}
    times, routes = [], []
    for community in sorted(communities, key=lambda row: row["settlementId"]):
        origin = community["settlementId"]
        start, point = nodes[origin]
        for service, season, mode in product(LEVELS, SEASONS, modes):
            props = dict(
                travelId="/".join([origin, service, season, mode]),
                settlementId=origin,
                settlementName=community["settlementName"],
                districtCode=community["districtCode"],
                destinationType=service,
                season=season,
                mode=mode,
                status="unreachable",
                minutes=None,
                destinationId=None,
                destinationName=None,
                distanceKm=None,
                ferryRouteId=None,
                ferryWaitMinutes=None,
            )
            times.append(feature("Point", point, props))
            graph, connected = networks[mode, season]
            sailing = mode == "ferry"
            if sailing and not community["ferryRouteId"]:
                props["status"] = "not-applicable"
                continue
            if start not in connected:
                props["status"] = "off-network"
                continue
            options = []
            for site in sites:
                if site["level"] not in LEVELS[service]:
                    continue
                # The 66-seat graph cannot distinguish Navaro's two branches.
                # Its main counter, PS-001, represents the city. G2 can route
                # each of these 22 counters using its actual settlement.
                if site["id"] in {"CR-012", "CR-013"}:
                    continue
                end, _ = nodes[site["settlementId"]]
                result = fastest(graph, start, end, sailing)
                if result:
                    cost, path = result
                    options.append((cost, site["id"], site["name"], path))
            if not options:
                continue
            (minutes, metres, wait), identifier, name, path = min(options)
            props.update(
                status="reachable",
                minutes=max(1, round(minutes)) if path else 0,
                destinationId=identifier,
                destinationName=name,
                distanceKm=round(metres / 1000, 2),
            )
            if sailing:
                ferry = next(e["ferry_id"] for _, e in path if e["kind"] == "ferry")
                if ferry != community["ferryRouteId"]:
                    raise ValueError(f"Unexpected sailing for {origin}")
                props.update(ferryRouteId=ferry, ferryWaitMinutes=wait)
            if path:
                coords, details = route_line(path, mode, season)
                routes.append(feature("LineString", coords, props | details))
    return times, routes


def export_context(times, routes, output=CONTEXT):
    for name, features in [("times", times), ("routes", routes)]:
        header = f'{{\n"type": "FeatureCollection",\n"name": "demo_travel_{name}",\n"features": [\n'
        rows = (
            json.dumps(f, ensure_ascii=False, separators=(",", ":")) for f in features
        )
        (output / f"travel-{name}.geojson").write_text(
            header + ",\n".join(rows) + "\n]}\n", encoding="utf-8"
        )
    with (output / "travel-times.csv").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.DictWriter(
            stream, fieldnames=times[0]["properties"], lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(f["properties"] for f in times)


def regional(db):
    nodes = {
        row["settlement_id"]: (row["node_id"], point.coords[0])
        for row, point in layer(db, "transport_nodes")
        if row["settlement_id"]
    }
    edges = [
        row | {"coordinates": list(line.coords)}
        for row, line in layer(db, "transport_edges")
    ]
    edges.sort(key=lambda e: e["edge_id"])
    communities = [row for row, _ in layer(db, "communities")]
    return edges, nodes, communities


def set_speeds(edge, season):
    settings = TRAVEL["seasons"][season]
    foot = settings["footKmh"][edge["class"]]
    drive = settings["roadKmh"][edge["class"]] if edge[season + "_road"] else 0
    edge[season + "_foot_kmh"] = foot
    edge[season + "_road_kmh"] = drive
    edge[season + "_ferry_kmh"] = drive or foot


def local(kind, name, road_class, vehicle):
    edge = {"kind": kind, "class": road_class, "name": name, "edge_id": None}
    for season in SEASONS:
        edge[season + "_road"] = vehicle
        edge[season + "_foot"] = edge[season + "_ferry"] = True
        edge[season + "_wait_min"] = 0
        set_speeds(edge, season)
    return edge


def segment(edge, line):
    """The compact facility format shares permissions and speeds with the simulator."""
    data = edge | {"length_m": line.length}

    def costs(mode):
        values = [travel_cost(data, season, mode) for season in SEASONS]
        return [round(cost[0], 9) if cost else None for cost in values]

    return dict(
        edgeId=edge["edge_id"],
        kind=edge["kind"],
        name=edge["name"],
        points=[geographic(pt) for pt in line.coords],
        metres=round(line.length, 6),
        ferry=edge.get("ferry_id") if edge["kind"] == "ferry" else None,
        foot=costs("foot"),
        mixed=costs("ferry"),
        wait=[edge[season + "_wait_min"] for season in SEASONS],
    )


def check_crossings(name, line, water, crossings):
    """Allow a water crossing only at a recorded bridge or footbridge."""
    hits = [pt for pt in geo.get_parts(line.intersection(water)) if not pt.is_empty]
    # The line intersection and the exported vertex can differ in the last
    # few decimal places. A nanodegree is about one tenth of a millimetre.
    if len(hits) != len(crossings) or any(
        p.geom_type != "Point" or not any(p.distance(c) < 1e-9 for c in crossings)
        for p in hits
    ):
        raise ValueError(f"Crossing inventory does not match {name}")


def facility_network(db, edges, nodes):
    """Split regional alignments at street junctions and walking approaches only."""
    land = geo.union_all([g for _, g in layer(db, "islands")])
    land -= geo.union_all([g for _, g in layer(db, "lakes")])
    water = geo.union_all([g for _, g in layer(db, "water_reaches")])
    geo.prepare(land)
    geo.prepare(water)
    points = {k: xy for k, (_, xy) in nodes.items()}
    active = {edge[field] for edge in edges for field in ("from_node", "to_node")}
    off = sorted(k for k, (node, _) in nodes.items() if node not in active)
    result = []
    ways = []
    included = {}
    for edge in edges:
        if not edge["bidirectional"]:
            raise ValueError(
                f"Facility network needs bidirectional edges: {edge['edge_id']}"
            )
        line = geo.LineString(list(map(project, edge["coordinates"])))
        if abs(line.length - edge["length_m"]) > 0.001:
            raise ValueError(f"Stale transport length: {edge['edge_id']}")
        # A nearby address can join the public wharf path. Boarding-only
        # links and the sailing itself are never candidate walking routes.
        if edge["kind"] in ("alignment", "local_path") or (
            edge["kind"] == "terminal_link" and edge["dry_foot"] and edge["rainy_foot"]
        ):
            ways.append((edge, line))
        else:
            result.append(segment(edge, line))
        if edge["kind"] == "local_path":
            included[edge["name"]] = edge["coordinates"][-1]
    regional_count = len(ways)
    streets = json.loads((COUNTRY / "streets.geojson").read_text())["features"]
    crossings = defaultdict(list)
    for row, point in layer(db, "street_crossings"):
        crossings[row["source_fid"]].append(point)
    for index, street in enumerate(streets, 1):
        props = street["properties"]
        name = props["name"]
        coords = street["geometry"]["coordinates"]
        street_line = geo.LineString(coords)
        if not land.covers(street_line):
            raise ValueError(f"Street leaves mapped land: {name}")
        check_crossings(name, street_line, water, crossings[index])
        # The regional graph already includes the Davesa shore path up to
        # the settlement. Retain the remaining local spur exactly once.
        if name in included:
            coords = coords[coords.index(list(included[name])) :]
        road = props["kind"] == "road"
        line = geo.LineString(list(map(project, coords)))
        ways.append(
            (local("street", name, "local road" if road else "trail", road), line)
        )

    cuts = [{0.0, line.length} for _, line in ways]
    for i in range(regional_count, len(ways)):
        _, line = ways[i]
        for j in range(i):
            other = ways[j][1]
            for pt in geo.get_parts(line.intersection(other)):
                if pt.is_empty:
                    continue
                if pt.geom_type != "Point":
                    raise ValueError(f"Overlapping streets at {ways[i][0]['name']}")
                cuts[i].add(line.project(pt))
                cuts[j].add(other.project(pt))

    def connect(start, name, street=None):
        """Bridge short digitising gaps, never snap across water or onto a ferry."""
        distance, index = min(
            (line.distance(start), j) for j, (_, line) in enumerate(ways) if j != street
        )
        if street is not None and (distance > 20 or distance < 0.00001):
            return
        target, line = ways[index]
        at = line.project(start)
        end = line.interpolate(at)
        cuts[index].add(at)
        if distance < 0.00001:
            return
        link = geo.LineString([start, end])
        shape = geo.LineString([geographic(p) for p in link.coords])
        # The packing house is set 409 m back from Island Road.
        limit = 410 if name == "AG-003" else 400
        if distance > limit or not land.covers(shape) or water.intersects(shape):
            raise ValueError(
                f"Invalid walking connection for {name} ({distance:.2f} m)"
            )
        trail = target["class"] == "trail"
        if street is not None:
            trail |= ways[street][0]["class"] == "trail"
        kind = "approach" if street is None else "street_link"
        edge = local(
            kind,
            name,
            "trail" if trail else "local road",
            street is not None and not trail,
        )
        if not target["rainy_road"]:
            edge["rainy_road"] = False
            set_speeds(edge, "rainy")
        result.append(segment(edge, link))

    for i in range(regional_count, len(ways)):
        edge, line = ways[i]
        for xy in (line.coords[0], line.coords[-1]):
            connect(geo.Point(xy), edge["name"], i)
    country = json.loads((COUNTRY / "map.json").read_text())
    for item in country["sites"] + country["homes"]:
        xy = (item["longitude"], item["latitude"])
        connect(geo.Point(project(xy)), item["id"])
        points[item["id"]] = xy
    for (edge, line), stops in zip(ways, cuts):
        for start, end in pairwise(sorted(stops)):
            if end - start > 0.000001:
                result.append(segment(edge, substring(line, start, end)))
    return dict(points=points, offNetwork=off, edges=result)


def open_network(package):
    catalog = json.loads(package.with_name("catalog.json").read_text())
    if catalog["travel"] != TRAVEL:
        raise ValueError("Rebuild geography to match the current travel settings")
    return ogr.Open(str(package), 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=DATA / "geography/solmara.gpkg")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--context-only",
        action="store_true",
        help="Update nearest services without regenerating named trips",
    )
    group.add_argument(
        "--network-only", action="store_true", help="Refresh just the facility graph"
    )
    args = parser.parse_args()
    db = open_network(args.package)
    edges, nodes, communities = regional(db)
    if not args.context_only:
        network = facility_network(db, edges, nodes)
        (COUNTRY / "network.json").write_text(
            json.dumps(network, separators=(",", ":")) + "\n"
        )
    if not args.network_only:
        export_context(*context_trips(edges, nodes, communities))


if __name__ == "__main__":
    main()
