"""Construct G1 counterfactuals in a fresh directory, without editing the register."""

import argparse
from collections import defaultdict
from contextlib import closing
from hashlib import file_digest
from pathlib import Path
import sqlite3

import numpy as np
from osgeo import gdal, ogr
import shapely as s
from shapely.ops import substring

from address_build import (
    Atlas,
    DATA,
    SOURCE,
    geom,
    mask,
    package,
    parts,
    put,
    rows,
    missing_links,
)
from address_model import random_stream
from address_paths import route
from growth_model import KEYS, FOOT, grow, place_geometry, protect, trim, opening_dates
from growth_spines import spines
from growth_model import join_visible
from growth_refit import clipped, fit
from growth_model import scales, served_network

BASE = DATA / "addresses" / "addresses.gpkg"
HOMES = BASE.with_name("housing.gpkg")
LAYERS = {
    "axes": ("LineString", "id place_id edge_id kind name"),
    "lots": ("Polygon", "id place_id first_year:i parent_id process"),
    "structures": (
        "Polygon",
        "id place_id parcel_id first_year:i locked:i built_year:i use floors:i roof finish",
    ),
    "doors": (
        "Point",
        "id place_id building_id reference_label residents:i households:i",
    ),
    "gates": ("Point", "id place_id door_id"),
    "walks": ("LineString", "id place_id door_id edge_id distance_m:r grade_pct:r"),
    "lanes": (
        "LineString",
        "id place_id kind first_year:i upgrade_year:i name grade_pct:r",
    ),
}


