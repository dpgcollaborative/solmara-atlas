"""Promote H1's verified directions into a staged A2 register and retain its wording.

The caller owns release IDs and must re-seal both files after all migrations.
"""

from contextlib import closing
import csv
from hashlib import file_digest
import json
from math import isfinite
from pathlib import Path
import sqlite3

import shapely as sh

from map_districts import ADDRESS, PARENT, shapes
from place_setting import UTM, grid, indices


def name_for(name, *, sea_m, elevation_m, lake_m, river_m, farm_m):
    """Select a familiar landmark from the measured settlement setting, in metres.

    Use H1's low coastal strip and allow fishing next to an actual lake.
    A perennial channel alone says nothing about whether boats use it.
    """
    if not isfinite(elevation_m) or not all(
        isfinite(d) and d >= 0 for d in (sea_m, lake_m, river_m, farm_m)
    ):
        raise ValueError("Invalid landmark setting measurement")
    if (sea_m <= 2000 and elevation_m < 100) or lake_m <= 300:
        return name
    if name == "The net racks":
        return "The drying racks"
    if name == "The boat shed":
        if farm_m <= 150:
            return "The farm shed"
        if river_m <= 150:
            return "The riverside shed"
        return "The tool shed"
    return name


def measurements(db):
    keys, blobs = zip(*db.execute("SELECT id,geom FROM localities ORDER BY id"))
    points = shapes(blobs)
    dem, transform = grid("elevation")
    row, col = indices(sh.get_x(points), sh.get_y(points), transform)
    elevation = dem[row.astype(int), col.astype(int)]
    with closing(sqlite3.connect(PARENT.as_uri() + "?mode=ro", uri=True)) as parent:

        def distance(sql, coast=False):
            features = sh.transform(
                shapes(r[0] for r in parent.execute(sql)), UTM, interleaved=False
            )
            if coast:
                features = sh.get_exterior_ring(features)
            return sh.distance(points, features[sh.STRtree(features).nearest(points)])

        metrics = dict(
            elevation_m=elevation,
            sea_m=distance("SELECT geom FROM islands", coast=True),
            lake_m=distance("SELECT geom FROM lakes"),
            river_m=distance(
                "SELECT geom FROM water_reaches WHERE kind='river' AND season='perennial'"
            ),
            farm_m=distance("SELECT geom FROM farm_plots WHERE land_use='cropland'"),
        )
    return {
        key: {k: float(v[i]) for k, v in metrics.items()} for i, key in enumerate(keys)
    }


def changes(db, settings):
    marks, directions = [], []
    names = {}
    for key, place, old, issued, previous in db.execute("""
        SELECT l.id,l.place_id,l.name,w.name,w.previous FROM landmarks l
        LEFT JOIN h.waymarks w ON w.id=l.id AND w.geom=l.geom AND w.place_id=l.place_id
        ORDER BY l.id
    """):
        site = settings[place]
        name = name_for(old, **site)
        if issued != name or previous != (old if old != name else None):
            raise ValueError(f"H1 landmark disagrees with measured setting at {key}")
        if old != name:
            marks.append(
                dict(
                    landmark_id=key,
                    place_id=place,
                    previous=old,
                    name=name,
                    **{k: round(v, 3) for k, v in site.items()},
                )
            )
            names[place, old.lower()] = (key, name.lower())

    # Restrict substitution to generated directions and their exact suffix.
    # No authored street, case report or similarly named house is a locator.
    for door, place, old in db.execute("""
        SELECT id,place_id,label FROM doors
        WHERE basis='generated' AND label LIKE '% of the %' ORDER BY id
    """):
        prefix, _, suffix = old.rpartition(" of ")
        if (place, suffix) in names:
            key, name = names[place, suffix]
            directions.append(
                dict(
                    door_id=door,
                    place_id=place,
                    landmark_id=key,
                    previous=old,
                    label=prefix + " of " + name,
                )
            )
    expected = [
        (r["door_id"], r["place_id"], r["previous"], r["label"]) for r in directions
    ]
    if (
        expected
        != db.execute(
            "SELECT door_id,place_id,previous,label FROM h.directions ORDER BY door_id"
        ).fetchall()
    ):
        raise ValueError("H1 directions differ from generated A2 locator changes")
    return marks, directions


def migrate(package: Path, folder: Path):
    """Update an unmodified pair of copies, exporting changes into a fresh folder."""
    package = Path(package).resolve(strict=True)
    housing = package.with_name("housing.gpkg")
    folder = Path(folder)
    for path in (package, housing):
        if (
            path.stat().st_nlink != 1
            or path.is_symlink()
            or path.parent.samefile(ADDRESS.parent)
        ):
            raise ValueError("Use a separate copy of the address and housing files")
    with closing(sqlite3.connect(package.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("ATTACH ? AS h", (housing.as_uri() + "?mode=rw",))
        db.execute("BEGIN IMMEDIATE")
        with PARENT.open("rb") as national, package.open("rb") as source:
            if db.execute("SELECT version,parent,sha256 FROM edition").fetchall() != [
                ("2026.7-A2", "2026.7", file_digest(national, "sha256").hexdigest())
            ] or db.execute(
                "SELECT version,parent,sha256 FROM h.housing_edition"
            ).fetchall() != [
                ("2026.7-H1", "2026.7-A2", file_digest(source, "sha256").hexdigest())
            ]:
                raise ValueError(
                    "Expected A2 and its matching H1 on the national baseline"
                )
        settings = measurements(db)
        marks, directions = changes(db, settings)
        if len(settings) != 415 or not marks or not directions:
            raise ValueError("Expected the national landmark register")
        db.executemany("UPDATE landmarks SET name=:name WHERE id=:landmark_id", marks)
        db.executemany(
            """
            INSERT INTO address_aliases(door_id,label,kind,evidence)
            VALUES (:door_id,:previous,'alternate','A2 landmark wording')
        """,
            directions,
        )
        db.executemany("UPDATE doors SET label=:label WHERE id=:door_id", directions)
        # H1 used sparse overrides. Keep the companion schema, but only
        # the register supplies these aliases and current directions now.
        db.execute("UPDATE h.waymarks SET previous=NULL WHERE previous IS NOT NULL")
        db.execute("DELETE FROM h.directions")
        summary = dict(
            places=len(settings),
            changed_places=len({r["place_id"] for r in marks}),
            landmarks=len(marks),
            directions=len(directions),
            aliases=len(directions),
        )
        folder.mkdir(parents=True, exist_ok=True)
        for stem, rows in (("landmark", marks), ("direction", directions)):
            with (folder / f"{stem}_changes.csv").open(
                "x", encoding="utf-8", newline=""
            ) as out:
                writer = csv.DictWriter(
                    out, fieldnames=list(rows[0]), lineterminator="\n"
                )
                writer.writeheader()
                writer.writerows(rows)
        with (folder / "landmarks.json").open("x", encoding="utf-8") as out:
            json.dump(summary, out, indent=2)
            out.write("\n")
    return summary
