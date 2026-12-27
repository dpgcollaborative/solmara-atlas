"""Generate a read-only companion to the A2 address register, keeping IDs and geometry."""

import argparse
import csv
from hashlib import blake2b, file_digest
from pathlib import Path
import sqlite3

from osgeo import gdal, ogr

from address_build import Atlas, SOURCE, geom, package, put, rows
from address_sites import sites

VERSION = "2026.7-H1"
# Authored building-level assumptions. Cumulative cutoffs for flat concrete,
# leaf roofs, tiles, then sheet metal. The counters are not household weights.
MIX = {
    "city": (0.72, 0, 0.03, 0.80),
    "port": (0.57, 0, 0.04, 0.69),
    "town": (0.40, 0.006, 0.09, 0.63),
    "extension": (0.12, 0.002, 0.025, 0.30),
    "suburb": (0.33, 0.008, 0.065, 0.51),
    "farm": (0.21, 0.045, 0.055, 0.32),
    "irrigated": (0.31, 0.017, 0.065, 0.47),
    "coastal": (0.26, 0.033, 0.03, 0.43),
    "island": (0.14, 0.105, 0.018, 0.29),
    "highland": (0.042, 0.046, 0.026, 0.13),
}
# Last share sets the chance of masonry under a pitched roof. Painted metal
# sheets share colours within a region, with a different mix at each home.
COLOURS = {
    "concrete": ("#c7bca9", "#ccc5b4", "#b5b4ad", "#d8cebb"),
    "metal": (
        "#98abb3",
        "#819898",
        "#a7b0aa",
        "#a6acae",
        "#8497a6",
        "#b7bdb6",
        "#769a9a",
    ),
    "paint": (
        "#397e83",
        "#9d5346",
        "#4e819c",
        "#68876a",
        "#be7055",
        "#d1d2c4",
        "#426f70",
    ),
    "tile": ("#b0684d", "#c17f54", "#b15c43"),
    "thatch": ("#ba9459", "#a28355", "#c2a371"),
}
FIELDS = "setting kind roof form wall base finish detail built_year:i roof_year:i extension_year:i original_roof floors:i height_m:r"
GEO = {
    "homes": ("Polygon", "id place_id " + FIELDS),
    "waymarks": ("Point", "id place_id name previous"),
    "shelter_sites": ("Polygon", "id place_id"),
    "shelter_paths": ("LineString", "id place_id"),
    "shelter_pads": ("Polygon", "id place_id initial recovery"),
}
PHASES = [
    ("baseline", "01 Jan 2026", "2026-01-01", "2026-02-12"),
    ("initial", "12 Feb 2026", "2026-02-12", "2026-04-15"),
    ("recovery", "15 Apr 2026", "2026-04-15", "2026-10-01"),
    ("closed", "01 Oct 2026", "2026-10-01", None),
]


def setting(zone, sea, z):
    if zone == "coastal-fishing":
        if sea <= 2000 and z < 100:
            return "coastal"
        return "highland" if z >= 300 else "farm"
    return {
        "market-town": "town",
        "metropolitan": "city",
        "industrial-port": "port",
        "peri-urban": "suburb",
        "irrigated-farming": "irrigated",
        "rural-smallholder": "farm",
        "outer-island": "island",
        "remote-highland": "highland",
    }[zone]


def draws(key):
    return [v / 256 for v in blake2b(key.encode(), digest_size=20).digest()]


# Principal roof, ridge and facade in the authored Orchard Lane walk.
# Number 4 also has a flat rear section.
ORCHARD = {
    "B-0516-10584": ("metal", "gable", 5.7, "#95392e"),
    "B-0516-10571": ("tile", "gable", 5.5, "#b0684d"),
    "B-0516-134805": ("tile", "gable", 4.7, "#b15c43"),
}