def read(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def landscape(src, atlas, p, pattern=None):
    key = p["id"]
    centre = geom(p["geom"])
    area = atlas.zones[key]["residential"]
    _, clear, street, _ = mask(atlas, dict(p, place_id=key), area)
    pins = (
        set(atlas.pins)
        if pattern
        else {
            r[0]
            for r in src.execute("""select parcel_id from structures where id in
     (select building_id from doors where id in (select context_door_id from address_cases union select target_door_id from address_cases union select door_id from address_aliases)
     or basis!='generated' or site_id is not null)""")
        }
    )
    pins.add("L-0516-134805")
    lots = {r["id"]: r for r in rows(src, "lots", key)}
    fixed = {
        i: geom(r["geom"])
        for i, r in lots.items()
        if protect(key, r["neighbourhood"], i, r["source_id"], pins)
    }
    if pattern or key in ("ST-0739", "ST-0516"):
        # A2 inherited long strips from the weighted national sampling frame.
        # Only unreferenced small housing sites can exchange that prototype.
        loose = {
            r[0]
            for r in src.execute(
                """select b.parcel_id from structures b
          join doors d on d.building_id=b.id where b.place_id=? and b.source_id is not null
          and b.[use]='housing' and d.households between 1 and 2 and d.basis='generated'
          and d.site_id is null""",
                (key,),
            )
        } - pins
        for i in loose:
            fixed.pop(i, None)
        setbacks = [
            g.buffer(2 if r["class"] == "trail" else 4, quad_segs=2)
            for r, g in atlas.edges.within(area.envelope.buffer(150))
            if r["kind"] != "ferry"
        ]
        clear = street.intersection(area).difference(s.union_all(setbacks))
        if pattern:
            clear = atlas.reserve_walks(clear)
    roots = [centre] + [geom(r["geom"]) for r in rows(src, "h.waymarks", key)]
    # Retain the exercise sites, market apron and immediate Orchard Lane scene.
    protected = [
        geom(r["geom"])
        for layer in ("h.shelter_sites", "h.shelter_paths")
        for r in rows(src, layer, key)
    ]
    protected.extend(pt.buffer(5) for pt in roots)
    if key == "ST-0516":
        orchard = geom(
            src.execute("select geom from doors where id='D-0516-10571'").fetchone()[0]
        ).buffer(102)
        for i, r in lots.items():
            if orchard.intersects(geom(r["geom"])):
                fixed[i] = geom(r["geom"])
                pins.add(i)
        protected.extend([orchard, s.Polygon(atlas.square)])
    planned = None
    if key == "ST-0012":
        planned = s.box(
            centre.x, area.bounds[1] - 100, area.bounds[2] + 100, area.bounds[3] + 100
        )
        protected.append(planned)
    retained = []
    for r in rows(src, "lanes", key):
        g = geom(r["geom"])
        if (
            r["kind"] == "jetty"
            or r["name"] == "Market Square"
            or (not pattern and r["id"].startswith("A-"))
        ):
            retained.append((g, r["kind"], r["name"], 1935))
        # A2's pedestrian shortcuts cross several subdivision gardens.
        # Commission its streets, then rebuild the links using the new gates.
        elif planned is not None and g.intersects(planned) and r["kind"] != "link":
            retained.append((g, r["kind"], r["name"], 2007))
        elif key == "ST-0516" and g.intersects(orchard):
            retained.append((g, r["kind"], r["name"], 1950))
    if planned is not None:
        # Older plan lines extend into the current park. End them at the
        # verge, then reconnect any isolated fragments on walkable land.
        green = s.union_all([g for _, g in atlas.parks.within(area)]).buffer(0.25)
        retained = [
            (part, kind, name, year)
            for g, kind, name, year in retained
            for part in parts(g.difference(green), "LineString")
            if part.length > 2
        ]
    reserved = s.union_all([g.buffer(2.15) for g, _, _, _ in retained] + protected)
    wall = s.union_all(list(fixed.values()))
    clear = clear.difference(wall).difference(reserved)
    roadspace = street.difference(
        wall.buffer(
            1 if (pattern.foot if pattern else key in FOOT) else 2.1, quad_segs=2
        )
    ).difference(reserved)
    edges = []
    for r, g in atlas.edges.within(area.envelope.buffer(100)):
        if r["kind"] in ("ferry", "approach"):
            continue
        if key == "ST-0516":
            g = g.difference(s.Polygon(atlas.square))
        edges.extend(parts(g.intersection(area.envelope.buffer(75)), "LineString"))
    grid = atlas.hill if key == "ST-0904" else atlas.elevation
    bearing = None
    if pattern and pattern.shore:
        nearest = s.get_point(s.shortest_line(centre, atlas.coast), 1)
        bearing = np.arctan2(nearest.x - centre.x, centre.y - nearest.y)
    seed = int(key[3:].replace("-", ""))
    network = spines(key, roadspace, edges, roots, grid.at, seed, pattern, bearing)
    print(
        key,
        "open hectares",
        round(clear.area / 1e4),
        "fixed lots",
        len(fixed),
        "spines",
        len(network),
        round(sum(g.length for g in network) / 1000, 1),
        "km",
        flush=True,
    )
    return lots, fixed, roots, clear, edges, network, retained, pins


def build_place(db, src, atlas, p, pattern=None):
    key = p["id"]
    lots, fixed, roots, clear, edges, network, retained, pins = landscape(
        src, atlas, p, pattern
    )
    stock = list(
        src.execute(
            """select b.*,h.roof as material,h.finish from structures b join h.homes h using(id)
    where b.place_id=? order by b.fid""",
            (key,),
        )
    )
    main = {r["parcel_id"]: r for r in stock if r["use"] != "store"}
    doors = list(rows(src, "doors", key))
    gates = {r["door_id"]: r for r in rows(src, "gates", key)}
    by_building = {r["building_id"]: geom(gates[r["id"]]["geom"]) for r in doors}
    moving = [i for i in lots if i not in fixed]
    rng = random_stream(key, "predecessors")
    # Earlier yards are hypotheses. No surviving structure predates 1950.
    early = {
        "ST-0904": 0.68,
        "ST-0739": 0.58,
        "ST-0907": 0.52,
        "ST-0516": 0.46,
        "ST-0649": 0.34,
        "ST-0012": 0.23,
    }
    first = {i: r["built_year"] for i, r in main.items()}
    for i, r in main.items():
        if (
            i not in fixed
            and r["built_year"] < 1968
            and rng.random() < (pattern.early if pattern else early[key])
        ):
            first[i] = int(rng.integers(1910, 1950))
        if r["use"] == "market":
            first[i] = 1910
    groups = defaultdict(list)
    for r in stock:
        groups[r["parcel_id"]].append(geom(r["geom"]))
    plans = {}
    parcel = {r["id"]: r["parcel_id"] for r in stock}
    form = random_stream(key, "replacement-plans")
    for d in doors:
        if not d["source_id"]:
            continue
        i = parcel[d["building_id"]]
        if i in fixed or i not in main:
            continue
        assert len(groups[i]) == 1 and main[i]["id"] == d["building_id"]
        # Model a modest new house on land released by the old survey strip.
        # Allow floor space for the retained units, with the same storey count.
        size = form.uniform(72, 126) + max(0, d["residents"] - 5) * 7
        if pattern:
            size = max(size, 48 * d["households"] / main[i]["floors"])
        w = np.sqrt(size * form.uniform(0.72, 1.58))
        h = size / w
        roof = s.box(-w / 2, 0, w / 2, h)
        if form.random() < 0.42:
            roof = roof.difference(s.box(w * 0.2, h * 0.67, w, h * 2))
            if pattern and roof.area * main[i]["floors"] < 48 * d["households"]:
                roof = s.box(-w / 2, 0, w / 2, h)
        door = s.Point(form.uniform(-0.27, 0.27) * w, 0)
        gate = s.Point(door.x, -form.uniform(1.7, 4.6))
        plans[i] = (s.box(-w / 2 - 2, gate.y, w / 2 + 2, h + 4), roof, door, gate)
        groups[i] = [roof]
        by_building[d["building_id"]] = gate
    fronts = [by_building[main[i]["id"]] for i in moving]
    margins = {
        "ST-0904": 0.6,
        "ST-0516": 0.4,
        "ST-0649": 0.4,
        "ST-0739": 1.5,
        "ST-0012": 0.9,
        "ST-0907": 1.15,
    }
    plots = trim(
        [plans[i][0] if i in plans else geom(lots[i]["geom"]) for i in moving],
        fronts,
        [groups[i] for i in moving],
        pattern.margin if pattern else margins[key],
    )
    revised = dict(zip(moving, plots, strict=True))
    scale = None
    centroids = None
    if pattern:
        hh = {parcel[d["building_id"]]: d["households"] for d in doors}
        required = [
            max(
                66,
                48 * hh[i] / max(1, main[i]["floors"] - int(main[i]["use"] == "mixed")),
            )
            for i in moving
        ]
        roofs = [plans[i][1] if i in plans else geom(main[i]["geom"]) for i in moving]
        areas = s.area(roofs)
        centroids = s.get_coordinates(s.centroid(roofs))
        scale = scales(plots, clear.area, required, areas)
    placements = grow(
        key,
        clear,
        network + edges + [g for g, _, _, _ in retained],
        roots,
        plots,
        fronts,
        np.array([first[i] for i in moving]),
        pattern,
        scale,
        centroids,
        atlas.suitable if pattern else None,
    )
    transforms = dict(zip(moving, placements, strict=True))
    # Older subdivisions cut a rectangle against the developable area, then
    # used the remnant as a roof. Keep that outline for the yard only.
    refitted = set()
    for d in doors:
        i = parcel[d["building_id"]]
        if i not in fixed or i in pins or len(groups[i]) != 1 or not d["source_id"]:
            continue
        roof = groups[i][0]
        if not clipped(roof):
            continue
        gate = by_building[d["building_id"]]
        floors = max(1, main[i]["floors"] - int(main[i]["use"] == "mixed"))
        plan, door = fit(roof, fixed[i], gate, 48 * d["households"] / floors)
        plans[i] = (fixed[i], plan, door, gate)
        refitted.add(i)
    print(
        key, len(refitted), "buildings refitted inside their existing yards", flush=True
    )
    print(key, "positioned", len(transforms), flush=True)

    def moved(i, r, part=1):
        g = plans[i][part] if i in plans else geom(r["geom"])
        return place_geometry(g, transforms[i]) if i in transforms else g

    records = []
    for i, r in lots.items():
        parent = None
        if i in fixed:
            process = (
                "subdivision"
                if key == "ST-0012" and r["neighbourhood"] == "New gardens"
                else "anchor"
            )
        else:
            t = transforms[i]
            parent = moving[t.parent] if t.parent is not None else None
            process = (
                "court" if parent else "frontage" if t.setback < 22 else "backland"
            )
        lot = place_geometry(revised[i], transforms[i]) if i in transforms else fixed[i]
        records.append((lot, i, key, first[i], parent, process))
    put(db, "lots", records)
    walls = {}
    buildings = []
    for r in stock:
        i = r["parcel_id"]
        shape = moved(i, r)
        walls[r["id"]] = shape
        built = r["built_year"]
        start = first[i]
        if r["use"] == "store":
            built = start = max(start, built)
        buildings.append(
            (
                shape,
                r["id"],
                key,
                i,
                start,
                int(i in fixed and i not in refitted),
                built,
                r["use"],
                r["floors"],
                r["material"],
                r["finish"],
            )
        )
    put(db, "structures", buildings)
    entries = []
    gatepoints = []
    for r in doors:
        i = parcel[r["building_id"]]
        g = gates[r["id"]]
        entries.append(
            (
                moved(i, r, 2),
                r["id"],
                key,
                r["building_id"],
                r["label"],
                r["residents"],
                r["households"],
            )
        )
        gatepoints.append((moved(i, g, 3), g["id"], key, r["id"]))
    put(db, "doors", entries)
    put(db, "gates", gatepoints)
    routes(
        db,
        atlas,
        key,
        entries,
        gatepoints,
        walls,
        network,
        retained,
        parcel,
        first,
        pattern,
    )


def graded(atlas, key, features):
    """Maximum sampled terrain grade, retaining unknowns at raster edges."""
    if not features:
        return []
    points, idx = s.get_coordinates(
        s.segmentize([r[0] for r in features], 12.5 if key == "ST-0904" else 25),
        return_index=True,
    )
    x, y = points.T
    if key == "ST-0904":
        z = atlas.hill.at
        grade = (
            100
            * np.hypot(z(x + 25, y) - z(x - 25, y), z(x, y + 25) - z(x, y - 25))
            / 50
        )
    else:
        grade = 100 * np.tan(np.radians(atlas.slope.at(x, y)))
    maxima = np.maximum.reduceat(grade, np.flatnonzero(np.diff(idx, prepend=-1)))
    return [
        (*r, round(float(v), 2) if np.isfinite(v) else None)
        for r, v in zip(features, maxima, strict=True)
    ]


def routes(
    db,
    atlas,
    key,
    entries,
    gates,
    walls,
    network,
    retained,
    parcel,
    first,
    pattern=None,
):
    starts = [(d[0], g[0]) for d, g in zip(entries, gates, strict=True)]
    bounds = s.box(*s.total_bounds([g for d, g in starts]))
    extent = bounds.buffer(1050 if atlas.streams.within(bounds) else 480)
    land = atlas.land.intersection(extent)
    barriers = [
        g.intersection(extent)
        for layer in (atlas.streams, atlas.lakes, atlas.parks, atlas.fields)
        for _, g in layer.within(extent)
    ]
    if pattern:
        barriers.extend(atlas.neighbours(key, extent))
    with closing(read(atlas.housing if pattern else HOMES)) as h:
        barriers.extend(geom(r["geom"]) for r in rows(h, "shelter_pads", key))
    if key == "ST-0516":
        barriers.append(s.Polygon(atlas.square).buffer(-0.01))
    edges = []
    axes = []
    for r, g in atlas.edges.within(extent):
        if (
            r["kind"] in ("ferry", "approach")
            or r["class"] in ("causeway", "ferry")
            or r["dry_walk_min"] is None
            or r["name"] == "Edor visiting office path"
        ):
            continue
        if key == "ST-0516":
            g = g.difference(s.Polygon(atlas.square))
        edges.extend((r["id"], line) for line in parts(g, "LineString"))
        for line in parts(g.intersection(extent), "LineString"):
            axes.append(
                (
                    line,
                    f"{key}-T{len(axes) + 1:05d}",
                    key,
                    r["id"],
                    "trail" if r["class"] == "trail" else "road",
                    r["name"] or "",
                )
            )
    put(db, "axes", axes)
    if pattern:
        network = served_network(network, [g for _, g in starts])
    lanes = network + [g for g, kind, _, _ in retained if kind != "jetty"]
    joins = missing_links(lanes, [g for _, g in edges])
    # From a gate onward even a garden is an obstacle. A fraction of a
    # millimetre accommodates roundoff in the gate-on-boundary calculation.
    gardens = s.buffer([geom(r["geom"]) for r in rows(db, "lots", key)], -0.0002)
    paths = route(
        [],
        gardens,
        edges,
        land,
        barriers,
        lanes,
        junctions=[(gate, gate) for _, gate in starts] + joins,
        margin=14,
    )
    for i, (door, gate) in enumerate(starts):
        if paths[i]:
            edge, line = paths[i]
            paths[i] = edge, s.LineString([door, gate, *list(line.coords)[1:]])
    with closing(read(atlas.register if pattern else BASE)) as base:
        keep = {
            r["door_id"]: r
            for r in base.execute(
                """select * from walks where door_id in ('D-0516-10571','D-0516-10584','D-0516-134805','D-0516-10948','D-0516-10948X')"""
            )
        }
        ids = {r["door_id"]: r["id"] for r in rows(base, "walks", key)}
    for i, d in enumerate(entries):
        if d[1] in keep:
            r = keep[d[1]]
            paths[i] = r["edge_id"], geom(r["geom"])
    if any(item is None for item in paths[: len(starts)]):
        join_visible(starts, paths, land, [*walls.values(), *barriers], gardens)
    absent = [i for i, item in enumerate(paths) if not item]
    if absent:
        raise ValueError((key, "unconnected", len(absent), absent[:5]))
    walks = []
    for d, (edge, g) in zip(entries, paths):
        walks.append((g, ids[d[1]], key, d[1], edge, round(g.length, 3)))
    put(db, "walks", graded(atlas, key, walks))
    # The first adjacent settlement opens a track. A later group can fund
    # a wider lane. Roadless sites keep their paths even at full occupancy.
    tree = s.STRtree([g[0] for g in gates])
    ids = np.array([parcel[r[3]] for r in entries])
    result = []

    def add(g, kind, name, year, upgrade=None):
        result.append(
            (g, f"{key}-G{len(result) + 1:05d}", key, kind, int(year), upgrade, name)
        )

    for section in s.get_parts(s.node(s.multilinestrings(network))) if network else []:
        bounds = np.linspace(0, section.length, 1 + int(np.ceil(section.length / 120)))
        for start, end in zip(bounds, bounds[1:]):
            g = section if len(bounds) == 2 else substring(section, start, end)
            adjacent = set(ids[tree.query(g, predicate="dwithin", distance=34)])
            years = sorted(first[i] for i in adjacent)
            year = years[0] if years else 2025
            if (
                not (pattern.foot if pattern else key in FOOT)
                and len(years) >= 5
                and years[4] + 5 <= 2026
            ):
                add(g, "lane", "", year, years[4] + 5)
            else:
                add(g, "path", "", year)
    commissioned = set()
    for g, kind, name, year in retained:
        add(g, kind, name, year, year if kind == "lane" else None)
        if key == "ST-0012":
            commissioned.add(result[-1][1])
    for _, g in paths[len(starts) :]:
        nearby = ids[tree.query(g, predicate="dwithin", distance=55)]
        add(g, "link", "", min((first[i] for i in nearby), default=2025))
    local = [r for r in result if r[3] != "jetty"]
    dates = opening_dates(
        [r[0] for r in local],
        [g for _, g in edges],
        [r[4] for r in local],
        [2007 if r[1] in commissioned else 0 for r in local],
    )
    timed = [
        (*r[:4], yr, max(r[5], yr) if r[5] else None, r[6])
        for r, yr in zip(local, dates, strict=True)
    ]
    timed.extend(r for r in result if r[3] == "jetty")
    put(db, "lanes", graded(atlas, key, timed))
    print(key, len(walks), "walks", len(joins), "connecting paths", flush=True)


def build(directory):
    gdal.UseExceptions()
    ogr.UseExceptions()
    directory.mkdir(exist_ok=True, parents=True)
    path = directory / "growth.gpkg"
    with closing(read(BASE)) as src, closing(read(SOURCE)) as nation:
        src.execute("attach database ? as h", (HOMES.resolve().as_uri() + "?mode=ro",))
        national, base, housing = map(digest, (SOURCE, BASE, HOMES))
        if tuple(src.execute("select version,sha256 from edition").fetchone()) != (
            "2026.7-A2",
            national,
        ) or tuple(
            src.execute(
                "select version,parent,sha256 from h.housing_edition"
            ).fetchone()
        ) != ("2026.7-H1", "2026.7-A2", base):
            raise ValueError("Growth requires matched 2026.7, A2 and H1 packages")
        atlas = Atlas(nation)
        with closing(package(path, LAYERS, {})) as db:
            db.execute(
                "create table inputs (fid INTEGER PRIMARY KEY, edition TEXT UNIQUE,sha256 TEXT)"
            )
            db.executemany(
                "insert into inputs values(NULL,?,?)",
                [("2026.7", national), ("2026.7-A2", base), ("2026.7-H1", housing)],
            )
            db.execute(
                "insert into gpkg_contents(table_name,data_type,identifier) values('inputs','attributes','inputs')"
            )
            for k in KEYS:
                p = src.execute("select * from localities where id=?", (k,)).fetchone()
                build_place(db, src, atlas, p)
                db.commit()
            db.execute(
                "update gpkg_contents set last_change='2026-01-01T00:00:00.000Z'"
            )
            db.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    build(parser.parse_args().directory)
