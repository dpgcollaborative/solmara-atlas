"""Export national walking graphs in the five M1 layers, in EPSG:32744.

Step numbers always increase uphill. Flight geometry follows the supplied
endpoints, including S1 descents whose first riser is nearest the door.
The optional ninth flight field is the length of a midway landing.
"""

from collections import defaultdict

import numpy as np
import shapely as sh

from address_build import put
from mobility_gis import Writer as PilotWriter


def stair(data, index, links, doors):
    a, b, lane, count, width, rise, tread, end, *extra = data["flights"][index]
    (middle,) = extra or [0]
    key = data["key"]
    label = f"{key}/{lane}"
    if (
        count < 1
        or not np.isfinite([width, rise, tread, end, middle]).all()
        or min(width, rise, tread) <= 0
        or min(end, middle) < 0
        or (middle and count < 2)
    ):
        raise ValueError(f"{label}: invalid stair dimensions")
    matches = links[min(a, b), max(a, b), count]
    if len(matches) != 1:
        raise ValueError(f"{label}: expected one matching stair link")
    edge_index, edge = matches[0]
    p, q = np.array([data["nodes"][a], data["nodes"][b]], dtype=float)
    if not np.isfinite([p, q]).all() or abs(abs(q[2] - p[2]) - rise) > 0.005:
        raise ValueError(f"{label}: inconsistent flight rise")
    vector = q[:2] - p[:2]
    length = np.linalg.norm(vector)
    if length <= 0 or abs(length - (count * tread + 2 * end + middle)) > 0.005:
        raise ValueError(f"{label}: inconsistent flight run")
    axis = vector / length
    half = np.array([-axis[1], axis[0]]) * width / 2
    prefix = f"{key}/F{index}"
    common = (
        key,
        data["name"],
        index,
        edge_index,
        lane,
        a,
        b,
        edge[-1],
        count,
        width,
        rise,
        tread,
        end,
    )

    def across(station):
        centre = p[:2] + axis * station
        return [centre - half, centre + half]

    ascending = p[2] < q[2]
    split = count // 2
    levels = np.linspace(p[2], q[2], count + 1)
    steps = []
    for number in range(1, count + 1):
        i = number - 1 if ascending else count - number
        station = end + i * tread + (middle if i >= split else 0)
        base, top = sorted(map(float, levels[i : i + 2]))
        steps.append(
            (
                sh.LineString(across(station)),
                f"{prefix}/S{number}",
                *common,
                number,
                base,
                top,
            )
        )

    pads = []

    def pad(side, node, z, ring):
        shape = sh.Polygon(ring)
        if not shape.is_valid or shape.is_empty:
            raise ValueError(f"{label}: invalid {side} landing")
        pads.append((shape, f"{prefix}/{side}", *common, side, node, float(z)))

    if end:
        first, last = ("lower", "upper") if ascending else ("upper", "lower")
        pad(first, a, p[2], across(0) + across(end)[::-1])
        ring = across(length - end)
        if lane in doors:
            # S1 terrace edges taper to the gate over the last 40 cm.
            if doors[lane] != a or end <= 0.4:
                raise ValueError(f"{label}: inconsistent terrace approach")
            left, right = across(length - 0.4)
            ring.extend([right, q[:2], left])
        else:
            ring.extend(across(length)[::-1])
        pad(last, b, q[2], ring)
    if middle:
        pos = end + split * tread
        pad("middle", None, levels[split], across(pos) + across(pos + middle)[::-1])
    return steps, pads


class Writer(PilotWriter):
    """Reuse the M1 batches, spatial indices and atomic publication."""

    def add(self, data):
        super().add({**data, "flights": []})
        if not data["flights"]:
            return
        # Avoid scanning every edge again for each staircase in large places.
        links = defaultdict(list)
        for i, edge in enumerate(data["edges"]):
            if edge[7] > 0:
                a, b = edge[:2]
                links[min(a, b), max(a, b), edge[7]].append((i, edge))
        doors = {door: node for node, door, *_ in data["doors"]}
        for i in range(len(data["flights"])):
            steps, pads = stair(data, i, links, doors)
            put(self.db, "step_edges", steps)
            put(self.db, "landings", pads)