def profile(key, where, use, n, year, wing, variation=0, flats=0):
    """No household, ownership, benefit, income or address evidence inputs."""
    u = draws(key)
    flat, leaf, tile, masonry = MIX[where]
    remote = where in ("island", "highland", "coastal", "farm", "irrigated")
    if n > 1 or use != "housing" or flats >= 4:
        leaf = 0
    if n >= 3:
        flat = 1
    else:
        flat = max(
            0.02,
            flat
            + variation
            + (0.15 if n == 2 else 0)
            + (0.05 if year >= 2000 else -0.02),
        )
    roof = (
        "concrete"
        if u[0] < flat
        else "thatch"
        if u[0] < flat + leaf
        else "tile"
        if u[0] < flat + leaf + tile
        else "metal"
    )
    if use == "market":
        roof = "tile"
    if use == "store":
        roof = "metal"
    if use == "housing":
        if n >= 3 or flats >= 4:
            kind = "apartments"
        elif where == "extension":
            kind = "courtyard house"
        else:
            kind = {
                "island": "island house",
                "coastal": "coastal house",
                "highland": "terrace house",
                "farm": "farmhouse",
                "irrigated": "farmhouse",
            }.get(where, "house")
    else:
        kind = {"mixed": "shop-house", "farm-base": "farmhouse"}.get(use, use)
    if roof == "concrete" or n >= 2 or use in ("office", "service", "market"):
        wall = "masonry"
    elif roof == "thatch":
        wall = "woven" if u[1] < 0.48 else "timber"
    elif use == "store":
        wall = "sheet" if u[1] < 0.68 else "timber"
    elif u[1] < masonry:
        wall = "masonry"
    else:
        wall = "timber" if u[2] < (0.87 if where == "highland" else 0.62) else "sheet"
    if (
        where in ("island", "coastal", "farm")
        and use == "housing"
        and n == 1
        and roof in ("metal", "thatch")
        and u[3] < (0.12 if where == "island" else 0.04)
    ):
        wall = "open"
    base = "slab"
    if where == "highland" and n <= 2:
        base = "stone"
    elif wall != "masonry" and u[4] < (0.66 if remote else 0.18):
        base = "piers"
    form = (
        "flat"
        if roof == "concrete"
        else "hip"
        if roof == "thatch" or u[5] < (0.24 if where == "highland" else 0.48)
        else "gable"
    )
    palette = COLOURS[
        "paint"
        if roof == "metal"
        and u[6] < (0.67 if where in ("highland", "island") else 0.33)
        else roof
    ]
    finish = palette[int(u[7] * len(palette))]
    detail = "plain"
    if roof == "thatch":
        detail = "woven"
    elif use in ("store", "market"):
        pass
    elif use == "mixed" and u[8] < 0.82:
        detail = "awning"
    elif roof == "concrete":
        detail = "tank" if u[8] < 0.29 else "solar" if u[8] < 0.46 else "plain"
    elif (
        roof == "metal"
        and year < 2018
        and u[9] < (0.24 if where == "extension" else 0.065)
    ):
        detail = "patched"
    elif wall == "open" or (use == "housing" and u[8] < (0.52 if remote else 0.22)):
        detail = "veranda"
    elif u[10] < 0.18:
        detail = "solar"
    elif u[10] < 0.45:
        detail = "vent"
    if key in ORCHARD:
        roof, form, _, finish = ORCHARD[key]
        wall, base, detail = "masonry", "slab", "veranda"
    # Retrospective fabric changes describe the current structure. The original
    # footprint is unavailable, so no earlier area or household count is implied.
    extension_year = None
    if wing and use in ("housing", "mixed") and year <= 2017 and u[11] < 0.64:
        extension_year = year + 4 + int(u[12] * (2022 - year))
    first = roof
    roof_year = year
    if (
        year < 2014
        and use not in ("market", "store")
        and u[13] < min(0.84, (2025 - year) / 58)
    ):
        roof_year = year + 10 + int(u[14] * (2016 - year))
        if (
            n == 1
            and roof == "metal"
            and remote
            and u[15] < 0.18
            and wall in ("timber", "open")
        ):
            first = "thatch"
        if n <= 2 and roof == "concrete" and u[15] < 0.34:
            first = "metal"
    height = (
        11.6
        if use == "market"
        else 2.8
        if use == "store"
        else round(
            n * 3.1
            + (0.5 if form == "flat" else 2.5 if roof == "thatch" else 1.65)
            + (0.75 if base == "piers" else 0.35 if base == "stone" else 0),
            1,
        )
    )
    if key in ORCHARD:
        height = ORCHARD[key][2]
    return dict(
        setting=where,
        kind=kind,
        roof=roof,
        form=form,
        wall=wall,
        base=base,
        finish=finish,
        detail=detail,
        built_year=year,
        roof_year=roof_year,
        extension_year=extension_year,
        original_roof=first,
        floors=n,
        height_m=height,
    )


