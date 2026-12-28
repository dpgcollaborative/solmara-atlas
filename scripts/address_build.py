"""Build the 2026.7 address extension. See ADDRESSES.md for commands and limits."""

import argparse
from collections import defaultdict
import hashlib
from pathlib import Path
import sqlite3
import struct
import time

import numpy as np
from osgeo import ogr, gdal, osr
import shapely as s

from national_homes import DATA, PROJECT, INVERSE, features, bearing, Terrain
from address_model import (
    PILOTS,
    identity,
    allocate,
    frontage,
    outward_gate,
    layout,
    random_stream,
    street,
    numbers,
)
import address_streets
import address_footprints
import address_paths
import address_register

VERSION = "2026.7-A2"
SOURCE = DATA / "current/solmara.gpkg"
GEO = {
    "localities": (
        "Point",
        "id name commune_code commune district_code district province_code zone mobile households:i residents:i postcode area_ha:r",
    ),
    "lots": ("Polygon", "id place_id source_id neighbourhood"),
    "structures": (
        "Polygon",
        "id place_id parcel_id source_id use floors:i roof built_year:i height_m:r area_m2:r",
    ),
    "landmarks": ("Point", "id place_id name"),
    "lanes": ("LineString", "id place_id kind name"),
    "doors": (
        "Point",
        "id place_id building_id source_id label number street number_state basis access_point site_id households:i residents:i floors:i use neighbourhood slope_pct:r elevation_m:r exposure",
    ),
    "gates": ("Point", "id place_id door_id"),
    "walks": (
        "LineString",
        "id place_id door_id edge_id fraction:r distance_m:r max_grade_pct:r",
    ),
}
PARENTS = {
    "structures": ("parcel_id", "lots"),
    "doors": ("building_id", "structures"),
    "gates": ("door_id", "doors"),
    "walks": ("door_id", "doors"),
}


def package(path, geo=GEO, parents=PARENTS):
    if path.exists():
        raise FileExistsError(f"Use an empty output directory: {path}")
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32744)
    gp = ogr.GetDriverByName("GPKG").CreateDataSource(str(path))
    for name, (kind, fields) in geo.items():
        layer = gp.CreateLayer(
            name, crs, getattr(ogr, "wkb" + kind), options=["SPATIAL_INDEX=NO"]
        )
        for field in fields.split():
            key, _, typ = field.partition(":")
            layer.CreateField(
                ogr.FieldDefn(
                    key, {"i": ogr.OFTInteger, "r": ogr.OFTReal, "": ogr.OFTString}[typ]
                )
            )
    layer = None
    gp = None
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("pragma foreign_keys=on")
    for name in geo:
        db.execute(f"create unique index {name}_key on {name}(id)")
        if name != "localities":
            db.execute(f"create index {name}_place on {name}(place_id)")
    for table, (field, _) in parents.items():
        db.execute(f"create index {table}_parent on {table}({field})")
    return db


def geom(blob):
    size = [0, 32, 48, 48, 64][(blob[3] >> 1) & 7]
    return s.from_wkb(blob[8 + size :])


def put(db, name, records):
    if not records:
        return
    shapes = [r[0] for r in records]
    header = b"GP\x00\x01" + struct.pack("<i", 32744)
    blobs = s.to_wkb(shapes, byte_order=1)
    args = ",".join(["?"] * len(records[0]))
    db.executemany(
        f"insert into {name} values(NULL,{args})",
        ((header + g, *r[1:]) for g, r in zip(blobs, records, strict=True)),
    )
    a, b, c, d = s.total_bounds(shapes)
    db.execute(
        """UPDATE gpkg_contents SET min_x=min(coalesce(min_x,?),?),min_y=min(coalesce(min_y,?),?),
    max_x=max(coalesce(max_x,?),?), max_y=max(coalesce(max_y,?),?) WHERE table_name=?""",
        (a, a, b, b, c, c, d, d, name),
    )


def rows(db, name, key=None):
    query = f"select * from {name}"
    return (
        db.execute(query + " order by rowid")
        if key is None
        else db.execute(query + " where place_id=? order by fid", (key,))
    )


