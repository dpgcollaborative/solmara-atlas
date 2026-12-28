"""Cross one occupied G2 entrance, its effective walk and its building's C3 coastal cell."""

from collections import Counter, defaultdict
from contextlib import closing
import csv
import gzip
from itertools import groupby
import json
import math
from operator import itemgetter
import sqlite3

import numpy as np
from osgeo import gdal
import shapely as sh

from map_districts import shapes
from place_setting import WGS
from population_households import open_db, read_csv, write_csv, write_json

MODES = {
    season + suffix: season + "_" + source + "_min"
    for season in ("dry", "rainy")
    for suffix, source in (("", "hospital"), ("_foot", "foot"), ("_pyr", "suspended"))
}
BANDS = ("0-4", "5", "6-11", "12-17", "18-64", "65+")
LEVELS = (0, 25, 50, 100, 200, 300)


def minutes(s):
    if s == "":
        return None
    t = float(s)
    if not math.isfinite(t) or t < 0:
        raise ValueError(f"Bad route time {s}")
    return t


def indices(xy, gt, shape):
    x, y = np.asarray(xy).T
    i, j = (
        np.floor((y - gt[3]) / gt[5]).astype(int),
        np.floor((x - gt[0]) / gt[1]).astype(int),
    )
    if (
        gt[2] != 0
        or gt[4] != 0
        or ((i < 0) | (j < 0) | (i >= shape[0]) | (j >= shape[1])).any()
    ):
        raise ValueError("Rotated grid or point outside C3 terrain")
    return list(zip(i.tolist(), j.tolist(), strict=True))


def check_cells(cells, expected):
    if cells != expected:
        raise ValueError("C3 residential cell, threshold or occupancy mismatch")


def buildings(ref):
    folder = ref / "climate/coast"
    gdal.UseExceptions()
    raster = gdal.Open(str(folder / "threshold_100m.tif"), gdal.GA_ReadOnly)
    if raster.GetSpatialRef().GetAuthorityCode(None) != "4326":
        raise ValueError("Unexpected C3 CRS")
    grid, gt = raster.ReadAsArray(), raster.GetGeoTransform()
    raster = None
    totals = defaultdict(Counter)
    expected = {
        (r["place_id"], int(r["row"]), int(r["col"])): tuple(
            int(r[c])
            for c in ("threshold_code", "occupied_doors", "residents", "households")
        )
        for r in read_csv(folder / "home_cells.csv")
    }
    if len(expected) != 24780:
        raise ValueError("Unexpected C3 residential cell count")
    with closing(open_db(ref / "addresses/addresses.gpkg")) as db:
        records = db.execute("""
           SELECT d.place_id,d.id,d.building_id,d.residents,d.households,d.number_state,s.geom
           FROM doors d JOIN structures s ON d.building_id=s.id AND s.place_id=d.place_id
           WHERE d.residents>0 ORDER BY d.place_id,d.id""")
        for place, group in groupby(records, itemgetter(0)):
            rows = list(group)
            roofs = shapes(r[-1] for r in rows)
            # C3 fixes the point at the building centroid, even at shoreline doors.
            centres = sh.centroid(roofs)
            cells = indices(
                np.column_stack(WGS(*sh.get_coordinates(centres).T)), gt, grid.shape
            )
            for row, (i, j) in zip(rows, cells, strict=True):
                _, door, building, n, h, state, _ = row
                cell = totals[place, i, j]
                cell["doors"] += 1
                cell["residents"] += n
                cell["households"] += h
                yield door, place, building, n, h, state, i, j, int(grid[i, j])
    check_cells(
        {
            (p, i, j): (int(grid[i, j]), c["doors"], c["residents"], c["households"])
            for (p, i, j), c in totals.items()
        },
        expected,
    )


def load_doors(db, ref):
    cols = ",".join(f"{key} REAL CHECK({key}>=0)" for key in MODES.values())
    db.execute(f"""CREATE TABLE doors(
         door_id TEXT PRIMARY KEY,place_id TEXT NOT NULL REFERENCES places,building_id TEXT NOT NULL,
         residents INTEGER NOT NULL CHECK(residents>0),households INTEGER NOT NULL CHECK(households>0),
         number_state TEXT NOT NULL CHECK(number_state IN ('assigned','inapplicable','unknown')),
         grid_row INTEGER NOT NULL,grid_col INTEGER NOT NULL,coast_code INTEGER NOT NULL CHECK(coast_code BETWEEN 0 AND 5),
         walk_id TEXT NOT NULL UNIQUE,steps INTEGER NOT NULL CHECK(steps>=0), max_grade_pct REAL,
         dry_site TEXT NOT NULL,rainy_site TEXT NOT NULL,{cols}) WITHOUT ROWID""")
    db.execute("CREATE INDEX doors_by_place ON doors(place_id)")
    db.execute(
        """CREATE TEMP TABLE walks(door_id TEXT PRIMARY KEY, place_id TEXT, residents INTEGER,
        households INTEGER,walk_id TEXT UNIQUE,steps INTEGER,max_grade_pct REAL,dry_site TEXT,rainy_site TEXT,"""
        + cols
        + ") WITHOUT ROWID"
    )
    with gzip.open(
        ref / "walks/effective.csv.gz", "rt", encoding="utf-8", newline=""
    ) as fp:
        db.executemany(
            "INSERT INTO walks VALUES("
            + ",".join("?" for _ in range(9 + len(MODES)))
            + ")",
            (
                (
                    r["door_id"],
                    r["place_id"],
                    int(r["residents"]),
                    int(r["households"]),
                    r["walk_id"],
                    int(r["steps"]),
                    minutes(r["max_grade_pct"]),
                    r["dry_site"],
                    r["rainy_site"],
                    *(minutes(r[key]) for key in MODES.values()),
                )
                for r in csv.DictReader(fp)
            ),
        )
    if db.execute(
        "SELECT COUNT(*),SUM(residents>0),SUM(residents),SUM(households) FROM walks"
    ).fetchone() != (252263, 251817, 1318200, 313233):
        raise ValueError("Walk inventory differs from G2")
    db.execute("""CREATE TEMP TABLE points(door_id TEXT PRIMARY KEY,place_id TEXT,building_id TEXT,
       residents INTEGER,households INTEGER,number_state TEXT,grid_row INTEGER,grid_col INTEGER,coast_code INTEGER) WITHOUT ROWID""")
    db.executemany("INSERT INTO points VALUES(?,?,?,?,?,?,?,?,?)", buildings(ref))
    db.execute(f"""INSERT INTO doors SELECT p.*,w.walk_id,steps,max_grade_pct,dry_site,rainy_site,{",".join(MODES.values())}
        FROM points p JOIN walks w USING(door_id,place_id,residents,households) ORDER BY p.door_id""")
    if db.execute(
        "SELECT COUNT(*),SUM(residents),SUM(households) FROM doors WHERE dry_hospital_min IS NOT NULL AND rainy_hospital_min IS NOT NULL"
    ).fetchone() != (251817, 1318200, 313233):
        raise ValueError("Incomplete building or walk joins")
    if db.execute("""SELECT 1 FROM households h LEFT JOIN doors d USING(door_id,building_id,place_id)
            GROUP BY h.door_id HAVING d.place_id IS NULL OR SUM(h.residents)<>d.residents OR COUNT(*)<>d.households LIMIT 1""").fetchone():
        raise ValueError("Occupancy and entrance mismatch")


