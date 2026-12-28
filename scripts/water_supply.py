"""Hydraulic scenarios for the 2026.6 piped corridors. See WATER.md."""

import argparse
from collections import defaultdict
import csv
import hashlib
from importlib.metadata import version
import json
from math import ceil, pi, sqrt
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import warnings

from epanet import toolkit as en
import numpy as np
from shapely import from_wkb


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/national"
CASES = ("initial", "adjusted", "peak", "outage")
USE_LPD = 200
ROUGHNESS = 130
WARMUP_DAYS = 6
# A synthetic daily shape, normalised so the daily volume remains exact.
HOURLY = (4, 3, 3, 3, 4, 7, 14, 19, 16, 13, 11, 10) + (
    11,
    10,
    9,
    9,
    10,
    13,
    17,
    16,
    13,
    10,
    7,
    5,
)
PATTERN = tuple(v * 24 / sum(HOURLY) for v in HOURLY)


def demand(residents):
    """Mean domestic demand in litres per second."""
    return residents * USE_LPD / 86400


def diameter(lps, revised=False):
    """Limit velocity to 1 m/s and revised main losses to 3 m/km."""
    small = (63, 75, 90, 110, 125, 140, 160, 180, 200, 225, 250, 300, 350, 400)
    large = (450, 500, 600, 700, 800, 900, 1000, 1200, 1400)
    for mm in small + large:
        if revised and loss(1000, mm, lps) > 3:
            continue
        if lps / 1000 <= pi * (mm / 2000) ** 2:
            return mm
    raise ValueError(f"No candidate bore for {lps} L/s")


def loss(length, mm, lps):
    """Hazen-Williams head loss (m) used to choose a trial tank elevation."""
    return 10.67 * length * (lps / 1000 / ROUGHNESS) ** 1.852 / (mm / 1000) ** 4.871


def grid_data(name):
    """Use the installed GDAL commands to read a national grid into NumPy."""
    path = DATA / name
    dem = json.loads(subprocess.check_output(["gdalinfo", "-json", path]))
    with tempfile.TemporaryDirectory() as work:
        target = Path(work) / "heights.bin"
        subprocess.run(
            ["gdal_translate", "-q", "-of", "ENVI", "-ot", "Float32", path, target],
            check=True,
        )
        grid = np.fromfile(target, dtype="=f4").reshape(dem["size"][::-1])
    return dem, grid


def nearby_highs(places, dem, ground):
    """Report the highest dry grid centre within 2 nominal kilometres of each seat."""
    other, water = grid_data("water_100m.tif")
    if dem["geoTransform"] != other["geoTransform"] or ground.shape != water.shape:
        raise ValueError("The land mask and elevation grid are not aligned")
    x0, dx, _, y0, _, dy = dem["geoTransform"]
    east = x0 + (np.arange(ground.shape[1]) + 0.5) * dx
    north = y0 + (np.arange(ground.shape[0]) + 0.5) * dy
    for p in places.values():
        if p["id"] != p["source"]:
            continue
        x, y = from_wkb(p["geom"][8:]).coords[0]
        u, v = (east - x) * 109450, (north - y) * 110610
        i, j = np.abs(u) <= 2000, np.abs(v) <= 2000
        area = np.ix_(j, i)
        valid = (water[area] == 0) & (np.hypot(u[i], v[j, None]) <= 2000)
        p["high"] = float(ground[area][valid].max())


def profile(blob, forward, dem, ground):
    """Bilinear samples every ≤50 nominal metres, following national_services."""
    # The national WGS84 GeoPackage line features have XY envelopes.
    if blob[:4] != b"GP\0\x03":
        raise ValueError("Expected national XY GeoPackage geometry")
    xy = np.asarray(from_wkb(blob[40:]).coords)
    if not forward:
        xy = xy[::-1]
    lengths = np.linalg.norm(np.diff(xy, axis=0) * [109450, 110610], axis=1)
    points = np.vstack(
        [
            np.linspace(a, b, 1 + ceil(length / 50))
            for a, b, length in zip(xy, xy[1:], lengths)
        ]
    )
    dist = np.linalg.norm(np.diff(points, axis=0) * [109450, 110610], axis=1)
    progress = np.r_[0, np.cumsum(dist)] / dist.sum()
    return xy, progress, interpolate(points, dem, ground)


def interpolate(points, dem, ground):
    """Renormalise the valid corner weights at coasts, as for the national routes."""
    x0, dx, _, y0, _, dy = dem["geoTransform"]
    x, y = (points[:, 0] - x0) / dx, (points[:, 1] - y0) / dy
    nodata = dem["bands"][0]["noDataValue"]
    i, j = np.floor(x - 0.5).astype(int), np.floor(y - 0.5).astype(int)
    if (
        i.min() < 0
        or j.min() < 0
        or i.max() + 1 >= ground.shape[1]
        or j.max() + 1 >= ground.shape[0]
    ):
        raise ValueError("Water main outside elevation grid")
    dx, dy = x - 0.5 - i, y - 0.5 - j
    z, weights = np.zeros_like(x), np.zeros_like(x)
    for u, wx in enumerate((1 - dx, dx)):
        for v, wy in enumerate((1 - dy, dy)):
            sample = ground[j + v, i + u]
            valid = np.isfinite(sample) & (sample != nodata)
            w = wx * wy * valid
            weights += w
            z += w * np.where(valid, sample, 0)
    if weights.min() <= 0.01:
        raise ValueError("Water main lacks a continuous national elevation profile")
    return z / weights


