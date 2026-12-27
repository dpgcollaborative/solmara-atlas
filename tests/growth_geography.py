"""Audit a growth GeoPackage against the sealed address and national editions."""

import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

import numpy as np
from pyproj import Transformer
import shapely as s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from address_build import geom  # noqa: E402

PILOTS = {"ST-0012", "ST-0516", "ST-0649", "ST-0739", "ST-0904", "ST-0907"}
FIELD = ROOT / "data/field"
INPUTS = {
    "2026.8": FIELD / "solmara.gpkg",
    "2026.8-A3": FIELD / "addresses/addresses.gpkg",
    "2026.8-H2": FIELD / "addresses/housing.gpkg",
}
MM = 0.001
PROJECT = Transformer.from_crs(4326, 32744, always_xy=True)
LAYERS = {
    "lots": ("Polygon", None),
    "structures": ("Polygon", "parcel_id"),
    "doors": ("Point", "building_id"),
    "gates": ("Point", "door_id"),
    "walks": ("LineString", "door_id"),
    "lanes": ("LineString", None),
    "axes": ("LineString", None),
}


def attach(db, national):
    sources = (
        {
            "addr": INPUTS["2026.8-A3"],
            "nation": INPUTS["2026.8"],
            "housing": INPUTS["2026.8-H2"],
            "terrain": FIELD / "terraces/terraces.gpkg",
        }
        if national
        else {
            "addr": ROOT / "data/addresses/addresses.gpkg",
            "nation": ROOT / "data/current/solmara.gpkg",
        }
    )
    for alias, file in sources.items():
        db.execute(f"ATTACH DATABASE ? AS {alias}", (file.as_uri() + "?mode=ro",))
    db.execute("PRAGMA query_only=ON")


def places(db, partial, national):
    keys = {r[0] for r in db.execute("SELECT DISTINCT place_id FROM main.structures")}
    expected = PILOTS
    if national:
        expected = {r[0] for r in db.execute("SELECT id FROM addr.localities")}
        assert len(expected) == 415
    assert keys and keys <= expected and (partial or keys == expected), (
        "unexpected or missing places",
        keys - expected,
        expected - keys,
    )
    version = "2026.8-A3" if national else "2026.7-A2"
    assert db.execute("SELECT version FROM addr.edition").fetchall() == [(version,)]
    return keys


def project(blob):
    return s.transform(geom(blob), PROJECT.transform, interleaved=False)


def verify(mask, ids, problem):
    bad = np.flatnonzero(~np.asarray(mask, dtype=bool))
    if len(bad):
        raise AssertionError(f"{problem} ({len(bad):,}), first ID {ids[bad[0]]}")


def population(db, keys):
    # One household has two historical records. Count only its current unit.
    totals = db.execute("""
        WITH active AS (
            SELECT d.place_id, o.household_id, o.residents
            FROM main.doors d JOIN addr.address_units u ON u.door_id=d.id
            JOIN addr.occupancy o ON o.unit_id=u.id WHERE o.valid_to IS NULL
        )
        SELECT a.place_id, count(*), count(DISTINCT a.household_id), sum(a.residents),
               l.households, l.residents, p.households, p.residents
        FROM active a JOIN addr.localities l ON l.id=a.place_id
        JOIN nation.places p ON p.place_id=l.id AND p.commune_code=l.commune_code
            AND p.district_code=l.district_code AND p.province_code=l.province_code
        GROUP BY a.place_id
    """).fetchall()
    assert {row[0] for row in totals} == keys, "Missing population or place join"
    for key, n, unique, people, h, r, nh, nr in totals:
        assert n == unique == h == nh and people == r == nr, (key, "population")
    return sum(row[1] for row in totals), sum(row[3] for row in totals)


def load(db, keys, layer, allow_empty=False):
    kind, parent = LAYERS[layer]
    meta = db.execute(
        "SELECT srs_id, geometry_type_name FROM main.gpkg_geometry_columns "
        "WHERE table_name=? AND column_name='geom'",
        (layer,),
    ).fetchone()
    assert meta == (32744, kind.upper()), (layer, meta)
    fields = "id,place_id" + (f",{parent}" if parent else "")
    rows = db.execute(f"SELECT {fields},geom FROM main.{layer} ORDER BY id").fetchall()
    ids = np.array([row[0] for row in rows])
    assert all(ids) and len(ids) == len(set(ids)), (layer, "missing or duplicate ID")
    present = {r[1] for r in rows}
    assert present <= keys and (allow_empty or present == keys), (layer, "place set")
    if parent or layer == "lots":
        args = ",".join("?" for _ in keys)
        expected = set(
            db.execute(
                f"SELECT {fields} FROM addr.{layer} WHERE place_id IN ({args})",
                tuple(keys),
            )
        )
        difference = expected.symmetric_difference(r[:-1] for r in rows)
        assert not difference, (
            layer,
            "ID or parent mismatch",
            next(iter(difference)),
        )
        del expected
    verify(
        [
            r[-1]
            and r[-1][:2] == b"GP"
            and int.from_bytes(r[-1][4:8], "little" if r[-1][3] & 1 else "big") == 32744
            for r in rows
        ],
        ids,
        f"invalid {layer} GeoPackage header or CRS",
    )
    shapes = np.array([geom(row[-1]) for row in rows], dtype=object)
    verify(
        s.is_valid(shapes)
        & ~s.is_empty(shapes)
        & (s.get_type_id(shapes) == s.GeometryType[kind.upper()]),
        ids,
        f"invalid {layer}",
    )
    return ids, shapes


