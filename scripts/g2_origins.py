"""Align a staged 2026.8 national sample with the matching address register.

Run before rebuilding walk layers and sealing the register. The original weights
(including the area used for apportionment) still describe the field sample.
"""

from contextlib import closing
from functools import lru_cache
from pathlib import Path
import sqlite3

import shapely as sh

from map_districts import shapes
from national_homes import project

DATA = Path(__file__).resolve().parents[1] / "data"
LAYERS = (
    "parcels",
    "buildings",
    "addresses",
    "residential_points",
    "premises_links",
    "household_links",
)


def crosswalk(db):
    """Use source IDs, including both secondary entrances, never nearest features."""
    for name, source in (
        ("parcels", "lots"),
        ("buildings", "structures"),
        ("addresses", "doors"),
    ):
        where = "WHERE land_use!='cropland'" if name == "parcels" else ""
        ids = set(db.execute(f"SELECT id,place_id FROM {name} {where}"))
        links = db.execute(
            f"SELECT source_id,place_id FROM a.{source} WHERE source_id IS NOT NULL"
        ).fetchall()
        if not ids or len(links) != len(ids) or set(links) != ids:
            raise ValueError(f"Missing, duplicate or displaced source ID in {source}")

    db.execute("""
        CREATE TEMP TABLE mapped AS
        SELECT h.id,d.id AS door_id,d.geom,d.label || ', ' || p.name AS address,
               d.number,d.street,d.basis,d.residents,d.site_id,h.place_id
        FROM a.doors d JOIN addresses h ON h.id=d.source_id
        JOIN places p ON p.place_id=h.place_id
        JOIN a.structures s ON s.id=d.building_id AND s.source_id=h.building_id
        JOIN buildings b ON b.id=h.building_id AND b.place_id=h.place_id
        JOIN a.lots l ON l.id=s.parcel_id AND l.source_id=b.parcel_id AND l.place_id=h.place_id
        WHERE h.access_point=d.access_point AND h.site_id IS d.site_id
          AND (h.site_id IS NULL OR h.geom=d.geom)
          AND length(trim(d.label))>0
          AND (h.basis IN ('sector','generated') OR
               (h.basis=d.basis AND h.address=d.label || ', ' || p.name))
    """)
    db.execute("CREATE UNIQUE INDEX mapped_id ON mapped(id)")
    checks = {
        "addresses": "SELECT id FROM mapped",
        "services": """SELECT DISTINCT s.id FROM services s JOIN mapped m
                       ON m.site_id=s.id AND m.place_id=s.settlementId""",
        "residential_points": """SELECT p.id FROM residential_points p JOIN mapped m
            ON m.id=p.address_id AND m.place_id=p.place_id
            WHERE m.residents>0 AND m.site_id IS NULL""",
        "premises_links": """SELECT p.id FROM premises_links p JOIN mapped m
            ON m.id=p.address_id AND m.place_id=p.place_id
            JOIN a.premises x ON x.id=p.id AND x.site_id IS p.site_id
            JOIN a.address_units u ON u.id=x.unit_id AND u.door_id=m.door_id""",
        "household_links": """SELECT h.id FROM household_links h JOIN mapped m
            ON m.id=h.address_id AND m.place_id=h.place_id
            JOIN residential_points p ON p.id=h.origin_id AND p.address_id=h.address_id
            JOIN a.occupancy o ON o.household_id=h.id AND o.valid_to IS NULL
            JOIN a.address_units u ON u.id=o.unit_id AND u.door_id=m.door_id""",
    }
    for table, query in checks.items():
        if db.execute(f"SELECT id FROM {table} EXCEPT {query} LIMIT 1").fetchone():
            raise ValueError(f"Broken register link in {table}")


def spatial_functions(db):
    """Supply the geometry functions used by the existing GeoPackage RTree triggers."""

    @lru_cache(maxsize=1)
    def bounds(blob):
        return shapes([blob])[0].bounds

    # Empty geometries are rejected below, before the transaction can commit.
    db.create_function("ST_IsEmpty", 1, lambda blob: shapes([blob])[0].is_empty)
    for i, name in enumerate(("MinX", "MinY", "MaxX", "MaxY")):
        db.create_function("ST_" + name, 1, lambda blob, i=i: bounds(blob)[i])


