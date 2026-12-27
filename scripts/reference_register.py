"""Materialise G2 once, then bind the completed register to the matching national file."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3

import numpy as np
from osgeo import gdal, ogr
import shapely as s

from address_build import Atlas, projected, rounded, sample
from growth_build import read
from map_districts import shapes
from national_catalog import sha

ROOT = Path(__file__).resolve().parents[1]
FIELD = ROOT / "data/field"
GROWTH = ROOT / "data/growth/national/growth.gpkg"
EXPECTED = "0d835f929bf027e31fabc6ba997729ef7d9c11f43efc69d9c30c3d58d538a5c3"
NATIONAL = "2026.8-G2"
ADDRESS = "2026.8-A4"
HOMES = "2026.8-H3"
TABLES = ("lots", "structures", "doors", "gates", "walks", "lanes")


def check_inputs():
    if sha(GROWTH) != EXPECTED:
        raise ValueError("Restore the canonical national G2 plans")
    with closing(read(GROWTH)) as db:
        inputs = dict(db.execute("select edition,sha256 from inputs"))
    for version, name in (
        ("2026.8", "solmara.gpkg"),
        ("2026.8-A3", "addresses/addresses.gpkg"),
        ("2026.8-H2", "addresses/housing.gpkg"),
    ):
        if sha(FIELD / name) != inputs[version]:
            raise ValueError(f"Different field input {version}")


def attach(db, name, path):
    db.execute(
        f"attach database ? as {name}",
        (path.resolve(strict=True).as_uri() + "?mode=ro",),
    )


def working(path):
    if (
        path.is_symlink()
        or path.stat().st_nlink != 1
        or path.resolve().is_relative_to(FIELD)
    ):
        raise ValueError("Expected a private working copy")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("pragma cache_size=-128000")
    db.execute("pragma foreign_keys=on")
    return db


def locate(walks, edges):
    endpoints = s.get_point(walks, -1)
    fraction = s.line_locate_point(edges, endpoints, normalized=True)
    snapped = s.line_interpolate_point(edges, fraction, normalized=True)
    if not np.all(s.distance(snapped, endpoints) <= 0.001):
        raise ValueError("Walk endpoint outside the assigned regional edge")
    return fraction


def sites(db, atlas):
    """Match the A3 exposure tests, measured at the new building centre."""
    streams = atlas.streams.tree
    # Keep distance calculations local even beside a long island coastline.
    for (place,) in db.execute("select id from localities order by id"):
        batch = db.execute(
            "select id,geom from g2.structures where place_id=? order by fid", (place,)
        ).fetchall()
        roofs = shapes(r[1] for r in batch)
        centres = s.centroid(roofs)
        area = s.area(roofs)
        db.executemany(
            "update main.structures set area_m2=? where id=?",
            ((round(float(area[i]), 2), r[0]) for i, r in enumerate(batch)),
        )
        slope = 100 * np.tan(np.radians(sample(atlas.slope, centres)))
        elevation = sample(atlas.elevation, centres)
        nearby = atlas.coast.intersection(s.box(*s.total_bounds(centres)).buffer(350))
        low = (
            (s.distance(nearby, centres) < 300) & (elevation < 10)
            if not nearby.is_empty
            else np.zeros(len(roofs), bool)
        )
        river = np.zeros(len(roofs), bool)
        river[streams.query(centres, predicate="dwithin", distance=150)[0]] = True

        def values(i):
            flags = [
                label
                for label, active in (
                    ("Low coast", low[i]),
                    ("Near channel", river[i]),
                    ("Steep ground", slope[i] >= 12),
                )
                if active
            ]
            return (
                rounded(slope[i]),
                rounded(elevation[i]),
                "|".join(flags),
                batch[i][0],
            )

        db.executemany(
            "update main.doors set slope_pct=?,elevation_m=?,exposure=? where building_id=?",
            (values(i) for i in range(len(batch))),
        )


def geometry(folder):
    gdal.UseExceptions()
    ogr.UseExceptions()
    check_inputs()
    files = folder / "addresses"
    files.mkdir(parents=True, exist_ok=False)
    for name in ("addresses.gpkg", "housing.gpkg"):
        shutil.copyfile(FIELD / "addresses" / name, files / name)
    with (
        closing(read(FIELD / "solmara.gpkg")) as nat,
        closing(working(files / "addresses.gpkg")) as db,
        db,
    ):
        atlas = Atlas(nat)
        edges = {r["id"]: g for r, g in projected(nat, "net_edges")}
        attach(db, "g2", GROWTH)
        attach(db, "h", files / "housing.gpkg")
        db.execute(
            "update edition set version='DRAFT-A4',parent=?,sha256=NULL", (NATIONAL,)
        )
        db.execute("create index aliases_door on address_aliases(door_id)")
        # Only the fresh stage has an obsolete street network. Do not copy
        # its lost links, step flags or street names onto different lines.
        db.execute("delete from main.lanes")
        db.execute(
            "insert into main.lanes(geom,id,place_id,kind,name) select geom,id,place_id,kind,name from g2.lanes order by fid"
        )
        for table in TABLES:
            if table not in ("lanes", "walks"):
                db.execute(
                    f"""update main.{table} as a set geom=b.geom from g2.{table} b where a.id=b.id and a.place_id=b.place_id"""
                )
            extent = "min_x,min_y,max_x,max_y"
            db.execute(
                f"""update main.gpkg_contents set ({extent})=(select {extent} from g2.gpkg_contents where table_name=?) where table_name=?""",
                (table, table),
            )
        db.execute(
            """update main.structures as a set roof=b.roof,height_m=b.height_m,built_year=b.built_year from h.homes b where a.id=b.id"""
        )
        print("Footprints and gates aligned", flush=True)
        sites(db, atlas)
        print("Terrain sampled", flush=True)
        cursor = db.execute(
            "select id,geom,edge_id,distance_m,grade_pct from g2.walks order by fid"
        )
        while batch := cursor.fetchmany(8192):
            lines = shapes(r[1] for r in batch)
            fractions = locate(lines, [edges[r[2]] for r in batch])
            db.executemany(
                """update main.walks set geom=?,edge_id=?,fraction=?,distance_m=?,max_grade_pct=? where id=?""",
                (
                    (r[1], r[2], float(f), r[3], r[4], r[0])
                    for r, f in zip(batch, fractions, strict=True)
                ),
            )
        db.execute(
            "update gpkg_contents set description='G2 horizontal walks. Use walks/effective.csv.gz for terrace lengths and first public contact at Market Square.' where table_name='walks'"
        )
        db.execute(
            "update gpkg_contents set description='Alternate wordings include earlier layouts. Always use the current door label and coordinates for visits.' where table_name='address_aliases'"
        )
    with closing(working(files / "housing.gpkg")) as db, db:
        attach(db, "g2", GROWTH)
        db.execute(
            "update housing_edition set version='DRAFT-H3',parent=?,sha256=NULL",
            (ADDRESS,),
        )
        db.execute(
            "update main.homes as h set geom=b.geom from g2.structures b where h.id=b.id"
        )
        db.execute(
            "update gpkg_contents set (min_x,min_y,max_x,max_y)=(select min_x,min_y,max_x,max_y from g2.gpkg_contents where table_name='structures') where table_name='homes'"
        )
        db.execute(
            "update gpkg_contents set description='A4 carries current labels and searchable references to older layouts.' where table_name='directions'"
        )
    print("G2 geometry ready", flush=True)


def labels(folder):
    import reference_labels

    files = folder / "addresses"
    with closing(working(files / "addresses.gpkg")) as db, db:
        if db.execute("select version from edition").fetchone()[0] != "DRAFT-A4":
            raise ValueError("Expected draft register")
        attach(db, "g2", GROWTH)
        attach(db, "a3", FIELD / "addresses/addresses.gpkg")
        report = reference_labels.apply(db)
        db.execute("update edition set version='STAGED-A4'")
    (files / "labels.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    print(report, flush=True)


def require_parent(national, addresses):
    from reference_walks import graph_check

    with closing(read(national)) as db:
        if tuple(
            db.execute(
                "select id,parent from model_releases order by fid desc limit 1"
            ).fetchone()
        ) != (NATIONAL, "2026.8"):
            raise ValueError(f"Expected {NATIONAL} national package")
        attach(db, "a", addresses)
        row = db.execute("""select count(*) from addresses x join places p on p.place_id=x.place_id
            join a.doors d on d.source_id=x.id and d.geom=x.geom and d.place_id=x.place_id
            where x.address=d.label || ', ' || p.name and x.number is d.number and x.street is d.street""").fetchone()
        if row[0] != 16772:
            raise ValueError("National address sample disagrees with A4")
        for sample, source in (("buildings", "structures"), ("parcels", "lots")):
            if db.execute(f"""select 1 from a.{source} s left join main.{sample} n
                on s.source_id=n.id and s.geom=n.geom where s.source_id is not null and n.id is null limit 1""").fetchone():
                raise ValueError(f"Different national {sample}")
    graph_check(national)


def index_layers(path):
    with closing(read(path)) as db:
        layers = [
            r[0]
            for r in db.execute(
                "select table_name from gpkg_geometry_columns order by table_name"
            )
        ]
    with (
        gdal.ExceptionMgr(),
        ogr.ExceptionMgr(),
        gdal.OpenEx(str(path), gdal.OF_VECTOR | gdal.OF_UPDATE) as ds,
    ):
        for name in layers:
            with ds.ExecuteSQL(f"select HasSpatialIndex('{name}','geom')") as result:
                if result.GetNextFeature()[0]:
                    continue
            with ds.ExecuteSQL(f"select CreateSpatialIndex('{name}','geom')") as result:
                if result.GetNextFeature()[0] != 1:
                    raise ValueError(f"Missing index on {name}")


def seal(folder):
    check_inputs()
    files = folder / "addresses"
    national = folder / "solmara.gpkg"
    addresses = files / "addresses.gpkg"
    require_parent(national, addresses)
    for path, table, draft, version, parent, source in (
        (addresses, "edition", "STAGED-A4", ADDRESS, NATIONAL, national),
        (
            files / "housing.gpkg",
            "housing_edition",
            "DRAFT-H3",
            HOMES,
            ADDRESS,
            addresses,
        ),
    ):
        digest = sha(source)
        with closing(working(path)) as db:
            meta = [
                tuple(r)
                for r in db.execute(f"select version,parent,sha256 from {table}")
            ]
            if meta == [(version, parent, digest)]:
                continue
            if meta != [(draft, parent, None)] and not (
                version == HOMES and meta == [("SITED-H3", parent, None)]
            ):
                raise ValueError(f"Expected {draft} for {parent}")
        if version == HOMES and meta[0][0] == draft:
            import reference_shelters

            with closing(working(path)) as db, db, closing(read(addresses)) as src:
                reference_shelters.adapt(db, src, national)
                db.execute("update housing_edition set version='SITED-H3'")
        index_layers(path)
        with closing(working(path)) as db, db:
            db.execute(f"update {table} set version=?,sha256=?", (version, digest))
        print(version, sha(path), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=["geometry", "labels", "seal"])
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    {"geometry": geometry, "labels": labels, "seal": seal}[args.step](
        args.folder.resolve()
    )
