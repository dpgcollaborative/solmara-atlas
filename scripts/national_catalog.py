"""Identify, compare and verify releases of Solmara's national model.

The verify and diff commands require only Python's standard library. Run
'verify DIRECTORY' on an extracted delivery before mixing its layers.
"""

import argparse
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHYSICAL = ROOT / "data/geography"
RELEASE = "2026.6"
DATE = "2026-01-01"
KEYS = {
    **{f"adm{i}": "admin_code" for i in range(4)},
    "places": "place_id",
    "islands": "name",
    "communities": "settlementId",
    "farm_plots": "area_id",
    "services": "id",
    "masts": "site_id",
    "summits": "peak_id",
    "water_nodes": "node_id",
    "water_reaches": "reach_id",
    "rivers": "source_id",
    "basin_outlets": "basin_id",
    "lakes": "lake_id",
    "street_crossings": "crossing_id",
    "crossings": "crossing_id",
    "contours": "ID",
    "transport_nodes": "node_id",
    "transport_edges": "edge_id",
}
# The target is always a registered business key. '?' allows an absent reference.
LINKS = {
    **{f"adm{i}.parent_code": f"adm{i - 1}" for i in range(1, 4)},
    **{f"adm{i}.seat_id": "places" for i in range(1, 4)},
    "places.commune_code": "adm3",
    "places.district_code": "adm2",
    "places.province_code": "adm1",
    "places.basin_id": "basin_outlets",
    "farm_plots.district_code": "adm2",
    "communities.settlementId": "places",
    "communities.districtCode": "adm2",
    "services.settlementId": "places",
    "services.districtCode": "adm2",
    "services.link": "services?",
    "water_nodes.basin_id": "basin_outlets",
    "water_nodes.lake_id": "lakes?",
    "water_reaches.basin_id": "basin_outlets",
    "water_reaches.from_id": "water_nodes",
    "water_reaches.to_id": "water_nodes",
    "water_reaches.river_id": "rivers?",
    "water_reaches.lake_id": "lakes?",
    "lakes.outlet_id": "water_nodes",
    "lakes.basin_id": "basin_outlets",
    "rivers.basin_id": "basin_outlets",
    "rivers.from_id": "water_nodes",
    "rivers.to_id": "water_nodes",
    "crossings.node_id": "transport_nodes",
    "crossings.reach_id": "water_reaches?",
    "street_crossings.reach_id": "water_reaches",
    "transport_nodes.settlement_id": "places?",
    "transport_edges.from_node": "transport_nodes",
    "transport_edges.to_node": "transport_nodes",
    "walk_access.origin_id": "residential_points",
    "walk_access.place_id": "places",
    "walk_access.hospital": "services?",
    "walk_access.edge_id": "net_edges?",
    "walk_access.via_node": "net_nodes?",
    "walk_paths.id": "walk_access",
    "walk_paths.origin_id": "residential_points",
    "hospital_candidates.id": "places",
    "hospital_candidates.district_code": "adm2",
    "planning_access.place_id": "places",
    "planning_access.destination": "net_stops?",
    "net_edges.from_node": "net_nodes",
    "net_edges.to_node": "net_nodes",
    "net_stops.node_id": "net_nodes",
    "net_crossings.node_id": "net_nodes",
    "residential_points.place_id": "places",
    "residential_points.commune_code": "adm3",
    "residential_points.district_code": "adm2",
    "availability.id": "places",
    "facility_supply.id": "services",
    "net_edges.source_edge": "transport_edges?",
    "net_crossings.reach_id": "water_reaches?",
    "buildings.place_id": "places",
    "buildings.parcel_id": "parcels",
    "parcels.district_code": "adm2",
    "parcels.place_id": "places?",
    "addresses.building_id": "buildings",
    "addresses.place_id": "places",
    "addresses.site_id": "services?",
    "market_perimeter.site_id": "services",
    "market_perimeter.place_id": "places",
    "residential_points.address_id": "addresses",
    "household_links.origin_id": "residential_points",
    "household_links.address_id": "addresses",
    "household_links.place_id": "places",
    "premises_links.address_id": "addresses",
    "premises_links.place_id": "places",
    "premises_links.site_id": "services?",
    "availability.exchange": "places?",
    "availability.sole_mast": "masts?",
    "availability.power_source": "places?",
    "availability.water_source": "places?",
    "tower_supply.id": "masts",
    "tower_supply.place_id": "places",
    "facility_supply.place_id": "places",
    "utility_links.edge_id": "net_edges",
    "utility_sites.place_id": "places",
    "utility_routes.link_id": "utility_links",
    "utility_routes.place_id": "places",
    "utility_routes.from_node": "net_nodes",
    "utility_routes.to_node": "net_nodes",
    "hospital_access.id": "places",
    **{
        f"hospital_access.{run}_site": "services?"
        for run in (
            "dry_walk",
            "rainy_walk",
            "dry_mixed",
            "rainy_mixed",
            "pyr_suspended",
            "nor_suspended",
            "bridge_closed",
        )
    },
    "service_access.district_code": "adm2",
    "district_supply.district_code": "adm2",
    "utility_sites.operator": "institutions",
    "tower_supply.operator": "institutions",
    "services.operator": "institutions",
    "basin_crosswalk.basin_id": "basin_outlets?",
    "service_access.place_id": "places",
    "service_access.service_id": "services?",
}
# These datasets already describe the same reference date. A new model
# release is a new revision, not a fictional census or observation date.
INPUTS = [
    "geography/solmara.gpkg",
    "geography/catalog.json",
    "geography/elevation.tif",
    "geography/flow_direction.tif",
    "geography/landcover.tif",
    "geography/mobile.tif",
    "administrative/solmara-gazetteer.csv",
    "context/facilities.csv",
    "country/map.json",
    "country/network.json",
    "country/streets.geojson",
    "country/services.csv",
    "country/locations.csv",
    "country/households.csv",
    "country/people.csv",
    "country/roofs.geojson",
    "country/blocks.geojson",
    "country/built-up.geojson",
    "country/farmland.geojson",
    "country/premises.csv",
    "country/districts.csv",
    "country/institutions.csv",
    "country/indicators.json",
    "source/travel.json",
    "source/river-names.json",
]


