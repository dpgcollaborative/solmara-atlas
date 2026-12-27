"""Audit G2 provenance, cohorts, exclusions and independent local networks."""

import argparse
from contextlib import closing
from hashlib import file_digest
from pathlib import Path
import sqlite3

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
import shapely as s

from growth_geography import (
    INPUTS,
    MM,
    PILOTS,
    ROOT,
    attach,
    geom,
    load,
    places,
    project,
    public_edges,
    verify,
)
from address_build import features

YEARS = (1949, 1979, 1999, 2014, 2026)
ORIGINAL = ROOT / "data/growth/growth.gpkg"


def none(db, sql):
    bad = db.execute(sql).fetchone()
    assert bad is None, (sql, bad)


def provenance(db):
    expected = {}
    for version, path in {**INPUTS, "2026.7-G1": ORIGINAL}.items():
        with path.open("rb") as stream:
            expected[version] = file_digest(stream, "sha256").hexdigest()
    actual = dict(db.execute("SELECT edition,sha256 FROM main.inputs"))
    assert actual == expected, ("mixed or missing growth inputs", actual, expected)
    for layer, edition, parent in (
        ("addr.edition", "2026.8-A3", "2026.8"),
        ("housing.housing_edition", "2026.8-H2", "2026.8-A3"),
    ):
        assert db.execute(f"SELECT version,parent,sha256 FROM {layer}").fetchall() == [
            (edition, parent, expected[parent])
        ], layer
    assert db.execute("PRAGMA main.integrity_check").fetchall() == [("ok",)]


def pilot_plans(db, keys):
    """Only the contextual axes and edge references can change at Marindi."""
    if not keys & PILOTS:
        return
    db.execute("ATTACH DATABASE ? AS g1", (ORIGINAL.as_uri() + "?mode=ro",))
    for layer in ("lots", "structures", "doors", "gates", "walks", "lanes"):
        none(
            db,
            f"""
            SELECT a.id FROM g1.{layer} a JOIN main.localities p ON p.id=a.place_id
            LEFT JOIN main.{layer} b ON a.id=b.id
            WHERE a.geom IS NOT b.geom OR a.place_id IS NOT b.place_id
        """,
        )


def totals(db, keys):
    places = db.execute("""
        SELECT l.id,l.households,l.residents,sum(d.households),sum(d.residents)
        FROM main.localities l JOIN main.doors d ON d.place_id=l.id
        JOIN addr.localities a ON l.id=a.id AND l.name=a.name
           AND l.commune=a.commune AND l.district=a.district AND l.zone=a.zone
           AND l.geom=a.geom
           AND l.households=a.households AND l.residents=a.residents
        WHERE l.foot IN (0,1) AND length(trim(l.style))>0 GROUP BY l.id
    """).fetchall()
    assert (
        len(places) == db.execute("SELECT count(*) FROM main.localities").fetchone()[0]
    )
    assert {r[0] for r in places} == keys, "Missing or inconsistent locality"
    for key, households, residents, assigned, people in places:
        assert (households, residents) == (assigned, people), (key, "door totals")
    none(
        db,
        """
        SELECT d.id FROM main.doors d LEFT JOIN addr.doors a ON a.id=d.id
        WHERE d.households IS NOT a.households OR d.residents IS NOT a.residents
           OR d.reference_label IS NOT a.label OR a.id IS NULL
    """,
    )
    counts = tuple(
        db.execute(f"SELECT count(*) FROM main.{layer}").fetchone()[0]
        for layer in ("lots", "structures", "doors", "gates", "walks")
    )
    totals = (sum(r[1] for r in places), sum(r[2] for r in places))
    if len(keys) == 415:
        assert totals == (313233, 1318200), totals
        assert counts == (252261, 276936, 252263, 252263, 252263), counts
    print(
        f"{len(keys)} places, {totals[0]:,} households, {totals[1]:,} residents, "
        f"{counts[0]:,} lots, {counts[1]:,} buildings, {counts[2]:,} doors"
    )