def national():
    """Trace each seat's directed tree, keeping parallel systems separate."""
    db = sqlite3.connect((DATA / "national.gpkg").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        if db.execute("SELECT max(id) FROM model_releases").fetchone()[0] != "2026.6":
            raise ValueError("Expected the 2026.6 national geography")
        places = {
            r["id"]: dict(r, route=[])
            for r in db.execute(
                """SELECT a.id,a.water_source AS source,a.residents,a.supply,a.water_m,
                          p.elevation_m AS z,s.node_id AS node,a.crest_m,a.trough_m,
                          a.geom
                   FROM availability a JOIN places p ON a.id=p.place_id
                   JOIN net_stops s ON a.id=s.id WHERE a.water='piped' ORDER BY a.id"""
            )
        }
        pipes = {}
        dem, ground = grid_data("elevation_100m.tif")
        nearby_highs(places, dem, ground)
        coords = np.array([from_wkb(p["geom"][8:]).coords[0] for p in places.values()])
        for place, height in zip(
            places.values(), interpolate(coords, dem, ground), strict=True
        ):
            place["terrain_m"] = round(float(height), 6)
        for r in db.execute(
            """SELECT r.place_id,r.link_id,r.from_node,r.to_node,r.seq,u.length_m,u.geom,
                      e.from_node AS start,e.to_node AS finish
               FROM utility_routes r JOIN utility_links u ON r.link_id=u.id
               JOIN net_edges e ON u.edge_id=e.id
               WHERE r.utility='water' AND u.water=1 ORDER BY r.place_id,r.seq"""
        ):
            p = places[r["place_id"]]
            key = (p["source"], r["link_id"])
            a, b = r["from_node"], r["to_node"]
            previous = (
                p["route"][-1]["b"] if p["route"] else places[p["source"]]["node"]
            )
            if (
                r["seq"] != len(p["route"]) + 1
                or previous != a
                or {a, b} != {r["start"], r["finish"]}
            ):
                raise ValueError(f"Broken water route to {p['id']}")
            if key not in pipes:
                xy, fraction, heights = profile(r["geom"], a == r["start"], dem, ground)
                pipes[key] = dict(
                    id=f"M{len(pipes) + 1:03}",
                    a=a,
                    b=b,
                    source=p["source"],
                    link=r["link_id"],
                    length=r["length_m"],
                    residents=0,
                    xy=xy,
                    fraction=fraction,
                    z=heights,
                )
            pipe = pipes[key]
            if pipe["a"] != a:
                raise ValueError(f"Reversed branch in {key}")
            pipe["residents"] += p["residents"]
            p["route"].append(pipe)
    finally:
        db.close()

    systems = defaultdict(list)
    for p in places.values():
        seat = places[p["source"]]
        end = p["route"][-1]["b"] if p["route"] else seat["node"]
        length = sum(pipe["length"] for pipe in p["route"])
        z = [p["z"], seat["z"]]
        for pipe in p["route"]:
            z.extend((min(pipe["z"]), max(pipe["z"])))
        if (
            end != p["node"]
            or abs(length - p["water_m"]) > 0.051
            or abs(max(z) - seat["z"] - p["crest_m"]) > 0.051
            or abs(min(z) - seat["z"] - p["trough_m"]) > 0.051
        ):
            raise ValueError(
                f"Route or terrain disagrees with availability for {p['id']}"
            )
        systems[seat["id"]].append(p)
    for pipe in pipes.values():
        flow = demand(pipe["residents"]) * max(PATTERN)
        pipe["initial_mm"] = diameter(flow)
        pipe["revised_mm"] = diameter(flow, revised=True)
    return places, pipes, systems


def base_elevation(members, initial):
    """Cover sampled ridges and allow for friction to each destination."""
    floor = -float("inf")
    for p in members:
        friction = 0
        for pipe in p["route"]:
            friction += loss(
                pipe["length"], pipe["mm"], demand(pipe["residents"]) * max(PATTERN)
            )
            crest_loss = friction if initial else friction * 1.3**1.852
            floor = max(floor, max(pipe["z"]) + crest_loss + 5)
        floor = max(floor, p["z"] + friction + (9 if initial else 12.5))
    return ceil(10 * floor) / 10


def zones(systems, scenario):
    """Where the main would overpressure the seat, pump seat demand separately."""
    result = {}
    for source, members in sorted(systems.items()):
        seat = next(p for p in members if p["id"] == source)
        if (
            scenario != "initial"
            and base_elevation(members, False) + 8 - seat["z"] > 40
        ):
            result["L" + source] = [seat]
            result[source] = [p for p in members if p["id"] != source]
        else:
            result[source] = members
    return result


def building_boxes():
    """Conservative building envelopes in the working grid's nominal metres."""
    db = sqlite3.connect((DATA / "national.gpkg").as_uri() + "?mode=ro", uri=True)
    try:
        boxes = np.array(
            db.execute(
                "SELECT minx,maxx,miny,maxy FROM rtree_buildings_geom"
            ).fetchall()
        )
    finally:
        db.close()
    centres = boxes.reshape(-1, 2, 2).mean(axis=2)
    projected = subprocess.check_output(
        ["gdaltransform", "-s_srs", "EPSG:32744", "-t_srs", "EPSG:4326"],
        input="".join(f"{x} {y}\n" for x, y in centres),
        text=True,
    )
    coords = np.fromstring(projected, sep=" ").reshape(-1, 3)
    radius = np.hypot(boxes[:, 1] - boxes[:, 0], boxes[:, 3] - boxes[:, 2]) / 2
    return coords[:, 0], coords[:, 1], radius


def tank_sites(places, pipes, systems):
    """Select dry DEM sites and screen straight feeder transects at 25 m."""
    dem, ground = grid_data("elevation_100m.tif")
    water_dem, water = grid_data("water_100m.tif")
    slope_dem, slope = grid_data("slope_100m.tif")
    for other in (water_dem, slope_dem):
        if any(other[k] != dem[k] for k in ("size", "geoTransform")):
            raise ValueError("Siting grids are not aligned")
    dry = np.logical_and.reduce(
        [
            np.roll(water, (a, b), axis=(0, 1)) == 0
            for a in range(-1, 2)
            for b in range(-1, 2)
        ]
    )
    x0, dx, _, y0, _, dy = dem["geoTransform"]
    east = x0 + (np.arange(ground.shape[1]) + 0.5) * dx
    north = y0 + (np.arange(ground.shape[0]) + 0.5) * dy
    sites = {}
    bx, by, br = building_boxes()
    for pipe in pipes.values():
        pipe["mm"] = pipe["revised_mm"]
    for zone, members in zones(systems, "adjusted").items():
        seat = places[members[0]["source"]]
        base = base_elevation(members, False)
        q = demand(sum(p["residents"] for p in members))
        capacity = q * 43.2
        px, py = from_wkb(seat["geom"][8:]).coords[0]
        u, v = (east - px) * 109450, (north - py) * 110610
        ii, jj = np.flatnonzero(abs(u) <= 6000), np.flatnonzero(abs(v) <= 6000)
        area = np.ix_(jj, ii)
        distance = np.hypot(u[ii], v[jj, None])
        stand = base - ground[area].astype(float)
        eligible = (
            dry[area]
            & (slope[area] >= 0)
            & (slope[area] <= 8)
            & (distance <= 6000)
            & (stand >= 0)
            & (stand <= (2 if capacity > 1000 else 12))
        )
        j, i = np.nonzero(eligible)
        score = (
            distance[j, i]
            + 100 * np.maximum(0, stand[j, i] - 2)
            + 25 * slope[area][j, i]
        )
        for k in np.argsort(score, kind="stable"):
            r, c = jj[j[k]], ii[i[k]]
            # A preparation margin around the equivalent cylindrical tank.
            separation = br + sqrt(capacity / (8 * pi)) + 20
            if np.any(
                (abs(bx - east[c]) * 109450 < separation)
                & (abs(by - north[r]) * 110610 < separation)
            ):
                continue
            d = float(distance[j[k], i[k]])
            start = ((px - x0) / dx - 0.5, (py - y0) / dy - 0.5)
            col, row = (
                np.linspace(start, (c, r), 1 + ceil(d / 25)).round().astype(int).T
            )
            # A signed sea sentinel is smaller than the two traversable codes.
            heights = ground[row, col]
            if (
                not np.isin(water[row, col], (0, 1)).all()
                or not np.isfinite(heights).all()
                or np.any(heights == dem["bands"][0]["noDataValue"])
                or np.any(heights > base - 1)
            ):
                continue
            # Keep the rise and return on the same corridor, with separate pipes.
            mm = diameter(q * max(PATTERN))
            while loss(d, mm, q * max(PATTERN)) > 0.6:
                mm += 25
            h = float(stand[j[k], i[k]])
            sites[zone] = dict(
                zone_id=zone,
                source_id=seat["id"],
                site_type="gravity" if h <= 2 else "short_tower",
                lon=float(east[c]),
                lat=float(north[r]),
                ground_m=float(ground[r, c]),
                stand_m=h,
                tank_base_m=base,
                head_above_seat_m=base - seat["z"],
                slope_deg=float(slope[r, c]),
                distance_m=d,
                capacity_m3=capacity,
                feeder_mm=mm,
                channel_cells=len(
                    set(zip(row[water[row, col] == 1], col[water[row, col] == 1]))
                ),
                crest_m=float(max(ground[row, col])),
                trough_m=float(min(ground[row, col])),
                _profile=ground[row, col].astype(float),
            )
            dry[r - 1 : r + 2, c - 1 : c + 2] = False
            break
        else:
            raise ValueError(f"No dry tank site for {zone} within 6 km")
    return sites


def network(places, pipes, systems, scenario, sites=None):
    """Emit a standalone EPANET network with source-specific routing."""
    # Select zones, bores, tanks and valves exactly as for the adjusted case.
    # Only node heights and (in the duty-matched run) pump head points vary.
    height_key = "terrain_m" if scenario in ("elevation", "elevation_fixed") else "z"
    sections = defaultdict(list)
    start = WARMUP_DAYS * 24
    for pipe in pipes.values():
        pipe["mm"] = pipe["initial_mm" if scenario == "initial" else "revised_mm"]
    sections["TITLE"].append(f"Solmara 2026.6 - synthetic piped water - {scenario}")
    sections["OPTIONS"].extend(
        [
            "UNITS LPS",
            "HEADLOSS H-W",
            "DEMAND MODEL PDA",
            "MINIMUM PRESSURE 0",
            "REQUIRED PRESSURE 15",
            "PRESSURE EXPONENT 0.5",
            "TRIALS 150",
            "ACCURACY 0.000001",
            "UNBALANCED STOP",
        ]
    )
    sections["TIMES"].extend(
        [
            f"DURATION {start + 24}:00",
            f"REPORT START {start}:00",
            "HYDRAULIC TIMESTEP 0:05",
            "REPORT TIMESTEP 0:05",
            "PATTERN TIMESTEP 1:00",
        ]
    )
    sections["ENERGY"].append("GLOBAL EFFIC 75")
    sections["REPORT"].append("STATUS YES")
    pattern = PATTERN
    if scenario == "peak":
        pattern = PATTERN * WARMUP_DAYS + tuple(v * 1.3 for v in PATTERN)
    for i in range(0, len(pattern), 6):
        sections["PATTERNS"].append(
            "DAY " + " ".join(f"{v:.10f}" for v in pattern[i : i + 6])
        )

    def point(node, xy):
        sections["COORDINATES"].append(f"{node} {xy[0]:.9f} {xy[1]:.9f}")

    def main(name, a, b, length, mm):
        sections["PIPES"].append(f"{name} {a} {b} {length:.6f} {mm} {ROUGHNESS} 0 OPEN")

    nodes = {}
    floors = {}
    regulated = set()
    for source, members in zones(systems, scenario).items():
        seat = places[members[0]["source"]]
        seat_z = seat[height_key]
        curve_z = seat_z if scenario == "elevation" else seat["z"]
        for p in members:
            p["zone"] = source
        q = demand(sum(p["residents"] for p in members))
        xy = np.array(from_wkb(seat["geom"][8:]).coords[0])
        base = base_elevation(members, scenario == "initial")
        floors[source] = base
        # The equivalent cylindrical tank holds 12 hours at the mean rate.
        width = 2 * sqrt(q * 43.2 / (8 * pi))
        sections["TANKS"].append(f"T{source} {base} 5 0 8 {width:.8f} 0")
        if source == seat["id"]:
            sections["RESERVOIRS"].append(f"R{source} {seat_z}")
        outlet = f"T{source}"
        if sites:
            site = sites[source]
            outlet = f"JH{source}"
            sections["JUNCTIONS"].append(f"{outlet} {seat_z}")
            point(outlet, xy)
            main(
                f"H{source}",
                outlet,
                f"T{source}",
                site["distance_m"],
                site["feeder_mm"],
            )
        sections["PUMPS"].append(f"P{source} R{seat['id']} {outlet} HEAD C{source}")
        for ratio, extra in ((0, 10), (1, 5), (1.6, -2.8)):
            head = format(
                base - curve_z + extra, ".6f" if scenario == "elevation" else ".4f"
            )
            sections["CURVES"].append(f"C{source} {q * ratio:.9f} {head}")
        if scenario == "outage" and seat["supply"] == "grid":
            sections["CONTROLS"].extend(
                [
                    f"LINK P{source} CLOSED AT TIME {start + 6}:00",
                    f"LINK P{source} OPEN AT TIME {start + 10}:00",
                ]
            )
        # Only the unsited initial network has schematic tank coordinates.
        if source == seat["id"]:
            point(f"R{source}", xy if sites else xy - [0.0008, 0])
        if sites:
            point(f"T{source}", (site["lon"], site["lat"]))
        else:
            point(f"T{source}", xy - [0.0004, 0])
        root = f"J{source}"
        nodes[source, seat["node"]] = root
        sections["JUNCTIONS"].append(f"{root} {seat_z}")
        point(root, xy)
        if sites:
            main(
                f"F{source}", f"T{source}", root, site["distance_m"], site["feeder_mm"]
            )
        else:
            main(f"F{source}", f"T{source}", root, 25, diameter(q * max(PATTERN)))

    for pipe in pipes.values():
        key = pipe["source"], pipe["b"]
        if key in nodes:
            raise ValueError(f"Second upstream parent at {key}")
        name = "J" + pipe["id"]
        nodes[key] = name
        sections["JUNCTIONS"].append(f"{name} {pipe['z'][-1]:.5f}")
        point(name, pipe["xy"][-1])
    for pipe in pipes.values():
        a = nodes[pipe["source"], pipe["a"]]
        b = nodes[pipe["source"], pipe["b"]]
        # On steep descents cap the static grade above the lowest point of the
        # reach. Check downstream crests again after introducing the valve.
        pipe["prv_m"] = None
        if scenario != "initial" and floors[pipe["source"]] + 8 - min(pipe["z"]) > 150:
            node = f"JK{pipe['id']}"
            setting = 145 + min(pipe["z"]) - pipe["z"][0]
            if setting < 10:
                raise ValueError(f"{pipe['id']} needs a different pressure break")
            sections["JUNCTIONS"].append(f"{node} {pipe['z'][0]:.5f}")
            point(node, pipe["xy"][0])
            sections["VALVES"].append(
                f"K{pipe['id']} {a} {node} {pipe['mm']} PRV {setting:.3f} 0"
            )
            a = node
            pipe["prv_m"] = round(float(setting), 3)
        pipe["nodes"] = (a, b)
        main(pipe["id"], a, b, pipe["length"], pipe["mm"])
        for x, y in pipe["xy"][1:-1]:
            sections["VERTICES"].append(f"{pipe['id']} {x:.9f} {y:.9f}")

    for key, p in places.items():
        flow = demand(p["residents"])
        mm = diameter(flow * max(PATTERN))
        a = nodes[p["zone"], p["node"]]
        sections["JUNCTIONS"].append(f"{key} {p[height_key]} {flow:.10f} DAY")
        point(key, from_wkb(p["geom"][8:]).coords[0])
        if scenario != "initial" and floors[p["zone"]] + 8 - p["z"] > 40:
            sections["VALVES"].append(f"V{key} {a} {key} {mm} PRV 40 0")
            regulated.add(key)
        else:
            main(f"D{key}", a, key, 10, mm)
    lines = []
    for section in (
        "TITLE",
        "JUNCTIONS",
        "RESERVOIRS",
        "TANKS",
        "PIPES",
        "PUMPS",
        "VALVES",
        "PATTERNS",
        "CURVES",
        "CONTROLS",
        "OPTIONS",
        "TIMES",
        "ENERGY",
        "REPORT",
        "COORDINATES",
        "VERTICES",
    ):
        if sections[section]:
            lines.extend([f"[{section}]", *sections[section], ""])
    return "\n".join([*lines, "[END]", ""]), floors, regulated


def solve(path, places, floors, report):
    """Record every native hydraulic step of the final day, including events."""
    model = en.createproject()
    series = defaultdict(list)
    try:
        en.open(model, str(path), str(report), "")
        en.openH(model)
        en.initH(model, 0)
        nodes = {
            en.getnodeid(model, i): i
            for i in range(1, en.getcount(model, en.NODECOUNT) + 1)
        }
        pumps = {s: en.getlinkindex(model, f"P{s}") for s in floors}
        while True:
            time = en.runH(model)
            if time < WARMUP_DAYS * 86400:
                if not en.nextH(model):
                    break
                continue
            for name, i in nodes.items():
                if name.startswith("J"):
                    series[name, "head"].append(en.getnodevalue(model, i, en.HEAD))
                elif name in places:
                    series[name, "pressure"].append(
                        en.getnodevalue(model, i, en.PRESSURE)
                    )
                    series[name, "delivered"].append(
                        en.getnodevalue(model, i, en.DEMAND)
                    )
                    series[name, "requested"].append(
                        en.getnodevalue(model, i, en.FULLDEMAND)
                    )
            for s, i in pumps.items():
                series[s, "storage"].append(
                    en.getnodevalue(model, nodes[f"T{s}"], en.TANKVOLUME)
                )
                series[s, "flow"].append(en.getlinkvalue(model, i, en.FLOW))
                series[s, "power"].append(en.getlinkvalue(model, i, en.ENERGY))
            series["time"].append(time)
            series["iterations"].append(en.getstatistic(model, en.ITERATIONS))
            if not en.nextH(model):
                break
        en.closeH(model)
        en.close(model)
    finally:
        en.deleteproject(model)
    issues = [
        line.strip()
        for line in report.read_text().splitlines()
        if "WARNING" in line.upper()
    ]
    if issues:
        raise ValueError(f"{path.name} EPANET warnings: {issues[:5]}")
    if time != (WARMUP_DAYS + 1) * 86400:
        raise ValueError(f"{path.name} incomplete at {time} seconds")
    return {k: np.asarray(v) for k, v in series.items()}


def check_zones(places, floors, values, seconds, sites):
    """Check each tank balance and integrate hydraulic work independently."""
    residuals, remaining = [], []
    work, energy = 0.0, 0.0
    for zone, base in floors.items():
        members = [p for p in places.values() if p["zone"] == zone]
        source = places[members[0]["source"]]
        volume = values[zone, "storage"]
        flow = values[zone, "flow"][:-1]
        use = sum(values[p["id"], "delivered"][:-1] for p in members)
        residual = float((flow - use) @ seconds / 1000 + volume[0] - volume[-1])
        capacity = demand(sum(p["residents"] for p in members)) * 43.2
        head = base - source["z"] + 8 * volume[:-1] / capacity
        if sites:
            site = sites[zone]
            head = head + loss(site["distance_m"], site["feeder_mm"], flow)
            tank = base + 8 * volume[:-1] / capacity
            fraction = np.linspace(0, 1, len(site["_profile"]))
            for label in (f"JH{zone}", f"J{zone}"):
                at_seat = values[label, "head"][:-1]
                pressure = (
                    at_seat[:, None]
                    + (tank - at_seat)[:, None] * fraction
                    - site["_profile"]
                )
                site["feeder_min_m"] = min(
                    site.get("feeder_min_m", float("inf")), float(pressure.min())
                )
                site["feeder_max_m"] = max(
                    site.get("feeder_max_m", -float("inf")), float(pressure.max())
                )
                if pressure.min() <= 0:
                    raise ValueError(f"Feeder loses pressure at {zone}")
        work += float((flow * head) @ seconds * 9.81 / 1000 / 0.75 / 3600)
        energy += float(values[zone, "power"][:-1] @ seconds / 3600)
        residuals.append(abs(residual))
        remaining.append(float(100 * min(volume) / capacity))
    error = 100 * abs(energy - work) / work
    if max(residuals) > 0.1 or min(remaining) <= 0 or error > 0.2:
        raise ValueError(
            f"Check volume and energy: {max(residuals)} m3, {min(remaining)}% stored, {error}% work error"
        )
    return dict(
        max_zone_residual_m3=max(residuals),
        min_tank_pct=min(remaining),
        energy_error_pct=error,
    )


def evaluate(path, places, pipes, systems, floors, regulated, report, sites=None):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        values = solve(path, places, floors, report)
    seconds = np.diff(values["time"])
    if not (seconds > 0).all() or sum(seconds) != 86400 or max(seconds) > 300:
        raise ValueError(f"{path.name} invalid hydraulic time steps")
    scenario = path.stem
    # A uniform pipe with no intermediate withdrawals has a linear grade line.
    # Check every terrain sample for pressure extremes, including internal crests.
    ranges = {}
    for pipe in pipes.values():
        a, b = [values[node, "head"][:-1, None] for node in pipe["nodes"]]
        pressure = a + (b - a) * pipe["fraction"] - pipe["z"]
        ranges[pipe["id"]] = (float(pressure.min()), float(pressure.max()))
    results = {}
    for key, p in places.items():
        pressure = values[key, "pressure"][:-1]
        requested = float(values[key, "requested"][:-1] @ seconds / 1000)
        delivered = float(values[key, "delivered"][:-1] @ seconds / 1000)
        if (
            abs(
                requested
                - p["residents"] * USE_LPD / 1000 * (1.3 if scenario == "peak" else 1)
            )
            > 0.001
        ):
            raise ValueError(f"Unexpected demand for {key}: {requested}")
        if delivered < -0.001 or delivered > requested + 0.01:
            raise ValueError(
                f"Invalid volume delivered to {key}: {delivered} / {requested}"
            )
        # PDA can exceed the requested rate by a numerical tolerance.
        delivered = min(requested, delivered)
        root = values[f"J{p['zone']}", "head"][:-1] - places[p["source"]]["z"]
        bounds = [ranges[pipe["id"]] for pipe in p["route"]]
        results[key] = dict(
            place_id=key,
            scenario=scenario,
            source_id=p["source"],
            residents=p["residents"],
            requested_m3=requested,
            delivered_m3=delivered,
            delivery_pct=100 * (delivered / requested),
            min_pressure_m=float(pressure.min()),
            max_pressure_m=float(pressure.max()),
            hours_below_15m=float(seconds[pressure < 15].sum() / 3600),
            hours_below_10m=float(seconds[pressure < 10].sum() / 3600),
            min_route_m=min([float(root.min())] + [lo for lo, _ in bounds]),
            max_route_m=max([float(root.max())] + [hi for _, hi in bounds]),
            regulated=int(key in regulated),
            zone_id=p["zone"],
        )
    balances = []
    for source, members in sorted(systems.items()):
        pressure_zones = sorted({p["zone"] for p in members})
        volume = sum(values[z, "storage"] for z in pressure_zones)
        flow = sum(values[z, "flow"] for z in pressure_zones)
        power = sum(values[z, "power"] for z in pressure_zones)
        pumped = float(flow[:-1] @ seconds / 1000)
        delivered = sum(results[p["id"]]["delivered_m3"] for p in members)
        error = float(pumped - delivered + volume[0] - volume[-1])
        if abs(error) > 0.1:
            raise ValueError(
                f"{scenario} at {source}: residual {error} m3, minimum volume {min(volume)}"
            )
        balances.append(
            dict(
                source_id=source,
                scenario=scenario,
                supply=places[source]["supply"],
                places=len(members),
                residents=sum(p["residents"] for p in members),
                zones=len(pressure_zones),
                tank_base_m=floors[source],
                dry_high_2km_m=places[source]["high"],
                head_gap_m=max(0.0, floors[source] - places[source]["high"]),
                seat_tank_base_m=floors[places[source]["zone"]],
                start_m3=float(volume[0]),
                end_m3=float(volume[-1]),
                min_storage_m3=float(volume.min()),
                pumped_m3=pumped,
                delivered_m3=delivered,
                residual_m3=error,
                energy_kwh=float(power[:-1] @ seconds / 3600),
                pump_off_h=float(seconds[flow[:-1] <= 0].sum() / 3600),
            )
        )
    rows = list(results.values())
    audit = dict(
        **check_zones(places, floors, values, seconds, sites),
        warnings=[],
        trunk_valves=sum(p["prv_m"] is not None for p in pipes.values()),
        seats_above_local_ground=sum(r["head_gap_m"] > 0 for r in balances),
        zones=len(floors),
        hydraulic_steps=len(seconds),
        max_iterations=int(max(values["iterations"])),
        regulated=len(regulated),
        low_pressure_places=sum(r["min_pressure_m"] < 15 for r in rows),
        high_pressure_places=sum(r["max_pressure_m"] > 40.01 for r in rows),
        below_10m_places=sum(r["min_pressure_m"] < 10 for r in rows),
        low_pressure_residents=sum(
            r["residents"] for r in rows if r["min_pressure_m"] < 15
        ),
        min_pressure_m=min(r["min_pressure_m"] for r in rows),
        max_pressure_m=max(r["max_pressure_m"] for r in rows),
        min_route_m=min(r["min_route_m"] for r in rows),
        max_route_m=max(r["max_route_m"] for r in rows),
        requested_m3=sum(r["requested_m3"] for r in rows),
        delivered_m3=sum(r["delivered_m3"] for r in rows),
        energy_kwh=sum(r["energy_kwh"] for r in balances),
        pumped_m3=sum(r["pumped_m3"] for r in balances),
        storage_change_m3=sum(r["end_m3"] - r["start_m3"] for r in balances),
        max_abs_residual_m3=max(abs(r["residual_m3"]) for r in balances),
    )
    return rows, balances, audit, ranges


def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: round(v, 9 if k in ("lon", "lat") else 6)
                    if isinstance(v, float)
                    else v
                    for k, v in row.items()
                }
            )


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fixed_pump_diagnostic(path, report, places, floors, sites):
    """Report storage limits and the head correction at unchanged flow."""
    curves = {}
    # Once a tank empties, a pressurised network calculation is
    # inadequate for interpreting the downstream service pressures.
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        values = solve(path, places, floors, report)
    for zone, base in floors.items():
        source = sites[zone]["source_id"]
        seat = places[source]
        volume = values[zone, "storage"]
        times = values["time"][volume <= 0]
        before = base - seat["z"] + 5
        after = base - seat["terrain_m"] + 5
        curves[zone] = dict(
            zone_id=zone,
            source_id=source,
            curve_id="C" + zone,
            registered_m=seat["z"],
            terrain_m=seat["terrain_m"],
            adjusted_duty_m=before,
            revised_duty_m=after,
            pump_head_delta_m=after - before,
            fixed_empty=int(len(times) > 0),
            fixed_first_empty_s=int(times[0] - WARMUP_DAYS * 86400)
            if len(times)
            else None,
            fixed_full=int(max(volume) >= sites[zone]["capacity_m3"] * (1 - 1e-6)),
        )
    dry = sorted(k for k, r in curves.items() if r["fixed_empty"])
    return curves, dict(
        warnings=[],
        diagnostic_only=True,
        hydraulic_steps=len(values["time"]) - 1,
        empty_zones=dry,
        full_zones=sorted(k for k, r in curves.items() if r["fixed_full"]),
        empty_zone_places=sum(p["zone"] in dry for p in places.values()),
    )