def cross_tab(db):
    columns = [
        "count(*) AS residents",
        "sum(d.number_state='unknown') AS number_unknown",
        "sum(d.max_grade_pct is null) AS unknown_grade",
        "sum(d.steps>0) AS known_steps",
    ]
    for key, col in MODES.items():
        columns.extend([f"sum(coalesce({col}<={m},0)) AS {key}{m}" for m in (60, 120)])
        columns.append(f"sum({col} is null) AS {key}_cut")
    cursor = db.execute(f"""SELECT h.place_id, d.coast_code,
       CASE WHEN m.age_years <5 THEN '0-4' WHEN m.age_years=5 THEN '5'
       WHEN m.age_years<=11 THEN '6-11' WHEN m.age_years<=17 THEN '12-17'
       WHEN m.age_years<65 THEN '18-64' ELSE '65+' END AS age_band,{",".join(columns)}
       FROM households h JOIN members m USING(household_id) JOIN doors d USING(door_id)
       GROUP BY 1,2,3 ORDER BY 1,2,3""")
    fields = [r[0] for r in cursor.description]
    return [dict(zip(fields, row, strict=True)) for row in cursor]


def aggregate(rows):
    measures = Counter()
    for r in rows:
        n = r["residents"]
        measures.update(
            {
                k: v
                for k, v in r.items()
                if k not in ("place_id", "age_band", "coast_code")
            }
        )
        measures["lost_hour"] += r["dry60"] - r["rainy60"]
        measures["pyr_cut"] += r["rainy_pyr_cut"]
        for code, cm in enumerate(LEVELS[1:], 1):
            exposed = n if 0 < r["coast_code"] <= code else 0
            measures[f"coast{cm}"] += exposed
            measures[f"coast{cm}_rainy_over60"] += (
                exposed - r["rainy60"] if exposed else 0
            )
    return dict(measures)


def build(reference, out):
    folder = out / "access"
    folder.mkdir()
    with (
        closing(
            sqlite3.connect(
                (out / "people.sqlite").resolve().as_uri() + "?mode=rw", uri=True
            )
        ) as db,
        db,
    ):
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN")
        load_doors(db, reference)
        rows = cross_tab(db)
        places = [
            {"place_id": k, **aggregate(group)}
            for k, group in groupby(rows, itemgetter("place_id"))
        ]
        if {r["place_id"]: r["residents"] for r in places} != dict(
            db.execute("SELECT place_id,residents FROM places")
        ):
            raise ValueError("Unmatched place counts")
        total = aggregate(rows)
        expected = json.loads((reference / "walks/summary.json").read_text())
        for key in MODES:
            src = key.replace("_pyr", "_suspended")
            if (
                total[key + "60"] != expected[src + "_within_hour"]
                or total[key + "_cut"] != expected[src + "_unreachable"]
            ):
                raise ValueError("G2 travel discrepancy " + key)
        if (
            db.execute(
                "select 1 from doors where dry_hospital_min<=60 and rainy_hospital_min>60 limit 1"
            ).fetchone()
            is None
        ):
            raise ValueError("Seasonal access unexpectedly constant")
        if db.execute(
            "select 1 from doors where dry_hospital_min>60 and rainy_hospital_min<=60 limit 1"
        ).fetchone():
            raise ValueError("Summary assumes no reverse 60-minute transitions")
        summary = dict(
            all=total,
            age_bands={
                b: aggregate(r for r in rows if r["age_band"] == b) for b in BANDS
            },
            levels_cm=list(LEVELS),
            mode_columns=MODES,
            coast_zero="Unreached through +300 cm",
            unit="Residents by occupied A4 entrance and G2 route. C3 screen at building, no change to links or speeds.",
        )
        write_csv(folder / "cells.csv", rows)
        write_csv(folder / "places.csv", places)
        write_json(folder / "summary.json", summary)
    return total
