"""Recompute the six hospital journeys in a fresh, unsealed P2 population stage."""

import argparse
from contextlib import closing
from itertools import groupby
import json
import math
from operator import itemgetter
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from field_walks import SUSPENDED, join
from infrastructure_routes import Homes, Search, Target
import population_access as pa
import population_households as ph
import reconcile_population as rp


def fresh(population):
    root = population.resolve(strict=True)
    if any((p / "SHA256SUMS").exists() for p in (root, *root.parents)):
        raise ValueError("Refusing to change a sealed package")
    path = root / "people.sqlite"
    if (
        population.is_symlink()
        or path.is_symlink()
        or not path.is_file()
        or path.stat().st_nlink != 1
    ):
        raise ValueError("Expected a private P2 database")
    if (root / "access").exists():
        raise FileExistsError("Access results already exist")
    meta = json.loads((root / "summary.json").read_text())
    if (meta["edition"], meta["reference_sha256"], meta["parent_sha256"]) != (
        rp.VERSION,
        ph.G2,
        rp.P1,
    ):
        raise ValueError("Unexpected P2 parents")
    with closing(ph.open_db(path)) as db:
        if db.execute(
            "SELECT edition,parent,manifest_sha256 FROM scenario"
        ).fetchall() != [(rp.VERSION, "2026.8-G2", ph.G2)]:
            raise ValueError("Expected P2 doors on G2")
    return path


def hospitals(directory):
    summary = json.loads((directory / "summary.json").read_text())
    options = [
        r for r in ph.read_csv(directory / "sites.csv") if r["service"] == "hospitals"
    ]
    if (
        summary["g2_manifest"] != ph.G2
        or len(options) != 14
        or len({r["site_id"] for r in options}) != 14
        or any(
            r["stop_id"] != (r["site_id"] if r["door_id"] else r["place_id"])
            for r in options
        )
    ):
        raise ValueError("Expected fourteen official hospitals on G2")
    return [
        Target(id=r["site_id"], stop=r["stop_id"], door=r["door_id"]) for r in options
    ]


def journeys(home, targets):
    """Use I1's edge fractions for mixed travel and G2's walk-only edge costs."""
    sites, values = {}, {}
    for season in ("dry", "rainy"):
        mixed = Search(home.network, targets, season)
        values[season], ids = mixed.all(home)
        if min(ids) < 0:
            raise ValueError("Unexpected unreachable mixed route")
        sites[season] = [mixed.ids[i] for i in ids]
        closed = Search(home.network, targets, season, closed=(SUSPENDED,))
        values[season + "_pyr"], _ = closed.all(home)
        labels, _ = home.network._search([t.stop for t in targets], "walk", season, ())
        foot = [None] * len(home.ids)
        for key, section in home.sections.items():
            edge = home.network.edges[key]
            for i in range(section.start, section.stop):
                t, _ = join(edge, home.fraction[i], season + "_walk_min", labels)
                if t is not None:
                    foot[i] = t + home.walk[season][i]
        values[season + "_foot"] = foot
    for i, door in enumerate(home.ids):
        yield (
            sites["dry"][i],
            sites["rainy"][i],
            *(
                None if x is None or math.isinf(x) else float(x)
                for x in (values[k][i] for k in pa.MODES)
            ),
            str(door),
            str(home.places[i]),
            int(home.people[i]),
            int(home.homes[i]),
        )


def check(directory, total, places):
    """Check each published threshold against the independent directory aggregation."""

    def observed(row, season):
        return (
            row["residents"],
            row[season + "60"],
            row[season + "120"],
            row[season + "_cut"],
        )

    for file, expected in (
        ("national", [("", total)]),
        ("places", [(r["place_id"], r) for r in places]),
    ):
        actual = {
            (pid, s): observed(r, s) for pid, r in expected for s in ("dry", "rainy")
        }
        for r in ph.read_csv(directory / f"access/{file}.csv"):
            if r["service"] == "hospitals" and r["case"] == "official":
                key = r.get("place_id", ""), r["season"]
                if actual.pop(key, None) != tuple(
                    int(r[f])
                    for f in ("residents", "within60", "within120", "unreachable")
                ):
                    raise ValueError(f"Directory {file} discrepancy at {key}")
        if actual:
            raise ValueError(f"Missing {file} hospital rows")


def build(reference, directory, population):
    path = fresh(population)
    rp.check_source(reference, ph.G2, ["solmara.gpkg", "walks/effective.csv.gz"])
    targets = hospitals(directory)
    home = Homes(reference)
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT edition FROM scenario").fetchall() != [(rp.VERSION,)]:
            raise ValueError("Expected a P2 database")
        fields = ["dry_site", "rainy_site", *pa.MODES.values()]
        changed = db.executemany(
            "UPDATE doors SET "
            + ",".join(f + "=?" for f in fields)
            + " WHERE door_id=? AND place_id=? AND residents=? AND households=?",
            journeys(home, targets),
        )
        if changed.rowcount != 251817 or db.execute(
            "SELECT COUNT(*) FROM doors"
        ).fetchone() != (251817,):
            raise ValueError("G2 occupancy mismatch")
        if db.execute(
            "SELECT 1 FROM doors WHERE rainy_hospital_min<dry_hospital_min LIMIT 1"
        ).fetchone():
            raise ValueError("Unexpected seasonal reversal")
        rows = pa.cross_tab(db)
        places = [
            dict(place_id=pid, **pa.aggregate(g))
            for pid, g in groupby(rows, itemgetter("place_id"))
        ]
        total = pa.aggregate(rows)
        check(directory, total, places)
        summary = dict(
            all=total,
            age_bands={
                b: pa.aggregate(r for r in rows if r["age_band"] == b) for b in pa.BANDS
            },
            levels_cm=list(pa.LEVELS),
            mode_columns=pa.MODES,
            coast_zero="Unreached through +300 cm",
            unit="Residents by A4 entrance. G2 routes to 14 official hospitals using five service stops and eight settlement proxies. Shared stops use the first site ID. C3 coastal screen at building, no change to links or speeds.",
        )
        with TemporaryDirectory(dir=population) as temp:
            folder = Path(temp) / "access"
            folder.mkdir()
            ph.write_csv(folder / "cells.csv", rows)
            ph.write_csv(folder / "places.csv", places)
            ph.write_json(folder / "summary.json", summary)
            folder.rename(population / "access")
    return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("reference", "directory", "population"):
        parser.add_argument(arg, type=Path)
    print(build(**vars(parser.parse_args())))