def build_place(db, src, a, loc):
    key = loc["id"]
    pt = geom(loc["geom"])
    sea = pt.distance(a.coast)
    z = float(a.elevation.at(pt.x, pt.y))
    context = setting(loc["zone"], sea, z)
    drift = (draws(key)[0] - 0.5) * (0.22 if context == "island" else 0.09)
    pads = {r["id"]: r["neighbourhood"] for r in rows(src, "lots", key)}
    flats = dict(
        src.execute(
            """
        select d.building_id,count(*) from doors d join address_units u on u.door_id=d.id
        where d.place_id=? and u.label like 'Flat %' group by d.building_id
    """,
            (key,),
        )
    )
    features = []
    for b in rows(src, "structures", key):
        shape = geom(b["geom"])
        hood = pads[b["parcel_id"]]
        where = "extension" if hood == "Western extension" else context
        block = (draws(key + " " + hood)[1] - 0.5) * 0.11
        p = profile(
            b["id"],
            where,
            b["use"],
            b["floors"],
            b["built_year"],
            len(shape.exterior.coords) == 7,
            drift + block,
            flats.get(b["id"], 0),
        )
        features.append((shape, b["id"], key, *p.values()))
    put(db, "homes", features)
    landmarks = []
    changes = {}
    for r in rows(src, "landmarks", key):
        old = r["name"]
        name = old
        if loc["zone"] in ("coastal-fishing", "outer-island") and (
            sea > 2000 or z >= 100
        ):
            name = {
                "The boat shed": "The tool shed",
                "The net racks": "The drying racks",
            }.get(old, old)
        if old != name:
            changes[old.lower()] = name.lower()
        landmarks.append(
            (geom(r["geom"]), r["id"], key, name, old if old != name else None)
        )
    put(db, "waymarks", landmarks)
    if changes:
        for door in rows(src, "doors", key):
            old = door["label"]
            for before, after in changes.items():
                if door["basis"] == "generated" and old.endswith(" of " + before):
                    db.execute(
                        "insert into directions values(NULL,?,?,?,?)",
                        (door["id"], key, old.replace(before, after), old),
                    )


def build(folder):
    gdal.UseExceptions()
    ogr.UseExceptions()
    parent = folder / "addresses.gpkg"
    src = sqlite3.connect(parent.resolve().as_uri() + "?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    country = sqlite3.connect(SOURCE.resolve().as_uri() + "?mode=ro", uri=True)
    country.row_factory = sqlite3.Row
    version, signature = src.execute("select version,sha256 from edition").fetchone()
    with SOURCE.open("rb") as f:
        if version != "2026.7-A2" or file_digest(f, "sha256").hexdigest() != signature:
            raise ValueError("Housing needs A2 and its matching national atlas")
    a = Atlas(country)
    db = package(folder / "housing.gpkg", GEO, {})
    db.executescript("""
    create table housing_edition(fid INTEGER PRIMARY KEY, version TEXT, parent TEXT, sha256 TEXT);
    create table directions(fid INTEGER PRIMARY KEY,door_id TEXT UNIQUE,place_id TEXT,label TEXT,previous TEXT);
    create index directions_place on directions(place_id);
    create table phases(fid INTEGER PRIMARY KEY,phase TEXT UNIQUE,label TEXT,valid_from DATE,valid_to DATE);
    """)
    with parent.open("rb") as f:
        db.execute(
            "insert into housing_edition values(NULL,?,?,?)",
            (VERSION, version, file_digest(f, "sha256").hexdigest()),
        )
    db.executemany("insert into phases values(NULL,?,?,?,?)", PHASES)
    for name in ("housing_edition", "directions", "phases"):
        db.execute(
            "insert into gpkg_contents(table_name,data_type,identifier) values(?,'attributes',?)",
            (name, name),
        )
    for loc in rows(src, "localities"):
        build_place(db, src, a, loc)
    for site in sites(src, a):
        key = site["place_id"]
        put(db, "shelter_sites", [(site["outline"], "SITE-" + key, key)])
        put(db, "shelter_paths", [(site["path"], "PATH-" + key, key)])
        pads = []
        for i, (kind, ring) in enumerate(site["slots"]):
            recovery = (
                kind if kind in ("water", "wash") else "core" if i % 2 else "removed"
            )
            pads.append((ring, f"PAD-{key}-{i + 1:02d}", key, kind, recovery))
        put(db, "shelter_pads", pads)
    db.execute("update gpkg_contents set last_change='2026-01-01T00:00:00.000Z'")
    db.commit()
    with (folder / "housing.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        cols = "place_id,setting,kind,roof,form,wall,base"
        writer.writerow([*cols.split(","), "buildings"])
        writer.writerows(
            db.execute(
                f"select {cols},count(*) from homes group by {cols} order by {cols}"
            )
        )
    print(db.execute("select count(*) from homes").fetchone()[0], "building profiles")
    db.close()
    src.close()
    country.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    build(parser.parse_args().directory)