def chronology(db, keys):
    none(
        db,
        """
        SELECT l.id FROM main.lots l LEFT JOIN main.lots p ON p.id=l.parent_id
        WHERE l.first_year IS NULL OR l.first_year NOT BETWEEN 1910 AND 2026
           OR l.process IS NULL OR l.process NOT IN ('anchor','subdivision','court','frontage','backland')
           OR (l.process='court')!=(l.parent_id IS NOT NULL)
           OR (l.process='court' AND (p.id IS NULL OR p.place_id!=l.place_id OR p.first_year>=l.first_year))
           OR (l.process='subdivision' AND (l.place_id!='ST-0012' OR l.first_year<2007))
    """,
    )
    none(
        db,
        """
        SELECT b.id FROM main.structures b
        LEFT JOIN main.lots l ON l.id=b.parcel_id
        LEFT JOIN housing.homes h ON h.id=b.id
        LEFT JOIN addr.structures a ON a.id=b.id
        WHERE h.id IS NULL OR l.id IS NULL OR a.id IS NULL
           OR l.place_id IS NOT b.place_id OR h.place_id IS NOT b.place_id
           OR b.roof IS NOT h.roof OR b.floors IS NOT h.floors
           OR b.finish IS NOT h.finish OR b.[use] IS NOT a.[use]
           OR b.first_year IS NULL OR b.first_year>b.built_year OR b.built_year>2026
           OR (b.[use]!='store' AND (b.first_year!=l.first_year OR b.built_year IS NOT h.built_year))
           OR (b.[use]='store' AND (b.first_year IS NOT b.built_year
                                   OR b.built_year IS NOT max(l.first_year,h.built_year)))
    """,
    )
    none(
        db,
        """
        SELECT l.id FROM main.lanes l LEFT JOIN main.localities p ON p.id=l.place_id
        WHERE p.id IS NULL OR l.first_year IS NULL OR l.first_year NOT BETWEEN 1910 AND 2026
           OR l.kind IS NULL OR l.kind NOT IN ('jetty','lane','path','link','steps')
           OR (l.kind='lane')!=(l.upgrade_year IS NOT NULL)
           OR l.upgrade_year NOT BETWEEN l.first_year AND 2026
           OR (l.kind='lane' AND (p.foot=1 OR p.id IN ('ST-0904','ST-0739')))
           OR (l.place_id='ST-0012' AND l.name!='' AND l.first_year<2007)
           OR (l.kind='jetty' AND l.place_id!='ST-0739')
    """,
    )
    none(
        db,
        """
        SELECT b.id FROM main.structures b JOIN main.lots l ON l.id=b.parcel_id
        JOIN addr.doors d ON d.building_id=b.id
        WHERE b.locked=0 AND d.source_id IS NOT NULL AND l.process!='anchor'
          AND (d.basis!='generated' OR d.site_id IS NOT NULL OR d.households NOT BETWEEN 1 AND 2
               OR b.[use]!='housing')
    """,
    )
    if "ST-0012" in keys:
        assert db.execute(
            "SELECT count(*) FROM main.lots WHERE process='subdivision'"
        ).fetchone() == (4436,)
        assert db.execute("""
            SELECT count(*) FROM main.structures WHERE locked=0 AND id IN
            ('B-0012-05444','B-0012-05450','B-0012-05456','B-0012-05460')
        """).fetchone() == (4,)
    rows = db.execute("""
        SELECT place_id,first_year,count(*) FROM main.lots GROUP BY place_id,first_year
    """)
    counts = {key: np.zeros(len(YEARS), dtype=int) for key in keys}
    for key, year, n in rows:
        counts[key] += (np.asarray(YEARS) >= year) * n
    for key in PILOTS & keys:
        by_year = counts[key]
        assert by_year[0] and np.all(np.diff(by_year) > 0), (key, by_year)
    print(
        "Cumulative sites",
        dict(zip(YEARS, map(int, sum(counts.values())), strict=True)),
    )


def housing(db, keys):
    exceptions = []
    for k, i, g, h, floors in db.execute("""
        SELECT b.place_id,b.id,b.geom,d.households,b.floors-(b.[use]='mixed')
        FROM main.structures b JOIN main.doors d ON d.building_id=b.id
        WHERE d.households>0
    """):
        if geom(g).area * floors + 1e-5 < 48 * h:
            assert k == "ST-0516", ("new undersized home", i)
            exceptions.append(i)
    assert len(exceptions) == (103 if "ST-0516" in keys else 0)
    courts = db.execute("""
        SELECT l.id,l.geom,g.geom,p.geom FROM main.lots l JOIN main.lots p ON p.id=l.parent_id
        JOIN main.structures b ON b.parcel_id=l.id JOIN main.doors d ON d.building_id=b.id
        JOIN main.gates g ON g.door_id=d.id WHERE l.process='court'
    """)
    while batch := courts.fetchmany(8192):
        ids, lots, gates, older = zip(*batch, strict=True)
        origins = s.get_coordinates(s.centroid([geom(x) for x in lots]))
        gate = s.get_coordinates([geom(x) for x in gates]) - origins
        target = s.get_coordinates(s.centroid([geom(x) for x in older])) - origins
        verify(
            (gate * target).sum(axis=1) > 0,
            np.array(ids),
            "gate faces away from earlier yard",
        )
    print("Court orientation checked, inherited floor area exceptions", len(exceptions))