class Layer:
    def __init__(self, items):
        self.items = list(items)
        self.tree = s.STRtree([g for _, g in self.items])

    def within(self, area):
        return [
            self.items[i] for i in sorted(self.tree.query(area, predicate="intersects"))
        ]


def projected(db, name):
    for row in rows(db, name):
        yield row, s.transform(geom(row["geom"]), PROJECT.transform, interleaved=False)


class Grid:
    def __init__(self, file):
        grid = gdal.Open(str(DATA / "national" / file))
        self.z = grid.ReadAsArray().astype(float)
        self.x, self.dx, _, self.y, _, self.dy = grid.GetGeoTransform()
        self.z[self.z == grid.GetRasterBand(1).GetNoDataValue()] = np.nan

    def at(self, x, y):
        x, y = INVERSE.transform(x, y)
        return self.z[
            np.floor((y - self.y) / self.dy).astype(int),
            np.floor((x - self.x) / self.dx).astype(int),
        ]

    def gradient(self, pt):
        x, y = pt.coords[0]
        a = self.at(
            np.array([x - 120, x + 120, x, x]), np.array([y, y, y - 120, y + 120])
        )
        return np.degrees(np.arctan2(a[1] - a[0], a[2] - a[3])) % 180


class Atlas:
    def __init__(self, source):
        self.source = source
        self.terrain = Terrain(DATA / "national")
        self.elevation = Grid("elevation_100m.tif")
        self.hill = Grid("orvan_25m.tif")
        self.slope = Grid("slope_100m.tif")
        self.land = s.union_all([g for _, g in projected(source, "islands")])
        self.coast = s.union_all([part.exterior for part in s.get_parts(self.land)])
        self.zones = defaultdict(dict)
        for p, g in features("built-up"):
            self.zones[p["settlementId"]][p["kind"]] = g
        self.parks = Layer((p, g) for p, g in features("blocks") if p["kind"] == "park")
        self.fields = Layer(
            (r, geom(r["geom"]))
            for r in rows(source, "parcels")
            if r["land_use"] == "cropland"
        )
        self.edges = Layer(projected(source, "net_edges"))
        self.streams = Layer(projected(source, "water_reaches"))
        self.lakes = Layer(projected(source, "lakes"))
        self.contours = Layer(projected(source, "contours"))
        self.ports = Layer(
            (p, g) for p, g in projected(source, "net_stops") if p["kind"] == "port"
        )
        self.admin = {p["adm3_pcode"]: g for p, g in projected(source, "adm3")}
        self.square = geom(
            source.execute("select geom from market_perimeter").fetchone()[0]
        )
        self.services = dict(source.execute("select id,name from services"))
        self.eligible = {
            r[0] for r in source.execute("select address_id from residential_points")
        }
        self.story = dict(
            source.execute(
                "select address_id,residents from residential_points where kind='story'"
            )
        )
        self.orig = defaultdict(list)
        for r in rows(source, "addresses"):
            self.orig[r["building_id"]].append(r)
        self.parcels = {r["id"]: geom(r["geom"]) for r in rows(source, "parcels")}
        self.buildings = defaultdict(list)
        for r in rows(source, "buildings"):
            self.buildings[r["place_id"]].append(r)


def parts(g, kind):
    if g.is_empty:
        return
    if g.geom_type == kind:
        yield g
    elif hasattr(g, "geoms"):
        for sub in g.geoms:
            yield from parts(sub, kind)


