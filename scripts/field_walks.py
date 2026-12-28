"""Door to hospital over the 2026.8 field network. Run after sealing A3.

One record per A3 walk. Use residents as weights once. The known-steps screen
rejects this particular approach if it uses a step lane or a terrace stair.
It does not search for another gate or certify the rest of the route.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import gzip
from hashlib import file_digest
from io import TextIOWrapper
import json
from pathlib import Path
import sqlite3

import numpy as np
import shapely as sh

from map_districts import shapes
from national_transport import Router
from place_setting import UTM, WGS

SPEEDS = {"dry": 3, "rainy": 2}
SUSPENDED = "FR-02"


def read(path):
    return sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True)


def gaps(paths, edges, fractions):
    """Check normalized distance along each projected edge without clamping."""
    f = np.asarray(fractions, dtype=float)
    if not ((f >= 0) & (f <= 1)).all():
        raise ValueError("Invalid edge fraction")
    return sh.distance(
        sh.get_point(paths, -1), sh.line_interpolate_point(edges, f, normalized=True)
    )


def stair_band(lines):
    # Interpolated vertices lie within a few nanometres of the lane centre.
    region = sh.union_all(sh.buffer(lines, 1e-6))
    sh.prepare(region)
    return region


def step_distances(paths, band):
    near = sh.intersects(band, paths)
    result = np.zeros(len(paths))
    # Discard point contacts and transverse crossings in the thin buffer.
    result[near] = sh.length(sh.intersection(np.asarray(paths)[near], band))
    result[result < 0.01] = 0
    return result


def join(edge, fraction, cost, nodes):
    """Try both directions along the public edge to reverse-search labels."""
    if edge[cost] is None:
        return None, None
    best = None
    for node, part in ((edge["from_node"], fraction), (edge["to_node"], 1 - fraction)):
        if node in nodes:
            t, m, w, site = nodes[node]
            label = (t + part * edge[cost], m + part * edge["length_m"], w, site)
            if best is None or label < best:
                best = label
    return (best[0], best[3]) if best else (None, None)


def approaches(db, lines, band, checks, perimeter):
    """Stream metric checks. Verify the original A3 endpoints before overrides."""
    cursor = db.execute("""
        SELECT w.id,w.door_id,w.place_id,d.site_id,d.residents,d.households,
               w.edge_id,w.fraction,w.distance_m,w.max_grade_pct,w.geom,d.geom,g.geom
        FROM walks w JOIN doors d ON w.door_id=d.id AND w.place_id=d.place_id
        JOIN gates g ON w.door_id=g.door_id ORDER BY w.fid
    """)
    while rows := cursor.fetchmany(8192):
        paths = shapes(r[10] for r in rows)
        edges = [lines[r[6]] for r in rows]
        errors = gaps(paths, edges, [r[7] for r in rows])
        lengths = sh.length(paths)
        absolute = np.abs(lengths - [r[8] for r in rows])
        doors = shapes(r[11] for r in rows)
        gates = shapes(r[12] for r in rows)
        door_gap = sh.distance(sh.get_point(paths, 0), doors)
        gate_gap = sh.distance(sh.get_point(paths, 1), gates)
        for label, values, limit in (
            ("end_gap_m", errors, 0.001),
            ("door_gap_m", door_gap, 0.001),
            ("gate_gap_m", gate_gap, 0.001),
            ("length_rounding_m", absolute, 0.000501),
        ):
            bad = np.flatnonzero(~(values <= limit))
            if bad.size:
                raise ValueError(f"{label} mismatch for {rows[bad[0]][0]}")
            checks[label] = max(checks.get(label, 0), float(values.max()))
        lanes = step_distances(paths, band)
        contacts = sh.intersects(perimeter, paths)
        for row, shape, distance, stair, contact in zip(
            rows, paths, lengths, lanes, contacts, strict=True
        ):
            yield row[:10], shape, float(distance), float(stair), contact


def first_contact(path, ring):
    """Earliest legal ring entry, including point crossings and shared lines.

    Start at the gate so a road crossing the private spur cannot skip it.
    Either adjoining edge is equivalent at a node. Break ties by edge ID.
    """
    door, gate, *rest = path.coords
    run = sh.Point(door).distance(sh.Point(gate))
    tail = sh.LineString([gate, *rest]) if rest else sh.Point(gate)
    hits = []
    for key, line in ring.items():
        for xy in sh.get_coordinates(line.intersection(tail)):
            point = sh.Point(xy)
            along = tail.project(point) if rest else 0
            hits.append((run + along, key, line.project(point, normalized=True), point))
    if hits:
        distance, key, f, point = min(hits, key=lambda hit: hit[:3])
        return key, f, distance, point
    return None


def contact_record(record, path, point, row, edges, routes):
    """Retain the A3 instruction and quantify its difference from early entry."""
    lon, lat = WGS(point.x, point.y)
    old_edge, old_fraction = record[6:8]
    fields = {
        k: row[k]
        for k in (
            "walk_id",
            "door_id",
            "place_id",
            "site_id",
            "residents",
            "edge_id",
            "fraction",
            "plan_m",
            "effective_m",
        )
    }
    fields.update(
        plan_edge_id=old_edge,
        plan_fraction=old_fraction,
        easting=round(point.x, 6),
        northing=round(point.y, 6),
        longitude=round(lon, 10),
        latitude=round(lat, 10),
        removed_m=round(max(0, path.length - path.project(point)), 6),
    )
    for season, speed in SPEEDS.items():
        onward, _ = join(edges[old_edge], old_fraction, *routes[season, "hospital"])
        prior = path.length * 0.06 / speed + onward
        fields[season + "_saved_s"] = round(
            (prior - row[season + "_hospital_min"]) * 60, 4
        )
    return fields


def networks(router, hospitals):
    result = {}
    for season in SPEEDS:
        for scenario, mode, closures in (
            ("hospital", "mixed", ()),
            ("foot", "walk", ()),
            ("suspended", "mixed", (SUSPENDED,)),
        ):
            labels, _ = router._search(hospitals, mode, season, closures)
            result[season, scenario] = (f"{season}_{mode}_min", labels)
    return result


def journey(edge, fraction, networks, hospitals, site, length, blocked, people, counts):
    row = {}
    for season, speed in SPEEDS.items():
        approach = length * 0.06 / speed
        row[season + "_walk_min"] = round(approach, 7)
        for scenario in ("hospital", "foot", "suspended"):
            cost, labels = networks[season, scenario]
            minutes, target = join(edge, fraction, cost, labels)
            if site in hospitals:
                minutes, target = 0.0, site
            elif minutes is not None:
                minutes += approach
            row[f"{season}_{scenario}_min"] = (
                None if minutes is None else round(minutes, 7)
            )
            if scenario == "hospital":
                row[season + "_site"] = target
                row[season + "_no_steps_min"] = (
                    None if blocked else row[season + "_hospital_min"]
                )
                counts[season + "_no_steps_within_hour"] += people * int(
                    not blocked and minutes is not None and minutes <= 60
                )
            prefix = season if scenario == "hospital" else f"{season}_{scenario}"
            counts[prefix + "_within_hour"] += people * int(
                minutes is not None and minutes <= 60
            )
            counts[prefix + "_unreachable"] += people * int(minutes is None)
    return row


def calculate(field, national, out):
    """Compute one output directory from a specified network and staged register."""
    router = Router(national)
    with closing(read(national)) as db:
        hospitals = tuple(
            r[0]
            for r in db.execute(
                "SELECT id FROM services WHERE kind IN ('district-hospital','referral-hospital') ORDER BY id"
            )
        )
    with closing(read(field / "market/market.gpkg")) as patch:
        market = {r[0] for r in patch.execute("SELECT id FROM net_edges")}
        # The patch preserves the shared UTM coordinates. A WGS84 round trip
        # shifts lines by nanometres and can erase an exact overlap.
        ring = {
            k: shapes([b])[0]
            for k, b in patch.execute(
                "SELECT id,geom FROM net_edges WHERE name='Market Square' AND kind='street'"
            )
        }
    if not market <= router.edges.keys() or len(hospitals) != 5:
        raise ValueError("Expected the field market network and five hospitals")
    with (field / "terraces/terraces.csv").open(newline="", encoding="utf-8") as file:
        sites = {r["walk_id"]: r for r in csv.DictReader(file)}
    lines = {
        k: sh.transform(sh.LineString(e["coordinates"]), UTM, interleaved=False)
        for k, e in router.edges.items()
    }
    if not ring or any(
        not line.equals_exact(lines[k], 0.001) for k, line in ring.items()
    ):
        raise ValueError("Market ring does not match the national graph")
    perimeter = sh.union_all(list(ring.values()))
    sh.prepare(perimeter)
    spurs = {
        e["name"]: lines[k]
        for k, e in router.edges.items()
        if k in market and e["kind"] == "approach"
    }
    contacts = []
    routes = networks(router, hospitals)
    out.mkdir(parents=True, exist_ok=False)
    places = defaultdict(Counter)
    checks = {}
    with (
        closing(read(field / "addresses/addresses.gpkg")) as db,
        (out / "changes.csv").open("x", encoding="utf-8", newline="") as changes,
        gzip.GzipFile(
            out / "effective.csv.gz", mode="xb", mtime=0, compresslevel=5
        ) as raw,
        TextIOWrapper(raw, encoding="utf-8", newline="") as all_rows,
    ):
        control = {
            key: (h, n)
            for key, h, n in db.execute(
                "SELECT id,households,residents FROM localities"
            )
        }
        band = stair_band(
            shapes(
                r[0] for r in db.execute("SELECT geom FROM lanes WHERE kind='steps'")
            )
        )
        writers = []
        for record, path, distance, stairs, touches in approaches(
            db, lines, band, checks, perimeter
        ):
            key, door, place, site, people, households, edge, f, plan, grade = record
            reason = "market" if edge in market else "steps" if stairs else "standard"
            steps = 0
            contact = first_contact(path, ring) if touches else None
            if contact:
                edge, f, distance, point = contact
                reason = "market"
                if point.distance(lines[edge].interpolate(f, normalized=True)) > 0.001:
                    raise ValueError(f"Market join shifted at {key}")
                if site in spurs:
                    spur = spurs.pop(site)
                    if abs(distance - spur.length) > 0.001 or not path.buffer(
                        0.001
                    ).covers(spur):
                        raise ValueError(f"Door spur outside A3 path at {key}")
            if t := sites.pop(key, None):
                run = sh.Point(path.coords[0]).distance(sh.Point(path.coords[1]))
                if t["door_id"] != door or abs(run - float(t["run_m"])) > 0.001:
                    raise ValueError(f"Terrace gate mismatch at {key}")
                distance += float(t["length_m"]) - run
                steps = int(t["steps"])
                reason = "terrace"
            leg = router.edges[edge]
            if leg["kind"] in ("ferry", "approach") or any(
                leg[f"{season}_walk_min"] is None for season in SPEEDS
            ):
                raise ValueError(f"Invalid public pedestrian join at {key}")
            blocked = bool(stairs or steps)
            counts = places[place]
            counts.update(
                dict(
                    ring_joins=int(bool(contact)),
                    ring_shortened=int(
                        bool(contact) and path.length - distance > 0.001
                    ),
                    ring_people=people * int(bool(contact)),
                    walks=1,
                    residents=people,
                    households=households,
                    market_walks=int(reason == "market"),
                    terrace_walks=int(reason == "terrace"),
                    step_lane_walks=int(stairs > 0),
                    steps_walks=int(blocked),
                    steps_people=people * blocked,
                    unknown_grade_people=people * int(grade is None),
                )
            )
            row = dict(
                walk_id=key,
                door_id=door,
                place_id=place,
                site_id=site,
                residents=people,
                households=households,
                source=reason,
                edge_id=edge,
                fraction=round(f, 12),
                plan_m=plan,
                effective_m=round(distance, 4),
                steps=steps,
                step_lane_m=round(stairs, 4),
                max_grade_pct=grade,
            )
            row.update(
                journey(
                    leg, f, routes, hospitals, site, distance, blocked, people, counts
                )
            )
            if contact:
                contacts.append(
                    contact_record(record, path, point, row, router.edges, routes)
                )
            if not writers:
                for file in (all_rows, changes):
                    writer = csv.DictWriter(
                        file, fieldnames=row.keys(), lineterminator="\n"
                    )
                    writer.writeheader()
                    writers.append(writer)
            writers[0].writerow(row)
            if reason != "standard":
                writers[1].writerow(row)
        if (
            spurs
            or sites
            or {k: (p["households"], p["residents"]) for k, p in places.items()}
            != control
        ):
            raise ValueError("Missing or repeated residential coverage")
        if (
            sum(p["walks"] for p in places.values())
            != db.execute("SELECT count(*) FROM doors").fetchone()[0]
        ):
            raise ValueError("Missing or repeated entrance walk")
    with (out / "market_joins.csv").open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, fieldnames=contacts[0].keys(), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(contacts)
    total = Counter()
    for p in places.values():
        total.update(p)
    with (out / "places.csv").open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, fieldnames=["place_id", *total], lineterminator="\n"
        )
        writer.writeheader()
        for key, p in sorted(places.items()):
            writer.writerow(dict(place_id=key, **p))
    report = dict(
        total,
        edition="2026.8-A3",
        hospitals=hospitals,
        checks=checks,
        assumptions=dict(
            weights="Sum residents once per A3 walk. No additional residential_points weights.",
            distances="plan_m is the stored A3 horizontal line. effective_m uses the terrace spur in 3D or ends at the first public Market Square contact at or after the gate. Other distances are horizontal.",
            market_joins="Effective UTM 44S easting/northing and WGS84 longitude/latitude. Saved seconds compare mixed hospital times with following the full A3 walk first.",
            grade="max_grade_pct is the A3 grid estimate. Missing grades remain unknown.",
            steps="steps counts explicit terrace risers only. step_lane_m is distance along mapped steps with unknown riser counts. Ignore overlaps below 1 cm in a 1 micrometre buffer.",
            walking_kmh=SPEEDS,
            walk_min="Pedestrian approach only. Constant speed, no separate stair penalty.",
            hospital_min="Approach plus fastest mixed trip including ferry waits. A hospital door is already at its own destination.",
            no_steps_min="Exclude approaches using explicit steps or step lanes. No alternate paths or step-free guarantees.",
            foot_min="Approach plus walk-only network. No ferries.",
            suspended_min="Same as mixed with Pyr ferry FR-02 suspended. Blank times indicate no route.",
        ),
    )
    (out / "summary.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return report


def build(field: Path):
    national = field / "solmara.gpkg"
    with (
        closing(read(field / "addresses/addresses.gpkg")) as db,
        national.open("rb") as file,
    ):
        if db.execute("SELECT version,parent,sha256 FROM edition").fetchall() != [
            ("2026.8-A3", "2026.8", file_digest(file, "sha256").hexdigest())
        ]:
            raise ValueError("Expected A3 and its matching national atlas")
    return calculate(field, national, field / "walks")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    print(build(cli.parse_args().field)["walks"], "walks")