def read(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )


def qi(value):
    return '"' + value.replace('"', '""') + '"'


def tables(db):
    return {
        name
        for (name,) in db.execute(
            "SELECT table_name FROM gpkg_contents WHERE data_type IN ('attributes','features') AND table_name NOT GLOB 'model_*' ORDER BY table_name"
        )
    }


def index(path):
    with closing(sqlite3.connect(path)) as db, db:
        for table in sorted(tables(db)):
            key = KEYS.get(table, "id")
            cols = {r[1] for r in db.execute(f"PRAGMA table_info({qi(table)})")}
            if key not in cols:
                raise ValueError(f"{table} has no {key} column")
            q, k = qi(table), qi(key)
            if db.execute(
                f"SELECT count(*) FROM {q} WHERE {k} IS NULL OR trim({k})=''"
            ).fetchone()[0]:
                raise ValueError(f"Missing identifier for {table}.{key}")
            db.execute(
                f"CREATE UNIQUE INDEX IF NOT EXISTS {qi('key_' + table)} ON {q}({k})"
            )
            for action, op in (("insert", "INSERT"), ("update", "UPDATE OF " + k)):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS {qi("key_" + table + "_" + action)}
                  BEFORE {op} ON {q} WHEN NEW.{k} IS NULL OR trim(NEW.{k})=''
                  BEGIN SELECT RAISE(ABORT, 'Missing feature key'); END""")


def validate_links(path, links):
    with closing(read(path)) as db:
        names = tables(db)
        for field, target in links.items():
            source, key = field.split(".")
            if source not in names:
                continue
            table = target.rstrip("?")
            target_key = KEYS.get(table, "id")
            if table not in names:
                raise ValueError(f"Absent layer {table} referenced by {field}")
            a, b = "a." + qi(key), "b." + qi(target_key)
            required = f"AND NULLIF({a},'') IS NOT NULL" if target.endswith("?") else ""
            bad = db.execute(f"""SELECT {a} FROM {qi(source)} a LEFT JOIN {qi(table)} b
                                  ON {a}={b} WHERE {b} IS NULL {required} LIMIT 1""").fetchone()
            if bad is not None:
                raise ValueError(
                    f"Unresolved {field}={bad[0]!r}, expected {table}.{target_key}"
                )


def start(folder):
    folder.mkdir(exist_ok=True, parents=True)
    file = folder / "national.gpkg"
    if file.exists():
        raise FileExistsError(file)
    shutil.copyfile(PHYSICAL / "solmara.gpkg", file)
    index(file)
    validate_links(file, {k: v for k, v in LINKS.items() if v.rstrip("?") in KEYS})


def rows(db, table):
    """Fingerprint actual content independently of SQLite packing and feature order."""
    key = KEYS.get(table, "id")
    fields = [
        r[1]
        for r in db.execute(f"PRAGMA table_info({qi(table)})")
        if not r[5] or r[1] == key
    ]
    i = fields.index(key)
    query = f"SELECT {','.join(map(qi, fields))} FROM {qi(table)} ORDER BY {qi(key)}"
    for row in db.execute(query):
        buf = json.dumps(
            row,
            ensure_ascii=False,
            allow_nan=False,
            default=bytes.hex,
            separators=(",", ":"),
        )
        yield str(row[i]), hashlib.sha256(buf.encode()).hexdigest()


def changes(before, after):
    """Report inserted, changed and retired keys without copying any feature attributes."""
    result = {}
    with closing(read(before)) as a, closing(read(after)) as b:
        first, second = tables(a), tables(b)
        for table in sorted(first | second):
            x = dict(rows(a, table)) if table in first else {}
            y = dict(rows(b, table)) if table in second else {}
            changed = [key for key in x.keys() & y.keys() if x[key] != y[key]]
            if changed or x.keys() != y.keys():
                result[table] = dict(
                    inserted=sorted(y.keys() - x.keys()),
                    retired=sorted(x.keys() - y.keys()),
                    changed=sorted(changed),
                )
    return result


def describe(path):
    result = {}
    with closing(read(path)) as db:
        for name in sorted(tables(db)):
            desc, crs, geom = db.execute(
                """SELECT description, c.srs_id, g.geometry_type_name
              FROM gpkg_contents c LEFT JOIN gpkg_geometry_columns g USING (table_name)
              WHERE table_name=?""",
                (name,),
            ).fetchone()
            features = list(rows(db, name))
            digest = hashlib.sha256(
                "".join(h for _, h in features).encode()
            ).hexdigest()
            result[name] = dict(
                key=KEYS.get(name, "id"),
                count=len(features),
                description=desc,
                geometry=geom,
                crs=f"EPSG:{crs}" if crs else None,
                sha256=digest,
            )
    return result


def validate_sources(root, inputs):
    for name, expected in inputs.items():
        path = root / name
        if not path.is_file() or sha(path) != expected:
            raise ValueError(f"Source has changed since this snapshot: {name}")


def seal(folder, files):
    paths = sorted({Path(f).relative_to(folder) for f in files})
    if not paths:
        raise ValueError("Empty delivery")
    text = "".join(f"{sha(folder / f)}  {f.as_posix()}\n" for f in paths)
    (folder / "SHA256SUMS").write_text(text, encoding="utf8")


def check_files(folder):
    checked = set()
    for line in (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, raw = line.split("  ", 1)
        path = (folder / raw).resolve()
        if (
            path in checked
            or not path.is_relative_to(folder.resolve())
            or not path.is_file()
            or sha(path) != digest
        ):
            raise ValueError(f"Invalid, missing or changed file: {raw}")
        checked.add(path)
    if not checked:
        raise ValueError("Empty manifest")
    return checked


def verify(folder):
    checked = check_files(folder)
    required = [
        "catalog.json",
        "national.gpkg",
        "Solmara.qgz",
        "analysis.json",
        "Access.html",
        "Relief.html",
        "planning.json",
        "planning.geojson",
        "walk.csv",
        "walk.json",
        "terrain.json",
        "homes.json",
        "transport.json",
        "basin_crosswalk.csv",
    ]
    for key in required:
        if (folder / key).resolve() not in checked:
            raise ValueError(f"Unsealed resource: {key}")
    catalog = json.loads((folder / "catalog.json").read_text())
    for key in catalog["grids"]:
        if (folder / key).resolve() not in checked:
            raise ValueError(f"Unsealed resource: {key}")
    package = folder / "national.gpkg"
    with closing(read(package)) as db:
        versions = [
            r[0] for r in db.execute("SELECT id FROM model_releases ORDER BY fid")
        ]
        if not versions or versions[-1] != catalog["release"]:
            raise ValueError("Mixed geography releases")
        if tables(db) != set(catalog["layers"]):
            raise ValueError("Incomplete database")
        if db.execute(
            "SELECT count(*) FROM model_layers WHERE source NOT IN (SELECT id FROM model_inputs)"
        ).fetchone()[0]:
            raise ValueError("Unregistered source")
    validate_links(package, catalog["joins"])
    return len(checked)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("verify").add_argument("directory", type=Path)
    diff = subs.add_parser("diff")
    diff.add_argument("old", type=Path)
    diff.add_argument("new", type=Path)
    args = parser.parse_args()
    if args.command == "verify":
        print(f"Verified {verify(args.directory)} files.")
    else:
        print(json.dumps(changes(args.old, args.new), indent=2))
