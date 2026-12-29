"""Bake the optional Maps district dots from restored G2 plans and phases.csv."""

import argparse
from bisect import bisect_left
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
import struct

from maps_history import ROOT, SNAPSHOTS, rows, verify_inputs, write_tile


GROWTH = ROOT / "data/growth/national/growth.gpkg"


def verify_growth():
    verify_inputs()
    manifest = json.loads((ROOT / "data/atlas-pack.json").read_text())
    expected = next(
        f["sha256"] for f in manifest["files"] if ROOT / f["path"] == GROWTH
    )
    digest = sha256()
    with GROWTH.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError("Changed national G2 plans")


# This G2 table contains only little-endian EPSG:32744 single-ring polygons
# without envelopes. Use the plan box centre as in the Growth viewer, including
# for possible earlier sites where the earlier building plan is unknown.
HEADER = struct.pack("<2sBBIBII", b"GP", 0, 1, 32744, 1, 3, 1)


def marker(blob):
    if not blob.startswith(HEADER):
        raise ValueError("Unexpected G2 polygon format")
    size = struct.unpack_from("<I", blob, len(HEADER))[0]
    if len(blob) != len(HEADER) + 4 + 16 * size:
        raise ValueError("Incomplete G2 polygon")
    xs, ys = zip(*struct.iter_unpack("<dd", blob[len(HEADER) + 4 :]))
    return round((min(xs) + max(xs)) / 2), round((min(ys) + max(ys)) / 2)


def places(db):
    districts = dict(
        db.execute("""
        SELECT l.id, d.id FROM localities l JOIN districts d ON l.district = d.name
    """)
    )
    result = defaultdict(lambda: defaultdict(list))
    for place, blob, first, built in db.execute("""
        SELECT place_id, geom, first_year, built_year FROM structures WHERE use != 'store'
    """):
        district = districts[place].removeprefix("XS-")
        first_index = bisect_left(SNAPSHOTS, first)
        built_index = bisect_left(SNAPSHOTS, built)
        result[district][place].append((*marker(blob), first_index, built_index))
    return result


def check_counts(districts):
    sites = {place: points for d in districts.values() for place, points in d.items()}
    checked = set()
    for row in rows(GROWTH.with_name("phases.csv")):
        place = row["place_id"]
        index = SNAPSHOTS.index(int(row["year"]))
        points = sites[place]
        active = sum(p[2] <= index for p in points)
        standing = sum(p[3] <= index for p in points)
        key = (place, index)
        if key in checked or (active, standing) != (
            int(row["sites"]),
            int(row["standing"]),
        ):
            raise ValueError(f"Growth snapshot mismatch at {place} in {row['year']}")
        checked.add(key)
    if len(checked) != 415 * len(SNAPSHOTS) or len(sites) != 415:
        raise ValueError("Incomplete settlement coverage")


def deltas(points):
    # Sweep narrow strips so consecutive coordinates stay close in metres.
    ordered = sorted(points, key=lambda p: (p[2], p[3], p[1] // 20, p[0], p[1]))
    result = []
    prev_x = prev_y = 0
    for x, y, first, built in ordered:
        result.extend((x - prev_x, y - prev_y, first, built))
        prev_x, prev_y = x, y
    return result


def bake(check):
    verify_growth()
    with closing(sqlite3.connect(GROWTH.as_uri() + "?mode=ro", uri=True)) as db:
        districts = places(db)
    check_counts(districts)
    for district, towns in sorted(districts.items()):
        path = ROOT / "maps/history" / f"sites-{district}.js"
        data = {place: deltas(points) for place, points in sorted(towns.items())}
        write_tile(path, data, check)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Verify the installed tiles"
    )
    bake(parser.parse_args().check)