def elevation_sensitivity(folder, places, pipes, systems, candidates, ordinary):
    """Test two source-head assumptions without resizing the adjusted network."""
    # Do not let these additional runs change the extrema in the reference sites.
    sites = {k: dict(site) for k, site in candidates.items()}
    audit = {}
    for case in ("elevation_fixed", "elevation"):
        model, floors, regulated = network(places, pipes, systems, case, sites)
        path = folder / f"{case}.inp"
        path.write_text(model, encoding="ascii")
        with tempfile.TemporaryDirectory() as work:
            report = Path(work) / "solve.rpt"
            if case == "elevation_fixed":
                curves, audit[case] = fixed_pump_diagnostic(
                    path, report, places, floors, sites
                )
                continue
            revised = {k: dict(p, z=p["terrain_m"]) for k, p in places.items()}
            rows, _, meta, _ = evaluate(
                path, revised, pipes, systems, floors, regulated, report, sites
            )
        audit[case] = {
            k: round(v, 8) if isinstance(v, float) else v for k, v in meta.items()
        }

    def band(r):
        return r["min_pressure_m"] < 15, r["max_pressure_m"] > 40.01

    measurements = []
    for row in rows:
        key = row["place_id"]
        old = ordinary[key]
        p = places[key]
        curve = curves[row["zone_id"]]

        measurements.append(
            dict(
                place_id=key,
                source_id=p["source"],
                zone_id=row["zone_id"],
                residents=p["residents"],
                registered_m=p["z"],
                terrain_m=p["terrain_m"],
                delta_m=p["terrain_m"] - p["z"],
                adjusted_min_m=old["min_pressure_m"],
                adjusted_max_m=old["max_pressure_m"],
                revised_min_m=row["min_pressure_m"],
                revised_max_m=row["max_pressure_m"],
                hours_below_15m=row["hours_below_15m"],
                requested_m3=row["requested_m3"],
                delivered_m3=row["delivered_m3"],
                band_changed=int(band(row) != band(old)),
                fixed_empty=curve["fixed_empty"],
                pump_head_delta_m=curve["pump_head_delta_m"],
            )
        )
    audit["elevation"].update(
        deltas_over_1m=sum(abs(row["delta_m"]) > 1 for row in measurements),
        curves_raised=sum(row["pump_head_delta_m"] > 0 for row in curves.values()),
        curves_lowered=sum(row["pump_head_delta_m"] < 0 for row in curves.values()),
        band_changes=sum(row["band_changed"] for row in measurements),
    )
    write_csv(folder / "elevation.csv", measurements)
    write_csv(folder / "elevation_curves.csv", list(curves.values()))
    return audit


