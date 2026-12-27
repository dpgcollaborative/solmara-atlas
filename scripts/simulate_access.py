"""Estimate settlement-to-settlement journeys on Solmara's regional network.

Run with a solmara.gpkg, e.g.
    python simulate_access.py solmara.gpkg ST-0739 ST-0271 --mode ferry --season rainy

Use --directions for an ordered itinerary. Each step describes a directed
traversal of a road, trail or ferry with the wait at departure.
Use a value from crossing_ids with --close to remove that crossing for one run.
Results use fitted lengths and the settlement anchors. Regional hospital and office
scenarios use the same graph and costs. No household links, queues,
slope adjustment, or transfers between ferries are modelled.
"""

import argparse
import heapq
import json
import math
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

# Permissions, effective speeds (km/h) and ferry waits travel with each edge.
# The GeoPackage can be copied to a new simulation without its build inputs.
SEASONS = ("dry", "rainy")
MODES = ("foot", "road", "ferry")


def travel_cost(edge, season, mode):
    """Return elapsed minutes, metres and wait minutes, or None if disallowed."""
    if not edge[f"{season}_{mode}"]:
        return None
    speed = edge[f"{season}_{mode}_kmh"]
    if not isinstance(speed, (int, float)) or not math.isfinite(speed) or speed <= 0:
        raise ValueError(f"Invalid permitted speed: {speed}")
    wait = edge[f"{season}_wait_min"]
    metres = edge["length_m"]
    for label, amount in (("length", metres), ("wait", wait)):
        if (
            not isinstance(amount, (int, float))
            or not math.isfinite(amount)
            or amount < 0
        ):
            raise ValueError(f"Invalid edge {label}: {amount}")
    return metres * 0.06 / speed + wait, metres, wait


def regional_graph(edges, mode, season, blocked=()):
    """Keep isolation distinct from a seasonal or temporary loss of service."""
    graph = defaultdict(list)
    connected = set()
    for edge in edges:
        a, b = edge["from_node"], edge["to_node"]
        if edge[f"dry_{mode}"] or edge[f"rainy_{mode}"]:
            connected.update((a, b))
        if a in blocked or b in blocked:
            continue
        cost = travel_cost(edge, season, mode)
        if cost is not None:
            graph[a].append((b, edge, cost))
            if edge["bidirectional"]:
                graph[b].append((a, edge, cost))
    return graph, connected


def fastest(graph, start, end, sailing):
    """Dijkstra using minutes, then distance and wait to break ties."""
    # Visiting a port before boarding and after a crossing are distinct states.
    initial = (start, False)
    best = {initial: (0, 0, 0)}
    previous = {}
    queue = [(best[initial], initial)]
    while queue:
        cost, state = heapq.heappop(queue)
        if cost != best[state]:
            continue
        if state == (end, sailing):
            path = []
            while state != initial:
                parent, edge = previous[state]
                path.append((state[0], edge))
                state = parent
            return cost, path[::-1]
        node, boarded = state
        for dest, edge, step in graph[node]:
            vessel = edge["kind"] == "ferry"
            if vessel and (boarded or not sailing):
                continue
            target = (dest, boarded or vessel)
            candidate = tuple(a + b for a, b in zip(cost, step))
            if target not in best or candidate < best[target]:
                best[target] = candidate
                previous[target] = state, edge
                heapq.heappush(queue, (candidate, target))
    return None


def itinerary(nodes, path, mode, season, labels, crossings):
    """Report directed trips without assigning manoeuvres at unsurveyed junctions."""
    steps = []
    elapsed = 0.0
    for start, (end, edge) in zip(nodes[:-1], path, strict=True):
        minutes, metres, wait = travel_cost(edge, season, mode)
        elapsed += minutes
        if edge["kind"] == "ferry":
            movement = "ferry"
        elif mode != "foot" and edge[season + "_road"]:
            movement = "road"
        else:
            movement = "foot"
        steps.append(
            dict(
                edge_id=edge["edge_id"],
                name=edge["name"] or None,
                road_class=edge["class"],
                mode=movement,
                direction="forward" if start == edge["from_node"] else "reverse",
                from_node=start,
                to_node=end,
                from_name=labels[start],
                to_name=labels[end],
                length_m=round(metres, 3),
                speed_kmh=edge[f"{season}_{mode}_kmh"],
                wait_minutes=wait,
                minutes=round(minutes, 6),
                elapsed_minutes=round(elapsed, 2),
                crossing_id=crossings.get(end),
                ferry_id=edge["ferry_id"] if movement == "ferry" else None,
            )
        )
    return steps


def simulate(package, origin, destination, mode, season, close=None, directions=False):
    """Read the exported graph, then simulate a closure in memory only."""
    if mode not in MODES or season not in SEASONS:
        raise ValueError("Invalid mode or season")
    uri = Path(package).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        settlements = dict(
            db.execute(
                "SELECT settlement_id, node_id FROM transport_nodes WHERE settlement_id IS NOT NULL"
            )
        )
        for place in origin, destination:
            if place not in settlements:
                raise ValueError(f"Unknown settlement {place}")
        crossings = dict(db.execute("SELECT node_id, crossing_id FROM crossings"))
        if close is not None and close not in crossings.values():
            raise ValueError(f"Unknown crossing {close}")
        if directions:
            labels = dict(db.execute("SELECT node_id, name FROM transport_nodes"))
        db.row_factory = sqlite3.Row
        edges = db.execute("SELECT * FROM transport_edges ORDER BY edge_id")
        blocked = {node for node, crossing in crossings.items() if crossing == close}
        graph, connected = regional_graph(edges, mode, season, blocked)

    start, end = settlements[origin], settlements[destination]
    result = dict(
        origin=origin,
        destination=destination,
        mode=mode,
        season=season,
        closed_crossing=close,
        status="unreachable",
        km=None,
        minutes=None,
        wait_minutes=None,
        ferry_id=None,
        node_ids=[],
        edge_ids=[],
        crossing_ids=[],
    )
    if directions:
        result["steps"] = []
    if start not in connected or end not in connected:
        result["status"] = "off-network"
        return result
    route = fastest(graph, start, end, mode == "ferry")
    if route is None:
        return result
    (minutes, metres, wait), path = route
    nodes = [start] + [node for node, _ in path]
    if directions:
        result["steps"] = itinerary(nodes, path, mode, season, labels, crossings)
    result.update(
        status="reachable",
        km=round(metres / 1000, 3),
        minutes=round(minutes, 2),
        wait_minutes=wait,
        ferry_id=next(
            (edge["ferry_id"] for _, edge in path if edge["kind"] == "ferry"), None
        ),
        node_ids=nodes,
        edge_ids=[edge["edge_id"] for _, edge in path],
        crossing_ids=[crossings[n] for n in nodes if n in crossings],
    )
    return result


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("package", type=Path)
    parser.add_argument("origin", help="Origin settlement ID")
    parser.add_argument("destination", help="Destination settlement ID")
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--season", choices=SEASONS, required=True)
    parser.add_argument(
        "--close",
        metavar="CROSSING_ID",
        help="Block this crossing in both directions for all modes",
    )
    parser.add_argument(
        "--directions",
        action="store_true",
        help="Include directed route steps with elapsed times and named stops",
    )
    args = parser.parse_args()
    try:
        result = simulate(**vars(args))
    except (ValueError, sqlite3.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
