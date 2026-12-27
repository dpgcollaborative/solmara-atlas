"""Check a downloaded P1 directory with Python alone, without opening GIS software."""

from collections import Counter
from contextlib import closing
import csv
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import zipfile


G2 = "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b"
VERSION = "2026.8-P1"
TOTAL = 1318200
HOMES = 313233
DATE = "2026-01-01"
SEED = 2026
REQUIRED = {
    "population.json",
    "Population.html",
    "Population.qgz",
    "Population.gpkg",
    "people.sqlite",
    "places.csv",
    "ages.csv",
    "controls.json",
    "README.md",
    "verify_population.py",
    "query_population.py",
    "areas.csv",
    "access/cells.csv",
    "registration/places.csv",
    "registration/queue.csv",
    "schools/places.csv",
    "schools/access.csv",
    "inventory/district_supply.csv",
    "inventory/sites.csv",
    "operations/calendar.csv",
    "operations/totals.csv",
    "operations/payments.csv",
    "events/timeline.csv",
    "events/numbering.csv",
    "sensitivity/runs.csv",
}


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def products(root):
    paths = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(f"Unexpected link {name}")
        if path.is_file() and name != "SHA256SUMS" and path.name != ".DS_Store":
            paths[name] = digest(path)
    return paths


def manifest(entries):
    return "".join(f"{h}  {name}\n" for name, h in sorted(entries.items())).encode()


def check_hashes(root):
    actual = products(root)
    if (root / "SHA256SUMS").read_bytes() != manifest(actual):
        raise ValueError("P1 manifest mismatch. Restore a fresh extracted copy.")
    return actual


def check_identity(record):
    parent = record["parent"]
    if (
        record["edition"],
        record["as_of"],
        record["seed"],
        parent["edition"],
        parent["manifest_sha256"],
        parent["addresses"],
        parent["housing"],
        parent["climate"],
        parent["sites"],
    ) != (
        VERSION,
        DATE,
        SEED,
        "2026.8-G2",
        G2,
        "2026.8-A4",
        "2026.8-H3",
        "2026.8-C3",
        "2026.8-S1",
    ):
        raise ValueError("Unexpected scenario or parent identity")


def require(ok, what):
    if not ok:
        raise ValueError("Check " + what)


def database(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def geography(root, place):
    with closing(database(root / "Population.gpkg")) as db:
        require(
            db.execute("pragma integrity_check").fetchall() == [("ok",)], "GeoPackage"
        )
        for table, count in (
            ("places", 415),
            ("communes", 66),
            ("districts", 12),
            ("provinces", 4),
        ):
            record = db.execute(
                f"select count(*),sum(residents),sum(households),count(geom) from {table}"
            ).fetchone()
            require(record == (count, TOTAL, HOMES, count), f"geography in {table}")
        actual = {
            k: (n, h)
            for k, n, h in db.execute(
                "select place_id,residents,households from places"
            )
        }
        require(actual == place, "GeoPackage place counts")
    with zipfile.ZipFile(root / "Population.qgz") as project:
        require(
            any(f.endswith(".qgs") for f in project.namelist())
            and project.testzip() is None,
            "QGIS project",
        )


def residence(root, place, age):
    with closing(database(root / "people.sqlite")) as db:
        require(
            db.execute("pragma integrity_check").fetchall() == [("ok",)],
            "household database",
        )
        require(
            not db.execute("pragma foreign_key_check").fetchall(),
            "member and place links",
        )
        require(
            db.execute(
                "select edition,as_of,manifest_sha256,seed from scenario"
            ).fetchall()
            == [(VERSION, DATE, G2, SEED)],
            "database origin",
        )
        require(
            db.execute("select count(*),count(story_id) from members").fetchone()
            == (TOTAL, 24),
            "baseline people",
        )
        hist = dict(db.execute("select age_years,count(*) from members group by 1"))
        require(hist == dict(enumerate(age)), "national ages")
        groups = {
            k: (n, h)
            for k, n, h in db.execute(
                "select place_id,sum(residents),count(*) from households group by 1"
            )
        }
        require(groups == place, "usual residence")
        require(
            db.execute(
                "select count(*),sum(residents),sum(households),count(distinct walk_id) from doors"
            ).fetchone()
            == (251817, TOTAL, HOMES, 251817),
            "occupied doors",
        )
        require(
            not db.execute("""select 1 from households h left join doors d using(door_id,building_id,place_id)
            group by h.door_id having d.place_id is null or sum(h.residents)<>d.residents or count(*)<>d.households limit 1""").fetchone(),
            "walk links",
        )
        require(
            db.execute("""select sum(residents*(dry_hospital_min<=60)),sum(residents*(rainy_hospital_min<=60)),
              sum(residents*(coast_code between 1 and 3)) from doors""").fetchone()
            == (812756, 539177, 32943),
            "parent travel and exposure",
        )


def verify(root):
    entries = check_hashes(root)
    require(REQUIRED <= entries.keys(), "missing P1 files")
    record = json.loads((root / "population.json").read_text(encoding="utf-8"))
    check_identity(record)
    require(
        record["files"] == {k: v for k, v in entries.items() if k != "population.json"},
        "file inventory",
    )
    controls = json.loads((root / "controls.json").read_text(encoding="utf-8"))
    age = controls["age_targets"]
    require(
        len(age) == 101
        and sum(age) == TOTAL
        and record["inputs"]["data/population-inputs/profile.json"]
        == entries["controls.json"],
        "national controls",
    )
    raw = rows(root / "places.csv")
    place = {r["place_id"]: (int(r["residents"]), int(r["households"])) for r in raw}
    require(len(raw) == len(place) == 415, "settlement keys")
    geography(root, place)
    residence(root, place, age)
    count = Counter()
    for r in rows(root / "access/cells.csv"):
        count[r["place_id"]] += int(r["residents"])
    require(count == {k: v[0] for k, v in place.items()}, "access cell totals")
    for folder in ("schools", "registration", "access", "sensitivity"):
        ps = rows(root / folder / "places.csv")
        require(
            len(ps) == 415 and {r["place_id"] for r in ps} == place.keys(),
            folder + " geography",
        )
    require(len(rows(root / "events/timeline.csv")) == 48, "case timeline")
    require(len(rows(root / "sensitivity/runs.csv")) == 10488, "sensitivity variants")
    require(len(rows(root / "operations/totals.csv")) == 128, "outreach scenarios")
    return len(entries)


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
    print(
        f"{VERSION} · {verify(path)} files · {TOTAL:,} residents · {HOMES:,} households verified"
    )