def build(folder):
    places, pipes, systems = national()
    candidates = tank_sites(places, pipes, systems)
    audit = dict(
        edition="2026.6",
        warmup_days=WARMUP_DAYS,
        time_step_minutes=5,
        pressure_model="PDA",
        peak_day_multiplier=1.3,
        epanet_version=en.getversion(),
        gdal_version=subprocess.check_output(
            ["gdalinfo", "--version"], text=True
        ).strip(),
        packages={name: version(name) for name in ("owa-epanet", "numpy", "shapely")},
        inputs={
            name: sha(DATA / name)
            for name in (
                "national.gpkg",
                "elevation_100m.tif",
                "water_100m.tif",
                "slope_100m.tif",
            )
        },
        places=len(places),
        systems=len(systems),
        residents=sum(p["residents"] for p in places.values()),
        domestic_litres_per_resident_day=USE_LPD,
        hourly_pattern=PATTERN,
        grid_outage_hours=[6, 10],
        tank_hours_at_mean_demand=12,
        pump_efficiency_pct=75,
        service_pressure_band_m=[15, 40],
        hazen_williams_c=ROUGHNESS,
        physical_links=len({p["link"] for p in pipes.values()}),
        pressure_mains=len(pipes),
        supply_length_m=round(sum(p["length"] for p in pipes.values()), 6),
        terrain_samples=sum(len(p["z"]) for p in pipes.values()),
        sites=len(candidates),
        gravity_sites=sum(r["site_type"] == "gravity" for r in candidates.values()),
        feeder_corridor_m=round(sum(r["distance_m"] for r in candidates.values()), 6),
        feeders_with_channels=sum(r["channel_cells"] > 0 for r in candidates.values()),
        cases={},
    )
    results, balances = [], []
    mains = {
        p["id"]: dict(
            pipe_id=p["id"],
            source_id=p["source"],
            link_id=p["link"],
            length_m=p["length"],
            initial_mm=p["initial_mm"],
            diameter_mm=p["revised_mm"],
            residents=p["residents"],
            crest_m=float(max(p["z"])),
            trough_m=float(min(p["z"])),
        )
        for p in pipes.values()
    }
    for case in CASES:
        path = folder / f"{case}.inp"
        sites = None if case == "initial" else candidates
        model, floors, regulated = network(places, pipes, systems, case, sites)
        path.write_text(model, encoding="ascii")
        with tempfile.TemporaryDirectory() as temp:
            rows, summary, meta, ranges = evaluate(
                path,
                places,
                pipes,
                systems,
                floors,
                regulated,
                Path(temp) / "solve.rpt",
                sites,
            )
        audit["cases"][case] = {
            k: round(v, 8) if isinstance(v, float) else v for k, v in meta.items()
        }
        for name, (lo, hi) in ranges.items():
            mains[name][f"{case}_min_m"] = lo
            mains[name][f"{case}_max_m"] = hi
        if case == "adjusted":
            for pipe in pipes.values():
                mains[pipe["id"]]["trunk_prv_m"] = pipe["prv_m"]
        results.extend(rows)
        balances.extend(summary)
    write_csv(
        folder / "sites.csv",
        [
            {k: v for k, v in row.items() if not k.startswith("_")}
            for row in candidates.values()
        ],
    )
    write_csv(folder / "places.csv", results)
    write_csv(folder / "systems.csv", balances)
    write_csv(folder / "pipes.csv", list(mains.values()))
    ordinary = {r["place_id"]: r for r in results if r["scenario"] == "adjusted"}
    audit.update(
        elevation_sensitivity(folder, places, pipes, systems, candidates, ordinary)
    )
    audit["outputs"] = {p.name: sha(p) for p in sorted(folder.iterdir())}
    (folder / "audit.json").write_text(
        json.dumps(audit, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output",
        type=Path,
        help="New directory for the hydraulic cases and elevation sensitivity",
    )
    out = parser.parse_args().output
    if out.exists():
        parser.error(f"{out} already exists. Choose a new directory.")
    with tempfile.TemporaryDirectory() as work:
        build(Path(work))
        shutil.copytree(work, out)
