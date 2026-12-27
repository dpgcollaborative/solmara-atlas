"""Audit chronology, invariants, parent joins and access in every snapshot."""

from pathlib import Path
import sys
from contextlib import closing
import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from address_build import geom, rows, missing_links, projected, features
from growth_model import YEARS, KEYS
from growth_build import SOURCE, BASE, HOMES, digest, read


def check(db):
    assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
    assert dict(db.execute("select edition,sha256 from inputs")) == {
        k: digest(f)
        for k, f in [("2026.7", SOURCE), ("2026.7-A2", BASE), ("2026.7-H1", HOMES)]
    }
    db.execute("attach database ? as a", (BASE.resolve().as_uri() + "?mode=ro",))
    db.execute("attach database ? as h", (HOMES.resolve().as_uri() + "?mode=ro",))

    def none(query):
        bad = db.execute(query).fetchone()
        assert bad is None, (query, tuple(bad))

    none("select id from structures where first_year>built_year or built_year>2026")
    none("select id from lanes where upgrade_year<first_year")
    none(
        """select id from lanes where place_id='ST-0012' and name!='' and first_year<2007"""
    )
    none("select id from lanes where upgrade_year>2026")
    for suffix in ("05444", "05450", "05456", "05460"):
        r = db.execute(
            "select geom,locked from structures where id=?", ("B-0012-" + suffix,)
        ).fetchone()
        assert not r["locked"], ("Uncorrected Bay Street wedge", suffix)
    none("""select s.id from structures s join a.doors d on d.building_id=s.id join lots l on l.id=s.parcel_id where s.locked=0
      and d.source_id is not null and ((l.process!='anchor' and d.households not between 1 and 2) or d.basis!='generated'
        or d.site_id is not null or d.id in (select context_door_id from a.address_cases
        union select target_door_id from a.address_cases union select door_id from a.address_aliases))""")
    refits = list(
        db.execute("""select s.id,s.geom,a.geom,s.floors,s.[use],d.households,l.geom,p.geom,g.geom,t.geom
        from structures s join lots l on s.parcel_id=l.id join a.lots p on l.id=p.id
        join a.structures a on a.id=s.id join doors d on d.building_id=s.id
        join gates g on g.door_id=d.id join a.gates t on t.id=g.id
        where s.locked=0 and l.process='anchor'""")
    )
    assert refits
    for id_, shape, old, floors, use, hh, lot, original, gate, prior in refits:
        assert lot == original and gate == prior, id_
        plan = geom(shape)
        assert plan.area * max(1, floors - int(use == "mixed")) >= 48 * hh, id_
        assert 0.75 <= plan.area / geom(old).area <= 1.1, id_
        vectors = np.diff(s.get_coordinates(plan), axis=0)
        assert (
            4 <= len(vectors) <= 8 and np.linalg.norm(vectors, axis=1).min() >= 1.8
        ), id_
        assert np.allclose(
            (vectors * np.roll(vectors, 1, axis=0)).sum(axis=1), 0, atol=1e-6
        ), id_
    print(
        len(refits),
        "whole plans with unchanged yards, gates and sufficient floor space",
    )
    assert (
        db.execute("""select count(*) from structures s join a.structures b using(id)
      where s.place_id='ST-0739' and s.locked=0 and b.source_id is not null""").fetchone()[
            0
        ]
        >= 400
    )
    none("""select l.id from lots l left join lots p on p.id=l.parent_id
         where l.process='court' and (p.id is null or p.place_id!=l.place_id or p.first_year>=l.first_year)""")
    none(
        """select d.id from doors d join a.doors a using(id) where d.residents!=a.residents or d.households!=a.households or (a.basis!='generated' and d.geom!=a.geom)"""
    )
    none("""select b.id from structures b join h.homes h using(id)
            where h.roof!=b.roof or h.floors!=b.floors or (b.use!='store' and h.built_year!=b.built_year)""")
    none(
        """select w.id from walks w join a.walks a using(id) where w.door_id in ('D-0516-10571','D-0516-10584','D-0516-134805','D-0516-10948','D-0516-10948X') and w.geom!=a.geom"""
    )
    with closing(read(SOURCE)) as country:
        reserved = s.STRtree(
            [g for p, g in features("blocks") if p["kind"] == "park"]
            + [
                geom(r["geom"])
                for r in rows(country, "parcels")
                if r["land_use"] == "cropland"
            ]
        )
        roads = [
            g
            for r, g in projected(country, "net_edges")
            if r["kind"] not in ("ferry", "approach")
            and r["class"] not in ("causeway", "ferry")
            and r["dry_walk_min"] is not None
            and r["name"] != "Edor visiting office path"
        ]
        water = s.STRtree(
            [g for t in ("water_reaches", "lakes") for r, g in projected(country, t)]
        )
        square = s.Polygon(
            geom(country.execute("select geom from market_perimeter").fetchone()[0])
        )
    assert set(
        r[0] for r in db.execute("select distinct place_id from structures")
    ) == set(KEYS)
    for k in KEYS:
        axes = [geom(r["geom"]) for r in rows(db, "axes", k)]
        assert axes and not any(g.intersects(square.buffer(-0.001)) for g in axes)
        b = list(rows(db, "structures", k))
        counts = [
            sum(r["use"] != "store" and r["first_year"] <= y for r in b) for y in YEARS
        ]
        assert counts[0] and all(x < y for x, y in zip(counts, counts[1:])), counts
        moved = {
            r["id"]
            for r in rows(db, "lots", k)
            if r["process"] not in ("anchor", "subdivision")
        }
        assert moved
        for layer in ("lots", "structures", "walks", "lanes"):
            rings = [geom(r["geom"]) for r in rows(db, layer, k)]
            assert not len(water.query(rings, predicate="intersects")[0]), (
                k,
                layer,
                "water",
            )
            if layer in ("lanes", "walks"):
                assert not len(reserved.query(rings, predicate="intersects")[0]), (
                    k,
                    layer,
                    "reserved",
                )
        if k == "ST-0516":
            assert not any(
                geom(r["geom"]).intersects(square)
                for r in rows(db, "lots", k)
                if r["id"] in moved
            )
        lines = [geom(r["geom"]) for r in rows(db, "lanes", k) if r["kind"] != "jetty"]
        for year in YEARS:
            active = [
                geom(r["geom"])
                for r in rows(db, "lanes", k)
                if r["kind"] != "jetty" and r["first_year"] <= year
            ]
            assert not missing_links(active, roads), (k, year)
            assert not missing_links(active, axes), (k, year, "clipped context")
        pads = s.STRtree([geom(r["geom"]) for r in rows(db, "h.shelter_pads", k)])
        walks = [geom(r["geom"]) for r in rows(db, "walks", k)]
        assert not len(pads.query(walks, predicate="intersects")[0]), (
            k,
            "through exercise pads",
        )
        if k in ("ST-0904", "ST-0739"):
            assert all(r["kind"] != "lane" for r in rows(db, "lanes", k))
        print(
            k,
            counts,
            len(moved),
            "repositioned yards",
            len(lines),
            "connected approaches",
        )
    assert (
        db.execute("select count(*) from lots where process='subdivision'").fetchone()[
            0
        ]
        > 4000
    )
    assert (
        db.execute("select count(*) from lots where process='court'").fetchone()[0]
        > 1000
    )


if __name__ == "__main__":
    with closing(read(Path(sys.argv[1]))) as db:
        check(db)
