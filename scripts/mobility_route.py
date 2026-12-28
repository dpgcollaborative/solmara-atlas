"""Directional time and accessibility over a pilot graph. The destination is the tree root."""

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from mobility_profiles import cost


class Tree:
    def __init__(self, size):
        self.status = np.full(size, 3, np.uint8)
        self.seconds = np.full(size, np.inf)
        self.next_node = np.full(size, -1, np.int32)
        self.trees = []

    def path(self, origin):
        tier = self.status[origin]
        if tier == 3:
            return []
        tree = self.trees[tier]
        nodes = [int(origin)]
        while tree[nodes[-1]] >= 0:
            nodes.append(int(tree[nodes[-1]]))
        return nodes


class Network:
    def __init__(self, data):
        self.size = len(data["nodes"])
        rows = np.array(
            [[a, b, *fields] for a, b, _, _, *fields in data["edges"]], float
        ).T
        self.a, self.b = rows[:2].astype(int)
        self.fields = rows[2:-1]
        self.phase = rows[-1].astype(int)
        pairs = self.size * np.minimum(self.a, self.b) + np.maximum(self.a, self.b)
        for phase in (1, 2):
            subset = pairs[(self.phase == 0) | (self.phase == phase)]
            if len(np.unique(subset)) != len(subset) or np.any(self.a == self.b):
                raise ValueError("Duplicate or collapsed route")

    def solve(self, targets, profile, weather, upgrade, back=False, config=None):
        """One shortest path tree per severity. Never splice trees mid-route."""
        mask = (self.phase == 0) | (self.phase == (2 if upgrade else 1))
        a, b = self.a[mask], self.b[mask]
        # Dijkstra expands outwards. For trips to the target cost each reverse arc.
        left = np.r_[a, b]
        right = np.r_[b, a]
        length, grade, width, steps, surface, cross, rail, hazard = self.fields[:, mask]
        result = cost(
            profile,
            weather,
            length_m=length,
            grade_pct=np.array([grade, -grade]) * (1 if back else -1),
            width_m=width,
            steps=steps,
            surface=surface,
            crossfall_pct=cross,
            handrail=rail,
            barrier=hazard,
            config=config,
        )
        seconds = result.seconds.ravel()
        levels = result.status.ravel()
        trees = [Tree(self.size) for _ in targets]
        for tier in range(3):
            use = levels <= tier
            matrix = csr_matrix(
                (seconds[use], (left[use], right[use])), shape=(self.size, self.size)
            )
            distances, parents = dijkstra(
                matrix, indices=targets, return_predecessors=True
            )
            for route, dt, previous in zip(trees, distances, parents):
                route.trees.append(previous)
                found = np.isfinite(dt) & (route.status == 3)
                route.status[found] = tier
                route.seconds[found] = dt[found]
                route.next_node[found] = previous[found]
        return trees


def solve(data, target, profile, weather, upgrade, back=False, config=None):
    return Network(data).solve([target], profile, weather, upgrade, back, config)[0]
