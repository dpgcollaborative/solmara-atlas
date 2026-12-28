"""Audit one generation of the G2 address register against the sealed plans."""

from pathlib import Path
import sys
import unittest
from contextlib import closing
import sqlite3

import numpy as np
import shapely as s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reference_register import GROWTH, FIELD, locate, check_inputs, attach  # noqa: E402
from map_districts import shapes  # noqa: E402
from national_catalog import sha  # noqa: E402


class Register(unittest.TestCase):
    def test_refuse_parent(self):
        import reference_register

        with self.assertRaisesRegex(ValueError, "2026.8-G2"):
            reference_register.require_parent(
                FIELD / "solmara.gpkg", FIELD / "addresses/addresses.gpkg"
            )

    def test_fraction(self):
        road = s.LineString([(0, 0), (0, 10), (10, 10)])
        path = s.LineString([(-5, 3), (-1, 4), (0, 4)])
        self.assertAlmostEqual(locate([path], [road])[0], 0.2)
        with self.assertRaisesRegex(ValueError, "endpoint"):
            locate([path], [s.LineString([(0, 0), (25, 0)])])

    def test_inputs(self):
        check_inputs()


def shelters(folder):
    from address_build import Atlas, mask, projected
    from reference_register import read
    from osgeo import gdal, ogr

    gdal.UseExceptions()
    ogr.UseExceptions()
    with closing(read(folder / "solmara.gpkg")) as nat:
        atlas = Atlas(nat)
        places = {p["place_id"]: p for p, _ in projected(nat, "places")}
    with closing(
        sqlite3.connect(
            (folder / "addresses/addresses.gpkg").resolve().as_uri() + "?mode=ro",
            uri=True,
        )
    ) as db:
        attach(db, "h", folder / "addresses/housing.gpkg")
        attach(db, "old", FIELD / "addresses/housing.gpkg")
        assert db.execute(
            "select count(*) from h.shelter_pads a join old.shelter_pads b using(id,initial,recovery,place_id)"
        ).fetchone() == (76,)
        sites = db.execute(
            "select place_id,p.geom,q.geom from h.shelter_sites p join h.shelter_paths q using(place_id)"
        ).fetchall()
        assert len(sites) == 9
        for key, boundary, line in sites:
            outline, path = shapes([boundary, line])

            def layer(name):
                return shapes(
                    r[0]
                    for r in db.execute(
                        f"select geom from {name} where place_id=?", (key,)
                    )
                )

            lanes = layer("lanes")
            pads = layer("h.shelter_pads")
            assert path.is_simple and outline.contains(s.get_point(path, -1)), key
            for pad in pads:
                front = s.LineString(list(pad.exterior.coords)[:2])
                assert (
                    pad.distance(path) >= 1.99
                    and abs(front.centroid.distance(path) - pad.distance(path)) < 1e-6
                ), key
            assert mask(atlas, places[key], atlas.zones[key]["residential"])[1].covers(
                outline.union(path)
            )
            assert s.distance(s.get_point(path, 0), lanes).min() < 0.001, key
            assert s.distance(outline, lanes).min() >= 2
            assert not s.intersects(s.union_all([path, outline]), layer("lots")).any()
            assert s.covers(outline, pads).all()
            assert not s.intersects(s.union_all(pads), layer("walks")).any()


def verify(folder, draft):
    files = folder / "addresses"
    with closing(
        sqlite3.connect(
            (files / "addresses.gpkg").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        attach(db, "g2", GROWTH)
        attach(db, "a3", FIELD / "addresses/addresses.gpkg")
        attach(db, "h", files / "housing.gpkg")
        assert db.execute("pragma integrity_check").fetchall() == [("ok",)]
        assert db.execute("pragma h.integrity_check").fetchall() == [("ok",)]
        for table in ("doors", "gates", "walks", "structures", "lots", "lanes"):
            count = db.execute(f"select count(*) from g2.{table}").fetchone()[0]
            assert (
                db.execute(f"select count(*) from main.{table}").fetchone()[0] == count
            )
            assert (
                db.execute(
                    f"select count(*) from main.{table} a join g2.{table} g on a.id=g.id and a.place_id=g.place_id and a.geom=g.geom"
                ).fetchone()[0]
                == count
            ), table
        assert (
            db.execute(
                "select count(*) from structures s join h.homes b on b.id=s.id and b.geom=s.geom and b.height_m=s.height_m and b.built_year=s.built_year and b.roof=s.roof"
            ).fetchone()[0]
            == 276936
        )
        assert db.execute(
            "select count(*),sum(households),sum(residents),count(elevation_m),sum((elevation_m is null)*residents) from doors"
        ).fetchone() == (252263, 313233, 1318200, 252255, 0)
        for t in (
            "occupancy",
            "address_units",
            "premises",
            "address_cases",
            "localities",
        ):
            for left, right in (("main", "a3"), ("a3", "main")):
                assert not db.execute(
                    f"select * from {left}.{t} except select * from {right}.{t} limit 1"
                ).fetchone(), t
        cursor = db.execute("select geom,area_m2 from structures")
        while batch := cursor.fetchmany(8192):
            np.testing.assert_allclose(
                s.area(shapes(r[0] for r in batch)),
                [r[1] for r in batch],
                rtol=0,
                atol=0.005001,
            )
        assert not db.execute(
            "select id from walks where fraction is null or fraction not between 0 and 1"
        ).fetchone()
        if not draft:
            for schema in ("main", "h"):
                for (table,) in db.execute(
                    f"select table_name from {schema}.gpkg_geometry_columns"
                ):
                    assert db.execute(
                        f"select (select count(*) from {schema}.rtree_{table}_geom)=(select count(geom) from {schema}.{table})"
                    ).fetchone() == (1,), table
            assert db.execute(
                "select version,parent,sha256 from edition"
            ).fetchone() == ("2026.8-A4", "2026.8-G2", sha(folder / "solmara.gpkg"))
            assert db.execute(
                "select version,parent,sha256 from h.housing_edition"
            ).fetchone() == ("2026.8-H3", "2026.8-A4", sha(files / "addresses.gpkg"))
            assert not db.execute(
                """select a.id from a3.doors a join main.doors d using(id) where d.label!=a.label and not exists(select 1 from main.address_aliases x where x.door_id=a.id and x.label=a.label) limit 1"""
            ).fetchone()
    print("G2 register, homes, occupancy, identifiers and areas checked")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        if "--draft" not in sys.argv:
            shelters(Path(sys.argv[1]))
        verify(Path(sys.argv[1]), "--draft" in sys.argv)
    else:
        unittest.main()
