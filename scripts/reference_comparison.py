"""Pair the two layouts on stable door IDs and report gains and losses separately."""

import argparse
from contextlib import closing
import csv
import gzip
from pathlib import Path
import shutil
import sqlite3

DATA = Path(__file__).resolve().parents[1] / "data"
FIELD = DATA / "field"
GROWTH = DATA / "growth/national"
SEASONS = ("dry", "rainy")


def within(minutes):
    return bool(minutes) and float(minutes) <= 60


def check_key(previous, current):
    for name in ("door_id", "walk_id", "place_id", "residents", "households"):
        if previous[name] != current[name]:
            raise ValueError(f"Door comparison must match on {name}")


def records(path, level=None):
    with path.open(newline="") as stream:
        return {
            r["place_id"]: r
            for r in csv.DictReader(stream)
            if level is None or r["level_cm"] == level
        }


def comparison(folder):
    places = records(GROWTH / "settlements.csv")
    labels = {}
    with closing(
        sqlite3.connect(
            (folder / "addresses/addresses.gpkg").resolve().as_uri() + "?mode=ro",
            uri=True,
        )
    ) as db:
        db.execute(
            "attach ? as old",
            ((FIELD / "addresses/addresses.gpkg").as_uri() + "?mode=ro",),
        )
        labels.update(
            db.execute("""select d.place_id,sum(d.label<>a.label)
           from main.doors d join old.doors a using(id,place_id) group by d.place_id""")
        )
    result = {}
    for key, p in places.items():
        row = {
            k: p[k]
            for k in (
                "place_id",
                "name",
                "postcode",
                "residents",
                "households",
                "doors",
                "moved_yards",
            )
        }
        row["changed_labels"] = labels[key]
        row["changed_edges"] = 0
        for season in SEASONS:
            for status in ("field", "g2", "gained", "lost"):
                row[season + "_" + status] = 0
        result[key] = row
    with (
        gzip.open(FIELD / "walks/effective.csv.gz", "rt") as old,
        gzip.open(folder / "walks/effective.csv.gz", "rt") as new,
    ):
        for a, b in zip(csv.DictReader(old), csv.DictReader(new), strict=True):
            check_key(a, b)
            row = result[a["place_id"]]
            row["changed_edges"] += int(a["edge_id"] != b["edge_id"])
            people = int(a["residents"])
            for season in SEASONS:
                key = season + "_hospital_min"
                before, after = within(a[key]), within(b[key])
                row[season + "_field"] += people * before
                row[season + "_g2"] += people * after
                row[season + "_gained"] += people * (after and not before)
                row[season + "_lost"] += people * (before and not after)
    for name, root in (("field", FIELD), ("g2", folder)):
        counts = records(root / "walks/places.csv")
        coast = records(root / "climate/coast/places.csv", "100")
        for key, row in result.items():
            if any(
                row[s + "_" + name] != int(counts[key][s + "_within_hour"])
                for s in SEASONS
            ):
                raise ValueError(f"Check rounding or edition of {key}")
            row["coast_1m_" + name] = int(coast[key]["home_residents"])
    return list(result.values())


def build(folder):
    rows = comparison(folder)
    with (folder / "comparison.csv").open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    for name in (
        "phases.csv",
        "floor-review.csv",
        "orvan-nights.csv",
        "orvan-gardens.csv",
    ):
        with (GROWTH / name).open("rb") as src, (folder / name).open("xb") as dst:
            shutil.copyfileobj(src, dst)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    build(cli.parse_args().folder.resolve())