def mask(atlas, p, area):
    # The current residential zones already exclude the mapped river banks.
    # Re-screen at lot scale, including every public and private approach.
    nearby = area.envelope.buffer(150)
    green = [g for _, g in atlas.parks.within(area)]
    excluded = green + [g for _, g in atlas.fields.within(area)]
    excluded.extend(g for _, g in atlas.lakes.within(nearby))
    excluded.extend(
        g.buffer(min(135, 31 + 8 * np.sqrt(r["area_km2"])), quad_segs=3)
        for r, g in atlas.streams.within(nearby)
    )
    excluded.append(atlas.terrain.unsuitable(area))
    # Narrow breaks in the residential envelope do not imply a barrier.
    # Close those seams for local travel only, before excluding protected land.
    ground = (
        area.buffer(25)
        .intersection(atlas.admin[p["commune_code"]])
        .intersection(atlas.land)
    )
    if p["place_id"] == "ST-0516":
        ground = ground.difference(s.Polygon(atlas.square))
    barriers = [
        *excluded,
        *(g for _, g in atlas.fields.within(ground)),
        *(g for _, g in atlas.parks.within(ground)),
        atlas.terrain.unsuitable(ground),
    ]
    ground = ground.difference(s.union_all([g for g in barriers if not g.is_empty]))
    street_area = area.buffer(9).buffer(-9).union(area).intersection(ground)
    excluded.extend(
        atlas.parcels[r["parcel_id"]] for r in atlas.buildings[p["place_id"]]
    )
    if p["place_id"] == "ST-0516":
        excluded.append(s.Polygon(atlas.square))
    domain = area.intersection(atlas.admin[p["commune_code"]]).intersection(atlas.land)
    free = domain.difference(s.union_all([g for g in excluded if not g.is_empty]))
    roads = [
        g.buffer(4 if e["class"] != "trail" else 2, quad_segs=2)
        for e, g in atlas.edges.within(nearby)
        if e["kind"] != "ferry"
    ]
    return free, free.difference(s.union_all(roads)), street_area, ground


def character(p, x, y, radius):
    key = p["place_id"]
    if np.hypot(x, y) < radius * 0.24:
        return {
            "ST-0516": "Market quarter",
            "ST-0649": "Port centre",
            "ST-0904": "Meeting green",
            "ST-0739": "Village centre",
        }.get(key, "Centre")
    if key == "ST-0649" and x < -radius * 1.35:
        return "Western extension"
    if key == "ST-0012" and x > 0:
        return "New gardens"
    if key == "ST-0516" and x < 0 and y > 0:
        return "Orchard quarter"
    if key == "ST-0904":
        return "Upper terraces" if y > 0 else "Lower terraces"
    return ("North" if y >= 0 else "South") + (" east" if x >= 0 else " west")


