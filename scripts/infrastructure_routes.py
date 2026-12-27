"""Seasonal nearest service on G2, including both ends of a trip along the same edge."""

from collections import defaultdict
import csv
from dataclasses import dataclass
import gzip
import heapq
import math

import numpy as np
from national_transport import Router


@dataclass(frozen=True)
class Target:
    id: str
    stop: str = ""
    edge: str = ""
    fraction: float = 0.0
    dry: float = 0.0
    rainy: float = 0.0
    door: str = ""


def target(row):
    """Fixed G2 stop, unlocated planning stop or the walk to a specific A4 unit."""
    return Target(
        row["site_id"],
        row["stop_id"],
        row["edge_id"],
        float(row["fraction"] or 0),
        float(row["dry_walk_min"] or 0),
        float(row["rainy_walk_min"] or 0),
        row["door_id"],
    )


class Homes:
    """One demand origin per inhabited A4 entrance in stable edge order."""

    def __init__(self, reference):
        self.network = Router(reference / "solmara.gpkg")
        groups = defaultdict(list)
        with gzip.open(
            reference / "walks/effective.csv.gz", "rt", encoding="utf-8", newline=""
        ) as stream:
            for r in csv.DictReader(stream):
                if int(r["residents"]) > 0:
                    groups[r["edge_id"]].append(
                        (
                            r["door_id"],
                            r["place_id"],
                            int(r["residents"]),
                            int(r["households"]),
                            float(r["fraction"]),
                            float(r["dry_walk_min"]),
                            float(r["rainy_walk_min"]),
                            *(
                                float(r[s + "_" + k + "_min"] or "inf")
                                for s in ("dry", "rainy")
                                for k in ("hospital", "suspended")
                            ),
                        )
                    )
        self.sections = {}
        data = []
        for edge, rows in sorted(groups.items()):
            if self.network.edges[edge]["ferry_id"]:
                raise ValueError(f"Door on sailing {edge}")
            self.sections[edge] = slice(len(data), len(data) + len(rows))
            data.extend(rows)
        arrays = [np.array(x) for x in zip(*data, strict=True)]
        self.ids, self.places, self.people, self.homes, self.fraction = arrays[:5]
        self.index = {k: i for i, k in enumerate(self.ids)}
        self.walk = dict(dry=arrays[5], rainy=arrays[6])
        self.control = dict(
            zip(
                [(s, c) for s in self.walk for c in (False, True)],
                arrays[7:],
                strict=True,
            )
        )
        self.place_ids, self.group = np.unique(self.places, return_inverse=True)
        self.group = self.group.reshape(-1)
        if not np.all((0 <= self.fraction) & (self.fraction <= 1)):
            raise ValueError("Invalid A4 entrance fraction")


def envelope(rows):
    """Cumulative minima of (cost, target) looking along one direction of an edge."""
    best = (math.inf, -1)
    times, ids = [], []
    for _, cost, index in rows:
        best = min(best, (cost, index))
        times.append(best[0])
        ids.append(best[1])
    return np.array(times), np.array(ids)


class Search:
    """One reverse search. Regional costs already include G2 crossing and sailing waits."""

    def __init__(self, network, targets, season, closed=()):
        if season not in ("dry", "rainy"):
            raise ValueError("Expected dry or rainy")
        graph, blocked = network._graph("mixed", season, closed)
        self.active = {key for edges in graph.values() for _, key, _ in edges}
        self.network, self.season = network, season
        self.cost = season + "_mixed_min"
        self.on_edge = defaultdict(list)
        self.best = {}
        self.ids = []
        self.entrances = {}
        queue = []

        def offer(node, minutes, idx):
            cost = minutes, idx
            if node not in blocked and cost < self.best.get(node, (math.inf, -1)):
                self.best[node] = cost
                heapq.heappush(queue, (*cost, node))

        for idx, t in enumerate(sorted(targets, key=lambda s: s.id)):
            if (
                not t.id
                or self.ids[-1:] == [t.id]
                or bool(t.stop) == bool(t.edge)
                or not (
                    0 <= t.fraction <= 1
                    and all(math.isfinite(v) and v >= 0 for v in (t.dry, t.rainy))
                )
            ):
                raise ValueError(f"Invalid target {t.id}")
            self.ids.append(t.id)
            if t.door:
                self.entrances.setdefault(t.door, idx)
            approach = getattr(t, season)
            if t.stop:
                offer(network._node(t.stop), approach, idx)
            else:
                edge = network.edges[t.edge]
                if edge["ferry_id"]:
                    raise ValueError("An access point cannot lie mid-sailing")
                if t.edge not in self.active:
                    continue
                dt = edge[self.cost]
                offer(edge["from_node"], approach + t.fraction * dt, idx)
                offer(edge["to_node"], approach + (1 - t.fraction) * dt, idx)
                self.on_edge[t.edge].append((t.fraction, approach, idx))
        while queue:
            minutes, index, node = heapq.heappop(queue)
            if (minutes, index) != self.best[node]:
                continue
            for other, _, (cost, _, _) in graph.get(node, ()):
                offer(other, minutes + cost, index)

    def at(self, key, f, walk):
        edge = self.network.edges[key]
        if key not in self.active:
            return np.full(len(f), np.inf), np.full(len(f), -1)
        dt = edge[self.cost]
        t, i = self.best.get(edge["from_node"], (math.inf, -1))
        times, ids = t + f * dt, np.full(len(f), i)

        def consider(cost, index):
            take = (cost < times) | ((cost == times) & (index < ids))
            np.copyto(times, cost, where=take)
            np.copyto(ids, index, where=take)

        t, i = self.best.get(edge["to_node"], (math.inf, -1))
        consider(t + (1 - f) * dt, i)
        if key in self.on_edge:
            # At f, a target x<=f costs dt*f+(approach-dt*x). Reverse for x>=f.
            # Two sorted prefix scans avoid a dense door by destination matrix.
            for sign in (1, -1):
                rows = sorted(
                    (sign * x, w - sign * x * dt, i) for x, w, i in self.on_edge[key]
                )
                d, k = envelope(rows)
                p = np.searchsorted([r[0] for r in rows], sign * f, side="right") - 1
                consider(
                    np.where(p >= 0, np.maximum(d[p] + sign * f * dt, 0.0), np.inf),
                    k[p],
                )
        return times + walk, ids

    def all(self, home):
        times = np.empty(len(home.ids))
        idx = np.empty(len(home.ids), dtype=int)
        for key, j in home.sections.items():
            times[j], idx[j] = self.at(key, home.fraction[j], home.walk[self.season][j])
        # Residents above a candidate shop already share its public entrance.
        for door, destination in self.entrances.items():
            if door in home.index:
                origin = home.index[door]
                times[origin], idx[origin] = 0.0, destination
        return times, idx
