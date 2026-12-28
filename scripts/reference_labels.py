"""Reissue generated locators on a staged register with the G2 geometry.

The A3 and G2 layouts describe the same date. Prior words remain searchable
against their original door IDs without implying a household move or inventing
an effective date. Coordinates and walks are never altered by this step.
"""

from collections import Counter, defaultdict
from itertools import combinations
import math
import random
from zlib import crc32

import numpy as np
import shapely as s

from address_build import TREES, character, geom
from address_model import ROOTS, numbers


def chains(lines):
    """Continue through the straightest junctions, never across a gap.

    G2 divides streets into short sections. Pair each end with at most one
    other end within 40 degrees of straight ahead, then collect each run.
    """
    ends = defaultdict(list)
    for i, line in enumerate(lines):
        a, b = line.coords[0], line.coords[-1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length:
            ends[a].append((i, dx / length, dy / length))
            ends[b].append((i, -dx / length, -dy / length))
    links = defaultdict(list)
    for junction in ends.values():
        used = set()
        choices = [
            (x * u + y * v, i, j) for (i, x, y), (j, u, v) in combinations(junction, 2)
        ]
        for dot, i, j in sorted(choices):
            if dot > -math.cos(math.radians(40)):
                break
            if i not in used and j not in used:
                links[i].append(j)
                links[j].append(i)
                used.update((i, j))
    seen = set()
    for i in range(len(lines)):
        if i not in seen:
            stack, group = [i], []
            while stack:
                j = stack.pop()
                if j not in seen:
                    seen.add(j)
                    group.append(j)
                    stack.extend(links[j])
            yield group


def names(place, reserved):
    # Avoid recycling old streets at another location within this settlement.
    maritime = {
        "Bay",
        "Salt",
        "Anchor",
        "Dune",
        "Inlet",
        "Net",
        "Oyster",
        "Sea",
        "Tide",
        "Wharf",
    }
    roots = set(ROOTS + TREES) - {"Upper", "West", "East", "North", "Gate"}
    if place["style"] not in ("Port approaches", "Shoreline lanes"):
        roots -= maritime
    roots.update(
        "Wren Heron Finch Martin Robin Weaver Swift Dove Lark Egret Sparrow Falcon Crane Bee Cricket Butterfly".split()
    )
    endings = "Lane Street Row Way Close Road Court Place Walk Grove Terrace Mews Avenue Drive".split()
    rng = random.Random(crc32(place["id"].encode()))
    for prefix in ("", "Old ", "Little ", "New "):
        choices = [
            f"{prefix}{stem} {end}"
            for stem in sorted(roots)
            for end in endings
            if stem != end and f"{prefix}{stem} {end}" not in reserved
        ]
        rng.shuffle(choices)
        yield from choices


def routes(db, place, doors, gates, fixed):
    """Name continuous local frontages and recover lost written street names."""
    key = place["id"]
    lanes = db.execute(
        """
        SELECT id,geom,name FROM main.lanes WHERE place_id=? AND kind IN ('path','lane')
        ORDER BY id""",
        (key,),
    ).fetchall()
    blank = [r for r in lanes if not r["name"]]
    sections = [geom(r["geom"]) for r in blank]
    groups = list(chains(sections))
    lines = np.array(
        [
            s.line_merge(s.MultiLineString([sections[i] for i in group]))
            for group in groups
        ],
        dtype=object,
    )
    labels = [None] * len(lines)
    inherited = defaultdict(list)
    for r in lanes:
        if r["name"]:
            inherited[r["name"]].append(geom(r["geom"]))
    for blob, name in db.execute(
        """
        SELECT geom,name FROM g2.axes WHERE place_id=? AND name<>'' ORDER BY id""",
        (key,),
    ):
        inherited[name].append(geom(blob))
    # The Eastmere plan and several other old fronts survive in pieces.
    # A name elsewhere in the locality cannot establish a street frontage.
    retained = set()
    for i, door in enumerate(doors):
        streets = inherited.get(door["street"])
        if streets and door["stationary"] and s.distance(streets, gates[i]).min() <= 50:
            retained.add(i)
    # Written street names can survive without an exact centreline. Carry
    # the name to the nearest free local approach to its protected address.
    known = set(inherited)
    for i, door in enumerate(doors):
        name = door["street"]
        if fixed[i] and name and name not in known:
            for j in np.argsort(s.distance(lines, gates[i]), kind="stable"):
                if not labels[j] and lines[j].distance(gates[i]) <= 100:
                    labels[j] = name
                    known.add(name)
                    break
            else:
                raise ValueError(f"No nearby route for {door['id']} on {name}")
    # A frontage is a locator, not necessarily the shortest walk. Do not
    # number new properties on a market perimeter, trail or civic access spur.
    candidates = [i for i in range(len(groups)) if not labels[i]]
    proposals = names(place, known | {d["street"] for d in doors})
    chosen = {}
    if candidates:
        tree = s.STRtree(lines[candidates])
        nearest = np.array(candidates)[tree.nearest(gates)]
        gaps = s.distance(gates, lines[nearest])
        for i, door in enumerate(doors):
            if fixed[i] or i in retained or not door["street"] or gaps[i] > 50:
                continue
            j = nearest[i]
            if labels[j] is None:
                labels[j] = next(proposals)
            chosen[i] = (labels[j], lines[j])
    updates = [
        (labels[j], blank[i]["id"])
        for j, group in enumerate(groups)
        if labels[j]
        for i in group
    ]
    db.executemany("UPDATE main.lanes SET name=? WHERE id=?", updates)
    return chosen, retained, len(updates)


def bearings(db, place, centre, gates):
    marks = [
        (geom(g), name.lower())
        for g, name in db.execute(
            "SELECT geom,name FROM main.landmarks WHERE place_id=? ORDER BY id",
            (place["id"],),
        )
    ]
    if not marks or place["zone"] != "remote-highland":
        village = marks or place["zone"] in ("remote-highland", "outer-island")
        marks.append((centre, "the village centre" if village else "the town centre"))
    xy = s.get_coordinates(gates)
    delta = xy[:, None, :] - s.get_coordinates([p for p, _ in marks])
    nearest = np.argmin(np.sum(delta**2, axis=2), axis=1)
    directions = (
        "east",
        "north-east",
        "north",
        "north-west",
        "west",
        "south-west",
        "south",
        "south-east",
    )
    for i, j in enumerate(nearest):
        x, y = delta[i, j]
        direction = directions[round(math.atan2(y, x) * 4 / math.pi) % 8]
        distance = round(math.hypot(x, y) / 5) * 5
        yield (
            f"{distance} m {direction} of {marks[j][1]}"
            if distance
            else f"Beside {marks[j][1]}"
        )


def number_fronts(fronts, gates, doors):
    if not fronts:
        return {}
    ids = list(fronts)
    lines = np.array([fronts[i][1] for i in ids])
    station = s.line_locate_point(lines, gates[ids])
    start = s.get_coordinates(
        s.line_interpolate_point(lines, np.maximum(0, station - 1))
    )
    end = s.get_coordinates(s.line_interpolate_point(lines, station + 1))
    u, v = (end - start).T
    x, y = (s.get_coordinates(gates[ids]) - start).T
    sides = np.where(u * y - v * x > 0, 1, -1)
    order = [
        (fronts[i][0], side, distance)
        for i, side, distance in zip(ids, sides, station, strict=True)
    ]
    reserved = {(r["street"], r["number"]) for r in doors if r["number"]}
    return dict(zip(ids, numbers(order, reserved), strict=True))


def apply(db):
    """The caller supplies read-only a3 and g2 attachments and owns the transaction."""
    protected = {
        r[0]
        for r in db.execute("""
        SELECT context_door_id FROM main.address_cases UNION SELECT target_door_id FROM main.address_cases
        UNION SELECT door_id FROM main.address_aliases WHERE kind='disputed'""")
    }
    protected.add("D-0516-134805")
    metrics = Counter()
    for place in db.execute("""
        SELECT p.*,p.id place_id,g.style FROM main.localities p JOIN g2.localities g USING(id) ORDER BY p.id"""):
        key = place["id"]
        doors = db.execute(
            """
            SELECT d.id,d.basis,d.site_id,a.label,a.street,a.number,a.number_state,a.neighbourhood,
                   b.parcel_id,b.geom footprint,g.geom gate,g.geom=old.geom stationary
            FROM main.doors d JOIN main.structures b ON b.id=d.building_id
            JOIN main.gates g ON g.door_id=d.id JOIN a3.doors a ON a.id=d.id
            JOIN a3.gates old ON old.door_id=d.id
            WHERE d.place_id=? ORDER BY d.id""",
            (key,),
        ).fetchall()
        if not doors:
            continue
        centre = geom(place["geom"])
        radius = math.sqrt(place["area_ha"] * 10000 / math.pi)
        gates = np.array([geom(d["gate"]) for d in doors])
        offsets = s.get_coordinates(
            s.centroid([geom(d["footprint"]) for d in doors])
        ) - s.get_coordinates(centre)
        hoods = [character(place, x, y, radius) for x, y in offsets]
        fixed = [
            d["basis"] != "generated" or d["site_id"] or d["id"] in protected
            for d in doors
        ]
        chosen, retained, count = routes(db, place, doors, gates, fixed)
        metrics["named_segments"] += count
        numbered = number_fronts(
            {i: v for i, v in chosen.items() if doors[i]["number"]}, gates, doors
        )
        updates, aliases, lots = [], [], {}
        for i, (door, direction) in enumerate(
            zip(doors, bearings(db, place, centre, gates), strict=True)
        ):
            label, street, number, state = (
                door[k] for k in ("label", "street", "number", "number_state")
            )
            if not fixed[i] and i not in retained:
                if i in chosen:
                    street = chosen[i][0]
                    number = numbered.get(i)
                    label = f"{number} {street}" if number else f"Gate on {street}"
                elif street or " m " in label and " of the " in label:
                    label, number, street, state = direction, None, None, "inapplicable"
            metrics[state] += 1
            if label != door["label"]:
                aliases.append((door["id"], door["label"]))
            if hoods[i] != door["neighbourhood"]:
                lots[door["parcel_id"]] = hoods[i]
            if label != door["label"] or hoods[i] != door["neighbourhood"]:
                updates.append((label, number, street, state, hoods[i], door["id"]))
        db.executemany(
            """
            UPDATE main.doors SET label=?, number=?, street=?, number_state=?, neighbourhood=? WHERE id=?""",
            updates,
        )
        db.executemany(
            "UPDATE main.lots SET neighbourhood=? WHERE id=?",
            ((v, k) for k, v in lots.items()),
        )
        db.executemany(
            """
            INSERT INTO main.address_aliases(door_id,label,kind,evidence)
            VALUES(?,?,'alternate','2026.8-A3 layout before G2. Lookup only. Use current directions.')""",
            aliases,
        )
        metrics["changed_labels"] += len(aliases)
        metrics["changed_neighbourhoods"] += len(lots)
    return dict(metrics)