def inventory(atlas, p, centre):
    key = p["place_id"]
    area = atlas.zones[key]["residential"]
    radius = np.sqrt(area.area / np.pi)
    hill = p["zone"] == "remote-highland"
    island = p["zone"] == "outer-island"
    urban = p["place_type"] in ("town", "port-city", "market-town")
    rng = random_stream(key, "homes")
    offset = int(rng.integers(60))
    free, clear, street_area, ground = mask(atlas, p, area)
    angle = bearing(area)
    if key == "ST-0904":
        angle = atlas.hill.gradient(centre)
    elif hill:
        grade = atlas.elevation.gradient(centre)
        if np.isfinite(grade):
            angle = grade
    elif p["zone"] in ("coastal-fishing", "outer-island"):
        coast = s.get_point(s.shortest_line(centre, atlas.coast), 1)
        angle = np.degrees(np.arctan2(coast.x - centre.x, centre.y - coast.y))
    elif key == "ST-0012":
        angle += 12
    buildings = []
    for r in atlas.buildings[key]:
        lot = atlas.parcels[r["parcel_id"]]
        buildings.append((geom(r["geom"]), lot, r, None, None, None, None, r["fid"]))
    old = sum(r["kind"] == "housing" for r in atlas.buildings[key])
    ratio = 0.53 if key == "ST-0649" else 0.74 if urban else 0.98
    goal = max(0, round(p["households"] * ratio) - old)
    extra, axes = layout(key, area, clear, angle, goal, urban, hill, island)
    buildings.extend(
        (b, pad, None, t, int(row), side, st, int(slot))
        for b, pad, t, row, side, st, slot in extra
    )
    lanes = []
    names = {}
    for row, kind, line in axes:
        name = street(row, offset) if row >= 0 else ""
        if name and (hill or island):
            name = name.split()[0] + (" Steps" if kind == "steps" else " Path")
        names[row] = name
        for g in parts(line.intersection(free), "LineString"):
            if g.length >= 9:
                lanes.append((g, kind, name))
    references = lanes
    lanes = []
    if hill:
        for b, pad, t, row, side, st, slot in extra:
            corners = list(pad.exterior.coords)[:4]
            line = s.LineString(corners[2:4] if side == 1 else corners[:2])
            lanes.append((line, "terrace", ""))
    if key == "ST-0516":
        lanes.append((atlas.square, "lane", "Market Square"))
    if key == "ST-0739":
        pt = next(g for r, g in atlas.ports.items if r["id"] == "PT-0739")
        ferry = next(
            g
            for r, g in atlas.edges.items
            if r["ferry_id"] == "FR-02" and r["kind"] == "ferry"
        )
        lanes.append(
            (s.LineString([pt, ferry.interpolate(-32)]), "jetty", "Pyr Landing")
        )
    # Assign homes after reserving the story households exactly once.
    stock = []
    for b, pad, r, t, row, side, st, slot in buildings:
        old = atlas.orig[r["id"]] if r else []
        story = atlas.story.get(old[0]["id"]) if old else None
        pt = b.centroid
        x, y = pt.x - centre.x, pt.y - centre.y
        hood = character(p, x, y, radius)
        use = r["kind"] if r else "housing"
        if use == "centre":
            use = "market" if r["source"] == "market" else "office"
        if (
            use == "housing"
            and not story
            and not old
            and rng.random() < (0.072 if urban else 0.025)
        ):
            use = "mixed"
        infill = hood == "Western extension" and not old
        age = int(rng.triangular(1950, 1984, 2026))
        if infill or hood == "New gardens":
            age = int(rng.integers(2008, 2026))
        roof = rng.choice(
            ["metal", "tile", "concrete", "thatch"],
            p=[0.44, 0.19, 0.37, 0]
            if urban and not infill
            else [0.72, 0.14, 0.08, 0.06],
        )
        stock.append(
            dict(
                slot=slot,
                shape=b,
                lot=pad,
                existing=r,
                old=old,
                story=story,
                hood=hood,
                use=use,
                year=age,
                roof=str(roof),
                target=t,
                row=row,
                side=side,
                station=st,
                x=x,
                y=y,
                hh=int(bool(story)),
                pop=story or 0,
            )
        )
    homes = [
        r
        for r in stock
        if r["use"] in ("housing", "mixed")
        and not r["story"]
        and (not r["old"] or r["old"][0]["id"] in atlas.eligible)
    ]
    total = p["households"] - sum(r["hh"] for r in stock)
    if len(homes) > total:
        for r in homes[total:]:
            r["use"] = "workshop"
        homes = homes[:total]
    weights = []
    for r in homes:
        distance = np.hypot(r["x"], r["y"]) / radius
        intensity = 0.75 + 1.9 * np.exp(-distance * 2) if urban else 1
        if key == "ST-0649" and distance < 0.46 and rng.random() < 0.14:
            intensity *= 2.6
        weights.append(min(220, r["shape"].area) * intensity * rng.uniform(0.55, 1.35))
    if total:
        counts = allocate(total, weights)
        residents = p["residents"] - sum(r["pop"] for r in stock)
        # Distribute the residual after one person per household. A multinomial draw gives single homes different household sizes.
        people = counts + rng.multinomial(int(residents - total), counts / counts.sum())
        for r, n, m in zip(homes, counts, people, strict=True):
            r["hh"], r["pop"] = int(n), int(m)
    corridors = [(line, kind, names[row]) for row, kind, line in axes]
    return (
        stock,
        lanes,
        names,
        area.area,
        urban,
        hill,
        island,
        references,
        corridors,
        street_area,
        ground,
    )


TREES = "Mango Guava Banyan Tamarind Lemon Lime Cedar Fig Palm Ginger Breadfruit Papaya Pepper Nutmeg Clove Coffee Iris Hibiscus Lily Bamboo Cashew Almond".split()
COLOURS = "Blue Red Twin Little Old White Silver Lower Green Upper Golden Yellow Coral Rose Three New West East Grey Indigo".split()
SUFFIX = "House Cottage Lodge Garden Yard".split()


