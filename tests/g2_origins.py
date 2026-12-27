"""Rehearse the national migration on an isolated field copy with a staged register."""

from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest

import numpy as np
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from map_districts import shapes  # noqa: E402
from national_homes import project  # noqa: E402
import g2_origins  # noqa: E402

FIELD = ROOT / "data/field/solmara.gpkg"
REGISTER = (
    Path(sys.argv.pop(1))
    if len(sys.argv) > 1
    else ROOT / "data/reference/addresses/addresses.gpkg"
)
GROWTH = ROOT / "data/growth/national/growth.gpkg"


class Migration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH"))
        cls.addClassCleanup(temp.cleanup)
        cls.package = Path(temp.name) / "solmara.gpkg"
        shutil.copyfile(FIELD, cls.package)
        g2_origins.migrate(cls.package, REGISTER)
        cls.db = sqlite3.connect(cls.package.as_uri() + "?mode=ro", uri=True)
        cls.addClassCleanup(cls.db.close)
        for key, path in (("f", FIELD), ("a", REGISTER), ("g", GROWTH)):
            cls.db.execute(
                f"ATTACH ? AS {key}", (path.resolve().as_uri() + "?mode=ro",)
            )

    def test_preserve_network_stories_and_weights(self):
        for table in (
            "net_nodes",
            "net_edges",
            "net_stops",
            "net_crossings",
            "services",
            "walk_paths",
            "walk_access",
            "model_releases",
        ):
            self.assertIsNone(
                self.db.execute(
                    f"SELECT * FROM f.{table} EXCEPT SELECT * FROM main.{table} LIMIT 1"
                ).fetchone(),
                table,
            )
        self.assertIsNone(
            self.db.execute("""
            SELECT * FROM f.parcels WHERE land_use='cropland'
            EXCEPT SELECT * FROM main.parcels LIMIT 1
        """).fetchone()
        )
        fields = "id,place_id,district_code,commune_code,address_id,kind,households,residents,weight_m2"
        self.assertIsNone(
            self.db.execute(f"""
            SELECT {fields} FROM f.residential_points EXCEPT SELECT {fields} FROM main.residential_points
        """).fetchone()
        )

    def test_metric_origins_and_all_linked_points(self):
        rows = self.db.execute("""
            SELECT p.geom, q.geom, p.anchor_m FROM residential_points p
            JOIN places q USING(place_id)
        """).fetchall()
        distances = sh.distance(
            shapes(r[0] for r in rows), project(shapes(r[1] for r in rows))
        )
        np.testing.assert_allclose(distances, [r[2] for r in rows], atol=1e-6, rtol=0)
        for name, count in (
            ("household_links", 9),
            ("premises_links", 17),
            ("residential_points", 16326),
        ):
            self.assertEqual(
                self.db.execute(f"""
                SELECT count(*) FROM {name} p JOIN addresses d ON d.id=p.address_id
                WHERE p.geom=d.geom AND p.place_id=d.place_id
            """).fetchone()[0],
                count,
            )

    def test_register_physical_join_and_labels(self):
        for table, source, count in (
            ("buildings", "structures", 16770),
            ("parcels", "lots", 16770),
        ):
            rows = self.db.execute(f"""
                SELECT p.geom,p.area_m2 FROM {table} p JOIN a.{source} s ON s.source_id=p.id
                WHERE s.place_id=p.place_id AND p.geom=s.geom
            """).fetchall()
            self.assertEqual(len(rows), count)
            np.testing.assert_allclose(
                sh.area(shapes(r[0] for r in rows)), [r[1] for r in rows]
            )
        self.assertEqual(
            self.db.execute("""
            SELECT count(*) FROM addresses h JOIN a.doors d ON d.source_id=h.id
            JOIN places p ON p.place_id=h.place_id WHERE h.geom=d.geom AND h.number IS d.number
            AND h.street IS d.street AND h.sector IS NULL AND h.basis=d.basis
            AND h.address=d.label || ', ' || p.name AND h.access_point=d.access_point
            AND h.site_id IS d.site_id
        """).fetchone()[0],
            16772,
        )

    def test_exact_g2_geometry_and_preserved_service_doors(self):
        for name, table, count in (
            ("structures", "buildings", 16770),
            ("lots", "parcels", 16770),
            ("doors", "addresses", 16772),
        ):
            self.assertEqual(
                self.db.execute(f"""
                SELECT count(*) FROM {table} h JOIN a.{name} d ON d.source_id=h.id
                JOIN g.{name} t ON t.id=d.id WHERE t.geom=h.geom AND t.place_id=h.place_id
            """).fetchone()[0],
                count,
            )
        self.assertEqual(
            self.db.execute("""
            SELECT count(*),count(DISTINCT h.site_id) FROM addresses h JOIN f.addresses b USING(id)
            JOIN services s ON h.site_id=s.id AND s.settlementId=h.place_id
            WHERE h.geom=b.geom AND h.site_id=b.site_id AND h.access_point=b.access_point
        """).fetchone(),
            (71, 70),
        )
        self.assertEqual(
            self.db.execute("""
            SELECT count(*) FROM addresses h JOIN f.addresses b USING(id)
            WHERE h.basis IN ('premises','modelled') AND h.address=b.address
        """).fetchone()[0],
            16,
        )

    def test_spatial_indexes(self):
        for table in (
            "parcels",
            "buildings",
            "addresses",
            "residential_points",
            "premises_links",
            "household_links",
        ):
            rows = self.db.execute(f"""
                SELECT t.geom,r.minx,r.miny,r.maxx,r.maxy FROM {table} t
                LEFT JOIN rtree_{table}_geom r ON r.id=t.fid
            """).fetchall()
            geom = shapes(r[0] for r in rows)
            bounds = sh.bounds(geom)
            index = np.array([r[1:] for r in rows])
            self.assertTrue((index[:, :2] <= bounds[:, :2]).all(), table)
            self.assertTrue((index[:, 2:] >= bounds[:, 2:]).all(), table)
            np.testing.assert_allclose(index, bounds, rtol=2e-7, atol=0)
            extent = self.db.execute(
                """
                SELECT min_x,min_y,max_x,max_y FROM gpkg_contents WHERE table_name=?
            """,
                (table,),
            ).fetchone()
            np.testing.assert_allclose(extent, sh.total_bounds(geom), rtol=0, atol=1e-6)

    def test_reject_original(self):
        with self.assertRaisesRegex(ValueError, "staged"):
            g2_origins.migrate(FIELD, REGISTER)

    def test_reject_wrong_edition_and_rollback_on_partial_update(self):
        copy = self.package.with_name("interrupted.gpkg")
        shutil.copyfile(FIELD, copy)
        with self.assertRaisesRegex(ValueError, "A4"):
            g2_origins.migrate(copy, FIELD.parent / "addresses/addresses.gpkg")
        with closing(sqlite3.connect(copy, uri=True)) as db:
            db.execute("""
                CREATE TRIGGER interrupt BEFORE UPDATE ON residential_points
                BEGIN SELECT RAISE(ABORT, 'origin write interrupted'); END
            """)
            with self.assertRaisesRegex(
                sqlite3.IntegrityError, "origin write interrupted"
            ):
                g2_origins.migrate(copy, REGISTER)
            db.execute("ATTACH ? AS f", (FIELD.as_uri() + "?mode=ro",))
            for name in g2_origins.LAYERS:
                self.assertIsNone(
                    db.execute(f"""
                    SELECT * FROM main.{name} EXCEPT SELECT * FROM f.{name} LIMIT 1
                """).fetchone(),
                    name,
                )


if __name__ == "__main__":
    unittest.main()
