"""Refresh the nearest-hospital trips in the regional travel tables and the web map.

The regional comparison has 33 communities and starts and ends at settlement
centres. Office trips come from the source atlas and stay as they are. Hospital
trips are routed again, so they know all 14 hospitals.
"""

import csv
import json
from collections import defaultdict
from pathlib import Path

from build_travel import SEASONS, route_coordinates, shortest_paths

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def read_script(path):
    """Return the assignment and the data of a web map file."""
    name, data = path.read_text(encoding="utf-8").split("=", 1)
    return name, json.loads(data.rstrip().rstrip(";"))


def usable(edge, mode, season):
    """Minutes on this edge. The mixed trip also covers paths, so a road is faster."""
    if mode == "foot":
        return edge["foot"][season]
    minutes, walk = edge["mixed"][season], edge["foot"][season]
    if mode == "road" and (edge["ferry"] or None in (minutes, walk) or minutes >= walk):
        return None
    return minutes


def network_for(edges, mode, season):
    graph = defaultdict(list)
    for index, edge in enumerate(edges, 1):
        minutes = usable(edge, mode, season)
        if minutes is None:
            continue
        start, end = (tuple(edge["points"][i]) for i in (0, -1))
        cost = (minutes, edge["metres"], edge["wait"][season])
        graph[start].append((end, index, cost))
        graph[end].append((start, -index, cost))
    return graph


def nearest(network, rows, hospitals):
    """Give each hospital row its result, and the path when there is one to draw."""
    points = {k: tuple(v) for k, v in network["points"].items()}
    edges = network["edges"]
    shapes = {"edges": [edge["points"] for edge in edges]}
    graphs = {
        (mode, season): network_for(edges, mode, index)
        for mode in ("road", "foot", "ferry")
        for index, season in enumerate(SEASONS)
    }
    for row in rows:
        if row["destinationType"] != "hospital" or row["status"] == "not-applicable":
            continue
        graph = graphs[row["mode"], row["season"]]
        best, previous = shortest_paths(graph, points[row["settlementId"]])
        choices = []
        for h in hospitals:
            end = points[h["settlementId"]]
            if end in best:
                choices.append((best[end][0], h["id"], h["name"], end))
        if not choices:
            if row["status"] == "reachable":
                raise ValueError(f"Lost the trip {row['travelId']}")
            continue
        minutes, key, name, end = min(choices)
        _, metres, wait = best[end]
        path = []
        while end in previous:
            end, reference = previous[end]
            path.append(reference)
        ferries = {edges[abs(r) - 1]["ferry"] for r in path} - {None}
        row.update(
            status="reachable",
            minutes=max(1, round(minutes)) if path else 0,
            destinationId=key,
            destinationName=name,
            distanceKm=round(metres / 1000, 2),
            ferryRouteId=next(iter(ferries), None),
            ferryWaitMinutes=wait if ferries else None,
        )
        yield row["travelId"], path and route_coordinates(shapes, {"path": path[::-1]})


def update(collection, table, lines=None, digits=7):
    """Replace hospital features and keep the order of the table."""
    old = {f["properties"]["travelId"]: f for f in collection["features"]}
    features = []
    for key, row in table.items():
        feature = old.get(key)
        if lines is not None and row["destinationType"] == "hospital":
            if not lines.get(key):
                continue
            route = [[round(v, digits) for v in point] for point in lines[key]]
            feature = {
                "type": "Feature",
                "properties": None,
                "geometry": {"type": "LineString", "coordinates": route},
            }
        if feature:
            features.append({**feature, "properties": dict(row)})
    collection["features"] = features


def main():
    network = json.loads((DATA / "country/network.json").read_text(encoding="utf-8"))
    with (DATA / "health/facilities.csv").open(encoding="utf-8") as source:
        hospitals = [r for r in csv.DictReader(source) if "hospital" in r["level"]]
    script = ROOT / "assets/atlas-data.js"
    name, web = read_script(script)
    context = DATA / "context"
    saved = {
        kind: json.loads((context / f"travel-{kind}.geojson").read_text("utf-8"))
        for kind in ("times", "routes")
    }
    table = {
        f["properties"]["travelId"]: dict(f["properties"])
        for f in saved["times"]["features"]
    }
    lines = dict(nearest(network, table.values(), hospitals))

    for kind, collection in saved.items():
        update(collection, table, lines if kind == "routes" else None)
        update(web["travel"][kind], table, lines if kind == "routes" else None, 6)
        features = ",\n".join(
            json.dumps(f, ensure_ascii=False, separators=(",", ":"))
            for f in collection["features"]
        )
        (context / f"travel-{kind}.geojson").write_text(
            f'{{\n"type": "FeatureCollection",\n"name": "{collection["name"]}",\n'
            f'"features": [\n{features}\n]\n}}\n',
            encoding="utf-8",
        )
    payload = json.dumps(web, ensure_ascii=False, separators=(",", ":"))
    script.write_text(f"{name}={payload};\n", encoding="utf-8")
    with (context / "travel-times.csv").open("w", encoding="utf-8", newline="") as dest:
        writer = csv.DictWriter(dest, next(iter(table.values())), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table.values())


if __name__ == "__main__":
    main()