def network(key, lanes, axes):
    """Test connectivity within each dated subgraph. Future links cannot help."""
    assert len(axes), (key, "no regional axis")
    if not lanes:
        return
    ids, dates, lines = zip(*lanes, strict=True)
    dates = np.array(dates)
    i, j = s.STRtree(lines).query(lines, predicate="dwithin", distance=MM)
    graph = csr_matrix((np.ones(len(i), dtype=bool), (i, j)), shape=(len(lines),) * 2)
    on_axis = np.zeros(len(lines), dtype=bool)
    on_axis[s.STRtree(axes).query(lines, predicate="dwithin", distance=MM)[0]] = True
    for year in YEARS:
        active = dates <= year
        if not active.any():
            continue
        n, groups = connected_components(graph[active][:, active], directed=False)
        connected = np.zeros(n, dtype=bool)
        connected[groups[on_axis[active]]] = True
        verify(
            connected[groups], np.array(ids)[active], f"{key} {year} disconnected lane"
        )


def hazards(db, edges):
    """Screen against all places, including neighbouring farms and shelter pads."""
    protected = [("park", g) for p, g in features("blocks") if p["kind"] == "park"]
    protected.extend(
        ("cropland", geom(g))
        for (g,) in db.execute(
            "SELECT geom FROM nation.parcels WHERE land_use='cropland'"
        )
    )
    protected.extend(
        ("shelter pad", geom(g))
        for (g,) in db.execute("SELECT geom FROM housing.shelter_pads")
    )
    for layer in ("water_reaches", "lakes"):
        protected.extend(
            (layer, project(g))
            for (g,) in db.execute(f"SELECT geom FROM nation.{layer}")
        )
    obstacles = s.STRtree([g for _, g in protected])
    regional = s.STRtree(list(edges.values()))
    square = s.Polygon(
        geom(db.execute("SELECT geom FROM nation.market_perimeter").fetchone()[0])
    ).buffer(-MM)
    exempt = {"L-0516-10948", "W-0516-10948", "W-0516-10948X"}
    for layer in ("lots", "walks", "lanes"):
        rows = db.execute(f"SELECT id,geom FROM main.{layer}")
        while batch := rows.fetchmany(8192):
            ids = np.asarray([r[0] for r in batch])
            shapes = np.asarray([geom(r[1]) for r in batch])
            i, j = obstacles.query(shapes, predicate="intersects")
            assert not len(i), (ids[i[0]], protected[j[0]][0], "encroachment")
            if layer == "lots":
                i, j = regional.query(shapes, predicate="intersects")
                assert not len(i), (ids[i[0]], "regional edge inside lot")
            assert set(ids[s.intersects(square, shapes)]) <= exempt, (
                "market square encroachment"
            )


def check(db, partial):
    provenance(db)
    districts = {
        i: (n, project(g))
        for i, n, g in db.execute("select adm2_pcode,adm2_name,geom from nation.adm2")
    }
    locations = db.execute("select id,name,geom from main.districts").fetchall()
    assert {i for i, _, _ in locations} == set(districts)
    for i, name, g in locations:
        assert name == districts[i][0] and geom(g).equals_exact(districts[i][1], 0)
    keys = places(db, partial, national=True)
    totals(db, keys)
    pilot_plans(db, keys)
    chronology(db, keys)
    housing(db, keys)
    edges = public_edges(db)
    ids, lines = load(db, keys, "axes")
    corridors = {k: g.buffer(MM) for k, g in edges.items()}
    parents = [
        corridors[k] for (k,) in db.execute("SELECT edge_id FROM main.axes ORDER BY id")
    ]
    verify(s.covers(parents, lines), ids, "axis leaves public edge")
    if "ST-0516" in keys:
        ring = {
            k
            for (k,) in db.execute(
                "SELECT id FROM nation.net_edges WHERE name='Market Square'"
            )
        }
        assert len(ring) == 9 and ring <= {
            k
            for (k,) in db.execute(
                "SELECT edge_id FROM main.axes WHERE place_id='ST-0516'"
            )
        }, "missing market perimeter"
    empty = []
    for key in sorted(keys):
        axes = [
            geom(g)
            for (g,) in db.execute(
                "SELECT geom FROM main.axes WHERE place_id=?", (key,)
            )
        ]
        lanes = [
            (i, date, geom(g))
            for i, date, g in db.execute(
                "SELECT id,first_year,geom FROM main.lanes WHERE kind!='jetty' AND place_id=?",
                (key,),
            )
        ]
        if not lanes:
            empty.append(key)
        network(key, lanes, axes)
    print(
        f"{len(keys) * len(YEARS)} network snapshots, places without local lanes {empty}"
    )
    hazards(db, edges)
    print(
        "Checked water, cropland, parks, shelter pads, market square and regional edges"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument(
        "--partial", action="store_true", help="allow a nonempty subset of places"
    )
    args = parser.parse_args()
    with closing(
        sqlite3.connect(args.package.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        attach(db, national=True)
        check(db, args.partial)