def public_edges(db):
    # The field edition includes the street around MK-001. The two private
    # door approaches inside the square are not through routes.
    return {
        key: project(blob)
        for key, blob in db.execute("""
        SELECT id,geom FROM nation.net_edges WHERE kind NOT IN ('ferry','approach')
        AND class NOT IN ('causeway','ferry') AND dry_walk_min IS NOT NULL
        AND name IS NOT 'Edor visiting office path'
    """)
    }


def protected(db):
    assert db.execute(
        "SELECT count(DISTINCT building_id) FROM terrain.terraces"
    ).fetchone() == (26,)
    changed = db.execute("""
        WITH pinned AS (
            SELECT context_door_id AS id FROM addr.address_cases
            UNION SELECT target_door_id FROM addr.address_cases
            UNION SELECT door_id FROM addr.address_aliases
            UNION SELECT door_id FROM terrain.terraces
            UNION SELECT id FROM addr.doors WHERE basis!='generated' OR site_id IS NOT NULL
            UNION SELECT 'D-0516-134805'
        )
        SELECT d.id FROM pinned p JOIN addr.doors d ON d.id=p.id
        JOIN main.structures b ON b.id=d.building_id
        JOIN main.lots l ON l.id=b.parcel_id JOIN addr.lots a ON a.id=l.id
        JOIN addr.gates g ON g.door_id=d.id JOIN main.gates t ON t.id=g.id
        WHERE b.locked IS NOT 1 OR a.geom IS NOT l.geom OR g.geom IS NOT t.geom
        LIMIT 1
    """).fetchone()
    assert not changed, ("unprotected register or terrace site", changed)
    changed = db.execute("""
        SELECT w.id FROM main.walks w JOIN addr.walks a ON a.id=w.id
        WHERE w.door_id IN ('D-0516-10571','D-0516-10584','D-0516-134805',
                            'D-0516-10948','D-0516-10948X')
        AND (w.geom IS NOT a.geom OR w.edge_id IS NOT a.edge_id)
        LIMIT 1
    """).fetchone()
    assert not changed, ("changed Orchard, Jade or market walk", changed)


