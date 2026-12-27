"""Route between regional settlement anchors from the QGIS Python console.

    from qgis_network import RegionalNetwork
    network = RegionalNetwork("/path/to/solmara.gpkg", mode="ferry", season="rainy")
    trip = network.route("ST-0739", "ST-0271")

Each step follows a transport_edges feature in forward or reverse digitising
order. Minutes include waits. QGIS minimises elapsed minutes only, so equal
cost alternatives may differ from routes that also break ties by distance.
"""

import math

from osgeo import ogr
from qgis.analysis import QgsGraph, QgsGraphAnalyzer
from qgis.core import QgsPointXY


class RegionalNetwork:
    """Reuse a read-only GeoPackage snapshot for a mode, season and optional closure."""

    def __init__(self, package, mode, season, close=None):
        if mode not in ("foot", "road", "ferry"):
            raise ValueError(f"Unknown mode {mode}")
        if season not in ("dry", "rainy"):
            raise ValueError(f"Unknown season {season}")
        self.graph = QgsGraph()
        self.steps = {}
        self.settlements = {}
        self.connected = set()
        self.sailing = mode == "ferry"
        # Separate vertices at the same point before and after the crossing.
        # Only a ferry can switch states. There is no second boarding.
        states = (False, True) if self.sailing else (False,)
        self.vertices = {}
        with ogr.ExceptionMgr():
            db = ogr.Open(str(package), 0)
            for row in db.GetLayerByName("transport_nodes"):
                node = row["node_id"]
                if row["settlement_id"]:
                    self.settlements[row["settlement_id"]] = node
                point = QgsPointXY(*row.geometry().GetPoint()[:2])
                for boarded in states:
                    self.vertices[node, boarded] = self.graph.addVertex(point)
            crossings = {
                row["crossing_id"]: row["node_id"]
                for row in db.GetLayerByName("crossings")
            }
            if close is not None and close not in crossings:
                raise ValueError(f"Unknown crossing {close}")
            blocked = crossings.get(close)
            for row in db.GetLayerByName("transport_edges"):
                a, b = row["from_node"], row["to_node"]
                if row[f"dry_{mode}"] or row[f"rainy_{mode}"]:
                    self.connected.update((a, b))
                if blocked in (a, b) or not row[f"{season}_{mode}"]:
                    continue
                boat = row["kind"] == "ferry"
                if boat and not self.sailing:
                    continue
                speed = row[f"{season}_{mode}_kmh"]
                length, wait = row["length_m"], row[f"{season}_wait_min"]
                if (
                    not all(
                        isinstance(v, (int, float)) and math.isfinite(v)
                        for v in (speed, length, wait)
                    )
                    or speed <= 0
                    or length < 0
                    or wait < 0
                ):
                    raise ValueError(f"Invalid cost inputs for {row['edge_id']}")
                minutes = length / 1000 / speed * 60 + wait
                directions = [(a, b, "forward")]
                if row["bidirectional"]:
                    directions.append((b, a, "reverse"))
                for start, end, direction in directions:
                    step = dict(
                        edge_id=row["edge_id"],
                        from_node=start,
                        to_node=end,
                        direction=direction,
                        length_m=length,
                        minutes=minutes,
                        wait_minutes=wait,
                        ferry_id=row["ferry_id"] if boat else None,
                    )
                    for boarded in (False,) if boat else states:
                        edge = self.graph.addEdge(
                            self.vertices[start, boarded],
                            self.vertices[end, boarded or boat],
                            [minutes],
                        )
                        self.steps[edge] = step

    def route(self, origin, destination):
        """Return ordered steps, elapsed minutes and distance for settlement IDs."""
        for place in origin, destination:
            if place not in self.settlements:
                raise ValueError(f"Unknown settlement {place}")
        a, b = self.settlements[origin], self.settlements[destination]
        empty = dict(minutes=None, km=None, wait_minutes=None, steps=[])
        if a not in self.connected or b not in self.connected:
            return dict(status="off-network", **empty)

        start = self.vertices[a, False]
        end = self.vertices[b, self.sailing]
        tree, costs = QgsGraphAnalyzer.dijkstra(self.graph, start, 0)
        steps = []
        vertex = end
        while vertex != start:
            edge = tree[vertex]
            if edge == -1:
                return dict(status="unreachable", **empty)
            steps.append(self.steps[edge].copy())
            vertex = self.graph.edge(edge).fromVertex()
        steps.reverse()
        return dict(
            status="reachable",
            minutes=costs[end],
            km=sum(s["length_m"] for s in steps) / 1000,
            wait_minutes=sum(s["wait_minutes"] for s in steps),
            steps=steps,
        )
