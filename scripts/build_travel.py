"""Build the two-season facility matrix and compact paths for the offline map."""

import csv
import heapq
import json
import math
import shutil
import argparse
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/country"
SEASONS = ("dry", "rainy")
MODES = ("foot", "mixed")


def route_coordinates(data, trip):
    """Expand a signed, one-based edge list into longitude and latitude pairs."""
    line = []
    for ref in trip["path"]:
        edge = data["edges"][abs(ref) - 1]
        if ref < 0:
            edge = edge[::-1]
        if line and line[-1] != edge[0]:
            raise ValueError(f"Disconnected trip at edge {ref}")
        line.extend(edge[1:] if line else edge)
    return line


def adjacency(edges, mode, season):
    graph = defaultdict(list)
    for index, edge in enumerate(edges, 1):
        minutes = edge[mode][season]
        if minutes is None:
            continue
        start, end = tuple(edge["points"][0]), tuple(edge["points"][-1])
        cost = (minutes, edge["metres"], edge["wait"][season])
        graph[start].append((end, index, cost))
        graph[end].append((start, -index, cost))
    return graph


def shortest_paths(graph, start):
    """Minimise journey time, then distance. Price a wait only on the crossing edge."""
    best = {start: (0, 0, 0)}
    previous = {}
    queue = [(0, 0, 0, start)]
    while queue:
        minutes, metres, wait, point = heapq.heappop(queue)
        if (minutes, metres, wait) != best[point]:
            continue
        for dest, index, (dt, dm, dw) in graph.get(point, []):
            cost = (minutes + dt, metres + dm, wait + dw)
            if cost >= best.get(dest, (math.inf, math.inf, math.inf)):
                continue
            best[dest] = cost
            previous[dest] = (point, index)
            heapq.heappush(queue, (*cost, dest))
    return best, previous


def build(network, country):
    points = {k: tuple(v) for k, v in network["points"].items()}
    origins = [row["id"] for row in country["homes"]] + [
        row["place_id"] for row in country["places"]
    ]
    destinations = [s["id"] for s in country["sites"]]
    off = set(network["offNetwork"])
    # A visiting office can be a short walk away even in an isolated community.
    off.update(s["id"] for s in country["sites"] if s["settlementId"] in off)
    trips = {}
    for index, season in enumerate(SEASONS):
        for mode in MODES:
            graph = adjacency(network["edges"], mode, index)
            for origin in origins:
                best, previous = shortest_paths(graph, points[origin])
                for site in destinations:
                    end = points[site]
                    key = "/".join([origin, site, season, mode])
                    if end not in best:
                        status = (
                            "off-network"
                            if origin in off or site in off
                            else "unreachable"
                        )
                        trips[key] = dict(
                            status=status,
                            minutes=None,
                            metres=None,
                            ferryWait=None,
                            path=[],
                        )
                        continue
                    minutes, distance, wait = best[end]
                    path = []
                    while end in previous:
                        end, ref = previous[end]
                        path.append(ref)
                    trips[key] = dict(
                        status="reachable",
                        minutes=max(1, round(minutes)) if path else 0,
                        metres=round(distance),
                        ferryWait=wait,
                        path=path[::-1],
                    )
    return {"edges": [e["points"] for e in network["edges"]], "trips": trips}


def export(data, app_map):
    payload = json.dumps(data, separators=(",", ":"))
    (DATA / "travel.json").write_text(payload + "\n", encoding="utf-8")
    asset = ROOT / "assets/travel-data.js"
    asset.write_text("globalThis.solmaraTravel = " + payload + ";\n", encoding="utf-8")
    if app_map:
        shutil.copyfile(asset, app_map / asset.name)
    fields = (
        "originId",
        "siteId",
        "season",
        "mode",
        "status",
        "minutes",
        "metres",
        "ferryWait",
    )
    with (DATA / "facility-travel.csv").open("w", newline="", encoding="utf-8") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(fields)
        for key, row in sorted(data["trips"].items()):
            writer.writerow([*key.split("/"), *(row[field] for field in fields[4:])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--app-map", type=Path, help="Copy travel data to the premises map"
    )
    args = parser.parse_args()
    network = json.loads((DATA / "network.json").read_text())
    country = json.loads((DATA / "map.json").read_text())
    export(build(network, country), args.app_map)