def locator(i, x, y, where, street_name, number, formal, site, rng):
    if formal and street_name:
        if rng.random() < 0.028:
            return f"Gate on {street_name}", None, street_name, "unknown"
        return f"{number} {street_name}", str(number), street_name, "assigned"
    if site:
        return site, None, None, "inapplicable"
    direction = [
        "east",
        "north-east",
        "north",
        "north-west",
        "west",
        "south-west",
        "south",
        "south-east",
    ][round(np.arctan2(y, x) * 4 / np.pi) % 8]
    if i % 5 == 1 or (where not in ("village centre", "town centre") and i % 4 == 0):
        return (
            f"{max(5, round(np.hypot(x, y) / 5) * 5)} m {direction} of the {where}",
            None,
            None,
            "inapplicable",
        )
    # House names need only be familiar within a neighbourhood. Search can
    # return several candidates. Coordinates and colour are never identifiers.
    name = f"{COLOURS[i % len(COLOURS)]} {TREES[(i // len(COLOURS) + 7 * i) % len(TREES)]} {SUFFIX[i // (len(TREES) * len(COLOURS)) % len(SUFFIX)]}"
    return name, None, None, "inapplicable"


def sample(grid, points):
    xy = s.get_coordinates(points)
    return grid.at(xy[:, 0], xy[:, 1])


def rounded(v):
    return round(float(v), 1) if np.isfinite(v) else None


