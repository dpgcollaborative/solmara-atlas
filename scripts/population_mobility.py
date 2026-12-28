"""Count P1 residents by age and M1 opening-scenario access class, one pilot at a time."""

import argparse
from collections import defaultdict
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3

from population_verify import DATE, G2, SEED, VERSION, database, digest, require

M1 = "2bcc6592bce01bf7bef0b7a30c14bf493798a2b0908eb2f30ba0e8807f8035a4"
BANDS = ("0-4", "5", "6-11", "12-17", "18-64", "65+")
DOORS = """
    SELECT d.door_id, d.building_id, d.households, d.residents,
           count(DISTINCT h.household_id), sum(age_years<5), sum(age_years=5),
           sum(age_years BETWEEN 6 AND 11), sum(age_years BETWEEN 12 AND 17),
           sum(age_years BETWEEN 18 AND 64), sum(age_years>=65)
    FROM doors d
    JOIN households h USING(place_id,door_id,building_id)
    JOIN members m USING(household_id)
    WHERE d.place_id=? GROUP BY d.door_id
"""


def check_scenario(db):
    identity = db.execute(
        "SELECT edition,parent,manifest_sha256,as_of,seed FROM scenario"
    ).fetchall()
    require(identity == [(VERSION, "2026.8-G2", G2, DATE, SEED)], "P1 scenario")


def pilot(db, place, doors):
    name, homes, residents = db.execute(
        "SELECT name,households,residents FROM places WHERE place_id=?", (place,)
    ).fetchone()
    scenarios = {(int(r["target"]), r["profile"], r["weather"]) for r in doors.values()}
    require(len(scenarios) == 1, f"opening scenario for {place}")
    target, profile, weather = scenarios.pop()
    occupied = {}
    for door, building, h, n, count, *ages in db.execute(DOORS, (place,)):
        require((count, sum(ages)) == (h, n), f"P1 member counts for {door}")
        occupied[door] = building, h, n, ages

    transitions = {}
    empty = 0
    for door, r in doors.items():
        h, n = int(r["households"]), int(r["residents"])
        if door not in occupied:
            # P1 contains occupied entrances only. M1 can include destinations.
            require(h == n == 0, f"missing occupied door {door}")
            empty += 1
            continue
        building, households, people, ages = occupied.pop(door)
        require(
            (building, households, people) == (r["building_id"], h, n),
            f"building or counts for {door}",
        )
        a, b = r["today"], r["proposal"]
        row = transitions.setdefault(
            (a, b),
            dict(
                today=a,
                proposal=b,
                changed=a != b,
                residents=0,
                ages=dict.fromkeys(BANDS, 0),
            ),
        )
        row["residents"] += n
        for band, number in zip(BANDS, ages, strict=True):
            row["ages"][band] += number
    require(not occupied, f"missing M1 doors in {place}")
    require(
        sum(int(r["households"]) for r in doors.values()) == homes
        and sum(r["residents"] for r in transitions.values()) == residents,
        f"pilot totals in {place}",
    )
    return dict(
        place_id=place,
        name=name,
        target=target,
        profile=profile,
        weather=weather,
        doors=len(doors),
        empty_doors=empty,
        households=homes,
        residents=residents,
        transitions=list(transitions.values()),
    )


def aggregate(db, places, rows):
    groups = defaultdict(dict)
    seen = set()
    for r in rows:
        door = r["door_id"]
        require(door not in seen, f"duplicate door {door}")
        seen.add(door)
        groups[r["place_id"]][door] = r
    require(set(groups) == set(places), "pilot coverage")
    return [pilot(db, p, groups[p]) for p in places]


def report(population, mobility):
    require(digest(mobility / "SHA256SUMS") == M1, "M1 release")
    for folder, files in (
        (population, ["people.sqlite"]),
        (mobility, ["doors.csv", "edition.json"]),
    ):
        manifest = (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        for filename in files:
            require(f"{digest(folder / filename)}  {filename}" in manifest, filename)
    info = json.loads((mobility / "edition.json").read_text(encoding="utf-8"))
    require(
        (info["edition"], info["parent"], info["manifest_sha256"])
        == ("2026.8-M1", "2026.8-G2", G2),
        "M1 edition",
    )
    with closing(database(population / "people.sqlite")) as db:
        check_scenario(db)
        with (mobility / "doors.csv").open(newline="", encoding="utf-8") as f:
            pilots = aggregate(db, info["pilots"], csv.DictReader(f))
    return dict(
        population=VERSION,
        as_of=DATE,
        mobility=info["edition"],
        parent=info["parent"],
        manifest_sha256=G2,
        scope="Each pilot tests one profile at every door. Read pilots separately. "
        "Changed includes unresolved transitions and excludes time-only changes. "
        "Age describes residents only. No travel ability or disability is inferred.",
        pilots=pilots,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("population", type=Path)
    parser.add_argument("mobility", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.population, args.mobility), indent=2))
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.error(str(error))
