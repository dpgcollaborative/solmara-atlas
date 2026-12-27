"""Build a synthetic age scenario at each usual residence in the selected G2 reference."""

import argparse
from collections import defaultdict, Counter
from contextlib import closing
import csv
from datetime import date
import json
from pathlib import Path
import sqlite3

import population_ages
import population_profile
import reference_release

ROOT = population_profile.ROOT
COUNTRY = ROOT / "data/country"
DATE = date(2026, 1, 1)
SEED = 2026
VERSION = "2026.8-P1"
G2 = "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b"
URBAN = {"port-city", "market-town", "town"}


def selected():
    ref = reference_release.resolve()
    if reference_release.digest(ref / "SHA256SUMS") != G2:
        raise ValueError("This scenario requires the original G2 reference")
    return ref


def open_db(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as fp:
        yield from csv.DictReader(fp)


def write_csv(path, rows):
    rows = iter(rows)
    first = next(rows)
    with path.open("x", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=first.keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(rows)


def write_json(path, record):
    with path.open("x", encoding="utf-8") as fp:
        json.dump(
            record, fp, allow_nan=False, indent=2, ensure_ascii=False, sort_keys=True
        )
        fp.write("\n")


def attained(born, day=DATE):
    if born > day:
        raise ValueError("A future birth cannot enter the baseline")
    return day.year - born.year - int((day.month, day.day) < (born.month, born.day))


def measures(ages):
    total = Counter(ages)
    return counts([total[i] for i in range(101)])


def counts(hist):
    return dict(
        age0_4=sum(hist[:5]),
        age6_11=sum(hist[6:12]),
        age12_14=sum(hist[12:15]),
        age15_17=sum(hist[15:18]),
        age12_17=sum(hist[12:18]),
        age0_17=sum(hist[:18]),
        age18_plus=sum(hist[18:]),
        age65_plus=sum(hist[65:]),
    )


def stories():
    ids = defaultdict(list)
    named = defaultdict(list)
    for r in sorted(read_csv(COUNTRY / "people.csv"), key=lambda x: x["id"]):
        h = r["householdId"]
        named[h].append(attained(date.fromisoformat(r["birthDate"])))
        ids[h].append(r["id"])
    homes = {r["id"]: r["settlementId"] for r in read_csv(COUNTRY / "households.csv")}
    if (
        len(homes) != 9
        or ids.keys() != homes.keys()
        or len({p for ids_h in ids.values() for p in ids_h}) != 24
    ):
        raise ValueError("Unexpected set of authored families")
    return dict(ids), dict(named), homes


def snapshot(ref):
    """IDs anchor households. One unit or door can serve several families."""
    with closing(open_db(ref / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        places = {
            r["place_id"]: dict(r) | dict(urban=int(r["place_type"] in URBAN))
            for r in db.execute("""SELECT place_id,name,place_type,zone,commune_code,commune_name,district_code,district_name,
          province_code,province_name,residents,households FROM places ORDER BY place_id""")
        }
    with closing(open_db(ref / "addresses/addresses.gpkg")) as db:
        rows = db.execute(
            """SELECT o.household_id,d.place_id,o.residents,o.unit_id,d.door_id,d.building_id,o.source
                FROM occupancy o JOIN address_units u ON o.unit_id=u.id AND u.kind='dwelling'
                JOIN (SELECT id door_id,building_id,place_id FROM doors) d ON u.door_id=d.door_id
                WHERE (o.valid_from IS NULL OR o.valid_from<=?) AND (o.valid_to IS NULL OR o.valid_to>?)
                ORDER BY o.household_id""",
            (DATE.isoformat(), DATE.isoformat()),
        ).fetchall()
    if (
        len(places) != 415
        or len(rows) != 313233
        or len(set(r[0] for r in rows)) != len(rows)
    ):
        raise ValueError("Unexpected set of households or places")
    if len({r[3] for r in rows}) != 309763 or len({r[4] for r in rows}) != 251817:
        raise ValueError("Unexpected number of occupied dwellings or entrances")
    return places, rows


def cohort_inputs(places, rows):
    ids, named, fixed = stories()
    if {(h, p, n) for h, p, n, *_, source in rows if source == "story"} != {
        (h, p, len(named[h])) for h, p in fixed.items()
    }:
        raise ValueError("Story residence or household size differs from A4")
    return [(h, p, places[p]["zone"], n) for h, p, n, *_ in rows], named, ids


def summaries(places, homes, ages):
    hist = {key: [0] * 101 for key in places}
    households = defaultdict(Counter)
    for h, key, _, n in homes:
        group = ages[h]
        if len(group) != n or max(group) < 18:
            raise ValueError(f"Unmatched residents or no adult in {h}")
        for age in group:
            hist[key][age] += 1
        stats = households[key]
        stats["n"] += 1
        stats["alone"] += int(n == 1)
        stats["alone65"] += int(n == 1 and group[0] >= 65)
        stats["children"] += int(min(group) < 18)
        stats["shared"] += int(min(group) < 18 and max(group) >= 65)
        stats["older"] += int(max(group) >= 65)
    profiles = []
    for key, p in places.items():
        stats = households[key]
        if sum(hist[key]) != p["residents"] or stats["n"] != p["households"]:
            raise ValueError(f"Place totals do not reconcile for {key}")
        profiles.append(
            p
            | counts(hist[key])
            | dict(
                living_alone=stats["alone"],
                alone65=stats["alone65"],
                homes_with_children=stats["children"],
                homes_with_older=stats["older"],
                homes_both=stats["shared"],
            )
        )
    return profiles, hist


def database(db, rows, ids, ages, profiles):
    db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE places(place_id TEXT PRIMARY KEY, name TEXT NOT NULL, zone TEXT NOT NULL,
            district_code TEXT NOT NULL, commune_code TEXT NOT NULL, province_code TEXT NOT NULL,
            residents INTEGER NOT NULL, households INTEGER NOT NULL) WITHOUT ROWID;
        CREATE TABLE households(household_id TEXT PRIMARY KEY, place_id TEXT NOT NULL REFERENCES places,
           residents INTEGER NOT NULL CHECK(residents>0),unit_id TEXT NOT NULL,door_id TEXT NOT NULL,building_id TEXT NOT NULL,
           source TEXT NOT NULL CHECK (source in ('story','modelled'))) WITHOUT ROWID;
        CREATE TABLE members(household_id TEXT NOT NULL REFERENCES households, member_no INTEGER NOT NULL CHECK(member_no>0),
           age_years INTEGER NOT NULL CHECK(age_years BETWEEN 0 AND 100), story_id TEXT,
           PRIMARY KEY(household_id,member_no)) WITHOUT ROWID;
        CREATE UNIQUE INDEX fixed_person ON members(story_id) WHERE story_id IS NOT NULL;
        CREATE TABLE scenario(edition TEXT PRIMARY KEY, parent TEXT NOT NULL, manifest_sha256 TEXT NOT NULL, as_of TEXT NOT NULL,
           seed INTEGER NOT NULL, age_definition TEXT NOT NULL, key_scope TEXT NOT NULL);
    """)
    db.execute(
        "INSERT INTO scenario VALUES(?,?,?,?,?,?,?)",
        (
            VERSION,
            "2026.8-G2",
            G2,
            DATE.isoformat(),
            SEED,
            "Attained at baseline, 100 means age 100 or above.",
            "An anonymous member number indexes this household in this realization only. No kinship or identity link.",
        ),
    )
    db.executemany(
        "INSERT INTO places VALUES(:place_id,:name,:zone,:district_code,:commune_code,:province_code,:residents,:households)",
        profiles,
    )
    db.executemany("INSERT INTO households VALUES(?,?,?,?,?,?,?)", rows)
    db.executemany(
        "INSERT INTO members VALUES(?,?,?,?)",
        (
            (h, i + 1, a, ids[h][i] if h in ids else None)
            for h, *_ in rows
            for i, a in enumerate(ages[h])
        ),
    )
    for col in ("door_id", "place_id", "unit_id"):
        db.execute(f"CREATE INDEX by_{col} ON households({col})")


def build(ref, out, controls):
    if (out / "people.sqlite").exists() or out.resolve().is_relative_to(ROOT / "data"):
        raise FileExistsError("Use a fresh staging directory outside data")
    out.mkdir(exist_ok=True, parents=True)
    places, rows = snapshot(ref)
    homes, named, ids = cohort_inputs(places, rows)
    ages = population_ages.allocate(homes, named, controls, SEED)
    profiles, hist = summaries(places, homes, ages)
    if list(map(sum, zip(*hist.values(), strict=True))) != controls["age_targets"]:
        raise ValueError("National age distribution not recovered")
    write_csv(out / "places.csv", profiles)
    write_csv(
        out / "ages.csv",
        (
            dict(place_id=k, age_years=i, residents=n)
            for k, row in hist.items()
            for i, n in enumerate(row)
        ),
    )
    with closing(sqlite3.connect(out / "people.sqlite")) as db, db:
        database(db, rows, ids, ages, profiles)
    return dict(
        places=len(places),
        households=len(rows),
        residents=sum(controls["age_targets"]),
        authored=sum(map(len, ids.values())),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    print(build(selected(), cli.parse_args().out, population_profile.load()))