def build_place(db, atlas, p, centre):
    key = p["place_id"]
    (
        stock,
        special,
        names,
        area,
        urban,
        hill,
        island,
        references,
        corridors,
        street_area,
        ground,
    ) = inventory(atlas, p, centre)
    # Keep issuance independent of subsequent adjustments to walls or yards.
    for r in stock:
        r["capacity_area"] = r["shape"].area
        r["original_lot"] = r["lot"]
    address_footprints.refine(stock, key, urban)
    roads_out = [
        g
        for e, g in atlas.edges.within(ground)
        if e["kind"] == "alignment" and e["class"] not in ("trail", "causeway", "ferry")
    ]
    lanes = (
        address_streets.align(corridors, stock, street_area, roads_out, ground)
        + special
    )
    motor_lanes = s.STRtree([g for g, k, _ in lanes if k == "lane"])
    rng = random_stream(key, "architecture")
    put(
        db,
        "localities",
        [
            (
                centre,
                key,
                p["name"],
                p["commune_code"],
                p["commune_name"],
                p["district_code"],
                p["district_name"],
                p["province_code"],
                p["zone"],
                p["mobile"],
                p["households"],
                p["residents"],
                p["commune_code"][3:],
                area / 10000,
            )
        ],
    )
    lots, structures, doors, gates = [], [], [], []
    anchors = [r["shape"].centroid for r in stock]
    slope = np.tan(np.radians(sample(atlas.slope, anchors))) * 100
    elevation = sample(atlas.elevation, anchors)
    coast = s.distance(atlas.coast, anchors)
    channels = [
        g
        for _, g in atlas.streams.within(
            atlas.zones[key]["residential"].envelope.buffer(500)
        )
    ]
    river = (
        s.distance(s.union_all(channels), anchors)
        if channels
        else np.full(len(anchors), np.inf)
    )
    roads = [
        (r["name"], g)
        for r, g in atlas.edges.within(
            atlas.zones[key]["residential"].envelope.buffer(400)
        )
        if r["name"] and r["kind"] not in ("ferry", "approach", "access_path")
    ]
    near = Layer(
        roads + [(n, g) for g, k, n in references + special if n and k != "jetty"]
    )
    fronts = []
    numbered = []
    reserved = set()
    # Local landmarks are wayfinding aids on the foot network.
    places = []
    if not urban:
        choices = (
            ["water stand", "meeting tree", "old oven", "garden steps"]
            if hill
            else ["boat shed", "net racks", "water stand", "market tree"]
            if island or p["zone"] == "coastal-fishing"
            else ["well", "bread oven", "meeting tree", "loading bay"]
        )
        for pos, (line, kind, _) in enumerate(
            sorted(
                (lane for lane in references + special if lane[1] in ("path", "lane")),
                key=lambda z: -z[0].length,
            )[:4]
        ):
            pt = line.interpolate(0.35 + 0.1 * pos, normalized=True)
            places.append((pt, identity("K", key, pos + 1), key, "The " + choices[pos]))
        places = address_streets.verges(places, lanes, roads, stock, street_area)
        put(db, "landmarks", places)

    for i, r in enumerate(stock):
        b, pad, old = r["shape"], r["lot"], r["existing"]
        lot = identity("L", key, r["slot"])
        bid = identity("B", key, r["slot"])
        use = r["use"]
        lots.append((pad, lot, key, old["parcel_id"] if old else None, r["hood"]))
        floors = max(1, int(np.ceil(48 * r["hh"] / r["capacity_area"]))) + int(
            use == "mixed"
        )
        if use == "office":
            floors = int(rng.integers(2, 7 if urban else 4))
        elif (
            use == "housing"
            and floors == 1
            and rng.random() < (0.48 if urban else 0.16)
        ):
            floors = 2
        if floors >= 3:
            r["roof"] = "concrete"
        if use == "market":
            r["roof"] = "tile"
        height = round(floors * 3.1 + (1.6 if r["roof"] != "concrete" else 0.5), 1)
        if use == "market":
            height = 11.6
        structures.append(
            (
                b,
                bid,
                key,
                lot,
                old["id"] if old else None,
                use,
                floors,
                r["roof"],
                r["year"],
                height,
                round(b.area, 2),
            )
        )
        # A detached kitchen, net store or workshop shares a compound.
        if not old:
            entry = frontage(b, pad, r["target"])
        if not old and rng.random() < (0.07 if urban else 0.26):
            for corner in list(pad.exterior.coords)[:4]:
                pt = s.LineString([corner, pad.centroid]).interpolate(3.1)
                shed = s.box(pt.x - 1.3, pt.y - 1.3, pt.x + 1.3, pt.y + 1.3)
                if (
                    pad.contains_properly(shed)
                    and b.distance(shed) > 0.55
                    and shed.distance(r["target"]) > 8
                    and shed.distance(s.LineString(entry)) > 0.65
                    and not len(
                        motor_lanes.query(shed, predicate="dwithin", distance=2.3)
                    )
                ):
                    structures.append(
                        (
                            shed,
                            bid + "S",
                            key,
                            lot,
                            None,
                            "store",
                            1,
                            "metal",
                            max(r["year"], 2004),
                            2.8,
                            6.76,
                        )
                    )
                    break
        for num, a in enumerate(r["old"] or [None]):
            did = identity("D", key, r["slot"]) + ("X" if num else "")
            if a:
                point = geom(a["geom"])
                gate = outward_gate(b, pad, point)
            else:
                point, gate = entry
            site = a["site_id"] if a else None
            if a and a["basis"] != "sector":
                label, number, st, state = (
                    a["number"] + " " + a["street"],
                    a["number"],
                    a["street"],
                    "assigned",
                )
                basis = a["basis"]
                reserved.add((st, number))
            else:
                if old:
                    st = None
                    side = 1
                    station = 0
                    if near.items:
                        original = (
                            gate
                            if pad is r["original_lot"]
                            else outward_gate(b, r["original_lot"], point)
                        )
                        st, line = near.items[near.tree.nearest(original)]
                        station = line.project(original)
                        v = s.get_coordinates(line)
                        side = np.sign(
                            (v[-1, 0] - v[0, 0]) * (original.y - v[0, 1])
                            - (v[-1, 1] - v[0, 1]) * (original.x - v[0, 0])
                        )
                        if st in names.values():
                            station = r["x"]
                else:
                    st, side, station = names[r["row"]], r["side"], r["station"]
                informal = r["hood"] == "Western extension" and r["year"] >= 2008
                formal = not (hill or island or informal or site) and (
                    urban or p["zone"] == "peri-urban" or rng.random() < 0.13
                )
                ref, where = centre, ("town centre" if urban else "village centre")
                if places:
                    k = min(places, key=lambda z: z[0].distance(gate))
                    if k[0].distance(gate) < centre.distance(gate) or hill:
                        ref, where = k[0], k[3].lower()[4:]
                label, number, st, state = locator(
                    i + int(key.replace("-", "")[2:]) % 667,
                    gate.x - ref.x,
                    gate.y - ref.y,
                    where,
                    st,
                    0,
                    formal,
                    atlas.services.get(site),
                    rng,
                )
                if state == "assigned":
                    fronts.append((st, side, station))
                    numbered.append(len(doors))
                basis = "generated"
            exposure = []
            if coast[i] < 300 and elevation[i] < 10:
                exposure.append("Low coast")
            if river[i] < 150:
                exposure.append("Near channel")
            if slope[i] >= 12:
                exposure.append("Steep ground")
            doors.append(
                (
                    point,
                    did,
                    key,
                    bid,
                    a["id"] if a else None,
                    label,
                    number,
                    st,
                    state,
                    basis,
                    a["access_point"] if a else "main",
                    site,
                    r["hh"] if not num else 0,
                    r["pop"] if not num else 0,
                    floors,
                    use,
                    r["hood"],
                    rounded(slope[i]),
                    rounded(elevation[i]),
                    "|".join(exposure),
                )
            )
            gates.append((gate, "G" + did[1:], key, did))
    for index, number in zip(numbered, numbers(fronts, reserved), strict=True):
        row = doors[index]
        doors[index] = (*row[:5], number + " " + row[7], number, *row[7:])
    put(db, "lots", lots)
    put(db, "structures", structures)
    put(
        db,
        "lanes",
        [
            (g, identity("R-A2", key, i + 1), key, k, n)
            for i, (g, k, n) in enumerate(lanes)
        ],
    )
    put(db, "doors", doors)
    put(db, "gates", gates)
    return len(doors)