def verify(db):
    rows = db.execute("""
        SELECT h.geom,b.geom,p.geom FROM addresses h JOIN buildings b ON b.id=h.building_id
        JOIN parcels p ON p.id=b.parcel_id
    """).fetchall()
    doors, roofs, lots = (shapes(r[i] for r in rows) for i in range(3))
    if (
        not sh.covers(lots, roofs).all()
        or not sh.dwithin(doors, sh.boundary(roofs), 0.001).all()
    ):
        raise ValueError("Entrance misses wall or footprint lies outside lot")
    for layer in LAYERS:
        geom = shapes(r[0] for r in db.execute(f"SELECT geom FROM {layer}"))
        if sh.is_empty(geom).any() or not sh.is_valid(geom).all():
            raise ValueError(f"Invalid geometry in {layer}")
        db.execute(
            """
            UPDATE gpkg_contents SET min_x=?,min_y=?,max_x=?,max_y=? WHERE table_name=?
        """,
            (*sh.total_bounds(geom), layer),
        )


def migrate(package: Path, addresses: Path):
    """Update only a working copy. A4 can be staged before sealing."""
    if (
        DATA in package.resolve().parents
        or package.is_symlink()
        or package.stat().st_nlink != 1
    ):
        raise ValueError("Use a staged national copy outside the published data tree")
    with (
        closing(
            sqlite3.connect(package.resolve().as_uri() + "?mode=rw", uri=True)
        ) as db,
        db,
    ):
        db.execute("ATTACH ? AS a", (addresses.resolve().as_uri() + "?mode=ro",))
        db.execute("BEGIN")
        if db.execute("SELECT version,parent FROM a.edition").fetchall() not in (
            [("DRAFT-A4", "2026.8-G2")],
            [("STAGED-A4", "2026.8-G2")],
            [("2026.8-A4", "2026.8-G2")],
        ):
            raise ValueError(
                "Expected a draft, staged or sealed A4 register for 2026.8-G2"
            )
        for schema, layers in (
            ("main", LAYERS),
            ("a", ("doors", "structures", "lots")),
        ):
            metric = {
                r[0]
                for r in db.execute(
                    f"SELECT table_name FROM {schema}.gpkg_geometry_columns WHERE srs_id=32744"
                )
            }
            if not metric.issuperset(layers):
                raise ValueError("Expected EPSG:32744 for all migrated layers")
        crosswalk(db)
        spatial_functions(db)
        for table, source in (("parcels", "lots"), ("buildings", "structures")):
            rows = db.execute(f"""
                SELECT geom,source_id FROM a.{source} WHERE source_id IS NOT NULL ORDER BY source_id
            """).fetchall()
            areas = sh.area(shapes(r[0] for r in rows))
            db.executemany(
                f"UPDATE {table} SET geom=?,area_m2=? WHERE id=?",
                (
                    (blob, area, key)
                    for (blob, key), area in zip(rows, areas, strict=True)
                ),
            )
        db.execute("""
            UPDATE addresses AS h SET geom=m.geom,address=m.address,street=m.street,
            number=m.number,sector=NULL,basis=m.basis FROM mapped m WHERE h.id=m.id
        """)
        for name in ("household_links", "premises_links"):
            db.execute(
                f"UPDATE {name} AS l SET geom=m.geom FROM mapped m WHERE m.id=l.address_id"
            )
        rows = db.execute("""
            SELECT p.id,m.geom,q.geom FROM residential_points p JOIN mapped m ON m.id=p.address_id
            JOIN places q ON q.place_id=p.place_id ORDER BY p.fid
        """).fetchall()
        offsets = sh.distance(
            shapes(r[1] for r in rows), project(shapes(r[2] for r in rows))
        )
        db.executemany(
            "UPDATE residential_points SET geom=?,anchor_m=? WHERE id=?",
            ((r[1], offset, r[0]) for r, offset in zip(rows, offsets, strict=True)),
        )
        verify(db)
