"""Public G2 journeys between M2 settlement stops. Only build needs GIS libraries."""

from collections import defaultdict
from contextlib import closing
import heapq
import math
from pathlib import Path
import sqlite3


def _seconds(minutes):
    if minutes is None:
        return None
    if not math.isfinite(minutes) or minutes < 0:
        raise ValueError("Invalid regional travel time")
    return minutes * 60


def build(reference: Path) -> dict:
    """Use EPSG:32744 polylines for drawing, retaining G2 distance and cost units.

    Costs are converted to seconds in [dry, rainy] order and already include
    waiting. A null entry prohibits travel. G2 splits a few edges to attach
    private walks. Keep the public parents intact for interchange journeys.
    """
    from address_build import projected

    uri = (reference / "solmara.gpkg").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute(
            "SELECT 1 FROM model_releases WHERE id='2026.8-G2'"
        ).fetchone():
            raise ValueError("Expected the G2 reference")
        places = dict(db.execute("SELECT id,node_id FROM net_stops WHERE kind='place'"))
        edges = []
        for row, line in projected(db, "net_edges"):
            if row["kind"] == "approach":
                continue
            edge = {
                "id": row["id"],
                "a": row["from_node"],
                "b": row["to_node"],
                "xy": [list(p) for p in line.coords],
                "name": row["name"] or "",
                "class": row["class"],
                "kind": row["kind"],
                "modelled": bool(row["modelled"]),
                "m": row["length_m"],
                "ferry": row["ferry_id"] or "",
            }
            seasons = ("dry", "rainy")
            for key in ("walk", "mixed", "wait"):
                edge[key] = [_seconds(row[f"{s}_{key}_min"]) for s in seasons]
            edge["vehicle"] = [bool(row[f"{s}_vehicle"]) for s in seasons]
            if not math.isfinite(edge["m"]) or edge["m"] < 0 or None in edge["wait"]:
                raise ValueError(f"Invalid regional edge {edge['id']}")
            edges.append(edge)
    return {"places": places, "edges": edges}


def paths(network, from_place, mode, weather, closed=()) -> dict:
    """Return reachable places, minimizing elapsed seconds, metres, then wait.

    Positive one-based edge numbers follow a to b. Negative numbers reverse
    that geometry. Storm uses rainy land costs and suspends both sailings.
    Explicit closures accept public edge IDs or ferry IDs in either direction.
    """
    places = network["places"]
    if from_place not in places:
        raise ValueError(f"Unknown settlement {from_place}")
    if mode not in ("walk", "mixed") or weather not in ("dry", "rain", "storm"):
        raise ValueError("Invalid regional mode or weather")
    season = 0 if weather == "dry" else 1
    blocked = set(closed)
    if blocked:
        known = {e["id"] for e in network["edges"]}
        known.update(e["ferry"] for e in network["edges"] if e["ferry"])
        if unknown := blocked - known:
            raise ValueError(f"Unknown regional closure {sorted(unknown)}")
    graph = defaultdict(list)
    for i, edge in enumerate(network["edges"], 1):
        seconds = edge[mode][season]
        if seconds is None or edge["id"] in blocked:
            continue
        if edge["ferry"] and (weather == "storm" or edge["ferry"] in blocked):
            continue
        a, b = edge["a"], edge["b"]
        cost = seconds, edge["m"], edge["wait"][season]
        graph[a].append((b, i, cost))
        graph[b].append((a, -i, cost))

    origin = places[from_place]
    best = {origin: (0, 0, 0)}
    parent = {}
    queue = [(best[origin], origin)]
    while queue:
        cost, node = heapq.heappop(queue)
        if cost != best[node]:
            continue
        for other, signed, (seconds, metres, wait) in graph[node]:
            candidate = (cost[0] + seconds, cost[1] + metres, cost[2] + wait)
            if other not in best or candidate < best[other]:
                best[other] = candidate
                parent[other] = node, signed
                heapq.heappush(queue, (candidate, other))

    result = {}
    for place, node in places.items():
        if node not in best:
            continue
        seconds, metres, wait = best[node]
        route = []
        while node != origin:
            node, signed = parent[node]
            route.append(signed)
        result[place] = dict(
            seconds=seconds, metres=metres, wait=wait, edges=route[::-1]
        )
    return result