def missing_links(lanes, roads):
    """Choose one walk origin per group of lanes cut off by buildings or parks."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components

    if not lanes or not roads:
        return []
    i, j = s.STRtree(lanes).query(lanes, predicate="dwithin", distance=0.001)
    graph = csr_matrix((np.ones(len(i)), (i, j)), shape=(len(lanes),) * 2)
    _, groups = connected_components(graph, directed=False)
    tree = s.STRtree(roads)
    (a, b), length = tree.query_nearest(lanes, return_distance=True, all_matches=False)
    best = {}
    for pos in np.argsort(length, kind="stable"):
        k = groups[a[pos]]
        best.setdefault(k, pos)
    origins = []
    for pos in best.values():
        if length[pos] < 0.001:
            continue
        line = lanes[a[pos]]
        gate = s.get_point(s.shortest_line(line, roads[b[pos]]), 0)
        origins.append((gate, gate))
    return origins


def walk(db, atlas, key, structures):
    gates = {r["door_id"]: geom(r["geom"]) for r in rows(db, "gates", key)}
    doors = list(rows(db, "doors", key))
    starts = [(geom(r["geom"]), gates[r["id"]]) for r in doors]
    bounds = s.box(*s.total_bounds(list(gates.values())))
    # Give homes on opposite banks a wider search for a public route on
    # their own side. A mesh still may not reach one without crossing water.
    banked = bool(atlas.streams.within(bounds))
    box = bounds.buffer(1050 if banked else 480)
    land = atlas.land.intersection(box)
    walls = dict(structures.within(box))
    buildings = [walls[r["building_id"]] for r in doors]
    addressed = {r["building_id"] for r in doors}
    buildings.extend(g for bid, g in walls.items() if bid not in addressed)
    edges = {
        p["id"]: g
        for p, g in atlas.edges.within(box)
        if p["kind"] not in ("ferry", "approach")
        and p["class"] not in ("causeway", "ferry")
        and p["dry_walk_min"] is not None
        and p["name"] != "Edor visiting office path"
    }
    barriers = [
        g.intersection(box)
        for _, g in atlas.streams.within(box) + atlas.lakes.within(box)
    ]
    lanes = [
        geom(r["geom"])
        for r in rows(db, "lanes", key)
        if r["kind"] not in ("jetty", "terrace")
    ]
    entries = list(edges.items())
    if key == "ST-0516":
        # Route up to the square, not to an invisible regional line through
        # the hall. Preserve chainage on the complete original public edge.
        square = s.Polygon(atlas.square)
        entries = [
            (ref, g)
            for ref, line in entries
            for g in parts(line.difference(square), "LineString")
        ]
    origins = missing_links(lanes, [g for _, g in entries])
    routes = address_paths.route(
        starts,
        buildings,
        entries,
        land,
        barriers,
        lanes,
        junctions=origins,
        margin=20 if banked else 6,
    )
    paths = routes[: len(starts)]
    joins = routes[len(starts) :]
    walks = []
    good = [item[1] for item in paths if item]
    # Maximum raster grade sampled every 25 m over each walk.
    pts, idx = s.get_coordinates(s.segmentize(good, 25), return_index=True)
    sl = np.tan(np.radians(atlas.slope.at(pts[:, 0], pts[:, 1]))) * 100
    grades = np.maximum.reduceat(sl, np.flatnonzero(np.diff(idx, prepend=-1)))
    for r, item in zip(doors, paths, strict=True):
        if item is None:
            continue
        edge, g = item
        frac = edges[edge].project(s.get_point(g, -1), normalized=True)
        walks.append(
            (
                g,
                "W" + r["id"][1:],
                key,
                r["id"],
                edge,
                frac,
                round(g.length, 3),
                rounded(grades[len(walks)]),
            )
        )
    put(db, "walks", walks)
    # The source supplies wording for these local approaches but no surveyed
    # centre lines. Map the portion outside the gate without renaming net_edges.
    spurs = [
        (item[1], identity("J-A2", key, i + 1), key, "link", "")
        for i, item in enumerate(joins)
        if item
    ]
    for r, item in zip(doors, paths, strict=True):
        if r["basis"] == "generated" or r["street"] == "Market Square" or not item:
            continue
        path = item[1]
        if len(path.coords) > 2:
            line = s.LineString(path.coords[1:])
            spurs.append(
                (
                    line,
                    "A" + r["id"][1:],
                    key,
                    "path"
                    if key == "ST-0739"
                    or len(
                        structures.tree.query(line, predicate="dwithin", distance=2.3)
                    )
                    else "lane",
                    r["street"],
                )
            )
    put(db, "lanes", spurs)
    return len(doors) - len(walks)


def build(directory, pilot=False):
    gdal.UseExceptions()
    ogr.UseExceptions()
    t = time.monotonic()
    source = sqlite3.connect(f"file:{SOURCE}?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    atlas = Atlas(source)
    directory.mkdir(exist_ok=True, parents=True)
    db = package(directory / "addresses.gpkg")
    places = [
        (p, pt)
        for p, pt in projected(source, "places")
        if not pilot or p["place_id"] in PILOTS
    ]
    for i, (p, centre) in enumerate(places):
        n = build_place(db, atlas, p, centre)
        if i % 50 == 0 or p["place_id"] in PILOTS:
            print(round(time.monotonic() - t, 1), p["name"], n, "doors", flush=True)
    db.commit()
    structures = Layer((r["id"], geom(r["geom"])) for r in rows(db, "structures"))
    for i, (p, centre) in enumerate(places):
        missing = walk(db, atlas, p["place_id"], structures)
        if i % 50 == 0 or missing or p["place_id"] in PILOTS:
            print(
                round(time.monotonic() - t, 1),
                p["name"],
                missing,
                "unresolved",
                flush=True,
            )
    db.commit()
    db.execute(
        "create table edition(fid INTEGER PRIMARY KEY, version TEXT, parent TEXT, sha256 TEXT, effective_on DATE, description TEXT)"
    )
    db.execute(
        "insert into edition values(NULL,?,?,?,'2026-01-01',?)",
        (
            VERSION,
            "2026.7",
            hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            "Fictional area and occupancy model. Do not combine counts with residential_points or infer tenure.",
        ),
    )
    for name in ["edition", *address_register.populate(db, source)]:
        db.execute(
            "insert into gpkg_contents(table_name,data_type,identifier) values(?,'attributes',?)",
            (name, name),
        )
    db.execute("update gpkg_contents set last_change='2026-01-01T00:00:00.000Z'")
    db.commit()
    print("Database built", round(time.monotonic() - t, 1), flush=True)
    db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    build(args.directory, args.pilot)