def check(db, partial, national=False):
    fields = {r[1] for r in db.execute("PRAGMA main.table_info(structures)")}
    assert {"locked", "first_year"} <= fields, (
        "Expected growth structures with locked and first_year"
    )
    assert {"first_year", "kind"} <= {
        r[1] for r in db.execute("PRAGMA main.table_info(lanes)")
    }
    keys = places(db, partial, national)
    for level, count in enumerate([4, 12, 66], 1):
        assert db.execute(f"SELECT count(*) FROM nation.adm{level}").fetchone() == (
            count,
        )
    homes, residents = population(db, keys)
    lots, pads = load(db, keys, "lots")
    buildings, roofs = load(db, keys, "structures")
    doors, entries = load(db, keys, "doors")
    gates, points = load(db, keys, "gates")
    walks, paths = load(db, keys, "walks")
    lanes, roads = load(db, keys, "lanes", allow_empty=national)
    if national:
        protected(db)

    communes = {
        code: project(blob)
        for code, blob in db.execute("SELECT adm3_pcode,geom FROM nation.adm3")
    }
    s.prepare(list(communes.values()))
    boundaries = [
        communes[code]
        for (code,) in db.execute(
            "SELECT p.commune_code FROM main.lots l JOIN nation.places p "
            "ON p.place_id=l.place_id ORDER BY l.id"
        )
    ]
    verify(s.covers(boundaries, pads), lots, "outside commune")
    i, j = s.STRtree(pads).query(pads)
    a, b = i[i < j], j[i < j]
    verify(~s.relate_pattern(pads[a], pads[b], "T********"), lots[a], "lot overlap")
    i, j = s.STRtree(roofs).query(roofs, predicate="intersects")
    verify(i == j, buildings[i], "roofs touch or overlap")

    def parents(layer, field, target):
        # load() proved every immutable register link and sorted the target IDs.
        return np.searchsorted(
            target,
            [r[0] for r in db.execute(f"SELECT {field} FROM main.{layer} ORDER BY id")],
        )

    parcel = parents("structures", "parcel_id", lots)
    building = parents("doors", "building_id", buildings)
    gate_door = parents("gates", "door_id", doors)
    walk_door = parents("walks", "door_id", doors)
    assert np.array_equal(np.sort(gate_door), np.arange(len(doors)))
    assert np.array_equal(np.sort(walk_door), np.arange(len(doors)))
    verify(s.covers(pads[parcel], roofs), buildings, "roof outside lot")
    verify(
        s.distance(entries, s.boundary(roofs[building])) <= MM, doors, "door off wall"
    )
    verify(
        s.distance(points, s.boundary(pads[parcel[building[gate_door]]])) <= MM,
        gates,
        "gate off lot boundary",
    )

    assert not db.execute(
        "SELECT id FROM main.structures WHERE locked IS NULL OR locked NOT IN (0,1)"
    ).fetchone()
    for layer, ids, shapes in (
        ("structures", buildings, roofs),
        ("doors", doors, entries),
    ):
        locked = (
            "g.locked=1"
            if layer == "structures"
            else "g.building_id IN (select id from main.structures where locked=1)"
        )
        originals = db.execute(
            f"SELECT a.id,a.geom FROM main.{layer} g JOIN addr.{layer} a ON a.id=g.id "
            f"WHERE {locked}"
        ).fetchall()
        fixed = [row[0] for row in originals]
        verify(
            s.equals_exact(
                shapes[np.searchsorted(ids, fixed)], [geom(r[1]) for r in originals], 0
            ),
            fixed,
            f"moved {layer}",
        )

    edges = public_edges(db)
    verify(
        s.get_num_points(paths) >= 3, walks, "walk needs door, gate and regional edge"
    )
    ends = [
        edges[key]
        for (key,) in db.execute("SELECT edge_id FROM main.walks ORDER BY id")
    ]
    verify(
        s.distance(s.get_point(paths, 0), entries[walk_door]) <= MM, walks, "walk start"
    )
    verify(
        s.distance(s.get_point(paths, 1), points[np.argsort(gate_door)[walk_door]])
        <= MM,
        walks,
        "missed gate",
    )
    verify(s.distance(s.get_point(paths, -1), ends) <= MM, walks, "missed public edge")
    measured = [
        r[0] for r in db.execute("SELECT distance_m FROM main.walks ORDER BY id")
    ]
    verify(np.abs(s.length(paths) - measured) <= MM, walks, "wrong walk length")
    # Use one index for the entire package, including neighbours across settlement lines.
    gardens = s.STRtree(s.buffer(pads, -MM))
    own = parcel[building[walk_door]]
    for start in range(0, len(paths), 8192):
        batch = paths[start : start + 8192]
        i, j = gardens.query(batch, predicate="intersects")
        bad = np.flatnonzero(own[start + i] != j)
        if len(bad):
            k = bad[0]
            raise AssertionError(
                f"{walks[start + i[k]]} enters another yard {lots[j[k]]}"
            )
        # Only the first door-to-gate segment may enter the walker's own yard.
        xy, index = s.get_coordinates(batch, return_index=True)
        keep = np.diff(index, prepend=-1) == 0
        onward = s.linestrings(xy[keep], indices=index[keep])
        gardens_here = gardens.geometries[own[start : start + len(batch)]]
        verify(
            ~s.intersects(gardens_here, onward),
            walks[start:],
            "walk re-enters its own yard",
        )
    i, j = gardens.query(roads, predicate="intersects")
    assert not len(i), (len(i), lanes[i[:4]], lots[j[:4]])
    del gardens
    interiors = s.STRtree(s.buffer(roofs, -MM))
    for ids, lines in ((walks, paths), (lanes, roads)):
        i, j = interiors.query(lines, predicate="intersects")
        if len(i):
            raise AssertionError(
                f"{len(i)} building crossings, first {ids[i[0]]} through {buildings[j[0]]}"
            )
    print(
        f"Places checked {len(keys)}, {homes:,} households, {residents:,} residents, "
        f"{len(lots):,} lots, {len(roofs):,} roofs, {len(paths):,} walks, {len(roads):,} lanes"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument(
        "--national", action="store_true", help="use 2026.8 field inputs"
    )
    parser.add_argument(
        "--partial", action="store_true", help="allow a nonempty subset of places"
    )
    args = parser.parse_args()
    with closing(
        sqlite3.connect(args.package.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        attach(db, args.national)
        check(db, args.partial, args.national)
