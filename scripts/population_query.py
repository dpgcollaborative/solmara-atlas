"""Count synthetic P1 residents by modelled time from home to hospital."""

import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3


EDITION = "2026.8-P1"
PARENT = "2026.8-G2"
MANIFEST = "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b"
LEVELS = (25, 50, 100, 200, 300)
SEASONS = ("dry", "rainy")
MODES = ("mixed", "foot", "suspended")
PLACES = """SELECT place_id FROM places
            WHERE :area IN ('XS', province_code, district_code, commune_code, place_id)"""

# One row per member. A shared door supplies the same time to several households.
COUNTS = f"""
    WITH cohort AS (
        SELECT d.door_id, d.coast_code BETWEEN 1 AND :level AS coastal,
            CASE :route
                WHEN 'dry_mixed' THEN dry_hospital_min
                WHEN 'rainy_mixed' THEN rainy_hospital_min
                WHEN 'dry_foot' THEN dry_foot_min
                WHEN 'rainy_foot' THEN rainy_foot_min
                WHEN 'dry_suspended' THEN dry_suspended_min
                WHEN 'rainy_suspended' THEN rainy_suspended_min
            END AS travel
        FROM households h JOIN members m USING(household_id)
        LEFT JOIN doors d USING(door_id, building_id, place_id)
        WHERE h.place_id IN ({PLACES}) AND m.age_years BETWEEN :young AND :old
    )
    SELECT coastal, count(*), count(door_id),
        count(CASE WHEN travel <= :minutes THEN 1 END),
        count(CASE WHEN travel > :minutes THEN 1 END),
        count(*) - count(travel)
    FROM cohort GROUP BY coastal
"""


def query(
    folder,
    *,
    area="XS",
    min_age=0,
    max_age=None,
    season="rainy",
    mode="mixed",
    minutes=60,
    water_cm=None,
):
    """Return counts and, optionally, the subset in C3 coastal cells at this level."""
    if type(min_age) is not int or not 0 <= min_age <= 100:
        raise ValueError(
            "Minimum age must be 0 to 100. Age 100 includes everyone older."
        )
    if max_age is not None and (
        type(max_age) is not int or not min_age <= max_age < 100
    ):
        raise ValueError(
            "Maximum age must be at least the minimum and at most 99. Omit for 100+."
        )
    if season not in SEASONS or mode not in MODES:
        raise ValueError("Unknown season or mode")
    if not math.isfinite(minutes) or minutes < 0:
        raise ValueError("Minutes must be finite and nonnegative")
    if water_cm is not None and water_cm not in LEVELS:
        raise ValueError(f"Choose a C3 level in cm from {LEVELS}")

    params = dict(
        area=area,
        young=min_age,
        old=100 if max_age is None else max_age,
        minutes=minutes,
        route=f"{season}_{mode}",
        level=0 if water_cm is None else LEVELS.index(water_cm) + 1,
    )
    counts = dict(residents=0, within=0, over=0, unreachable=0)
    coastal = None if water_cm is None else counts.copy()
    uri = (Path(folder) / "people.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        identity = db.execute(
            "SELECT edition,parent,manifest_sha256,as_of,seed FROM scenario"
        ).fetchall()
        if identity != [(EDITION, PARENT, MANIFEST, "2026-01-01", 2026)]:
            raise ValueError("Unexpected P1 scenario or G2 parent")
        if not db.execute(PLACES, params).fetchone():
            raise ValueError(
                "Unknown area. Use XS, an administrative code or a place ID."
            )
        for exposed, n, linked, within, over, cut in db.execute(COUNTS, params):
            if linked != n:
                raise ValueError("Missing or mismatched home entrance")
            group = dict(residents=n, within=within, over=over, unreachable=cut)
            for key, value in group.items():
                counts[key] += value
            if exposed:
                coastal = group
    return dict(
        edition=EDITION,
        parent=PARENT,
        as_of=identity[0][3],
        area=area,
        min_age=min_age,
        max_age=max_age,
        season=season,
        mode=mode,
        minutes=minutes,
        water_cm=water_cm,
        counts=counts,
        coastal=coastal,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path, help="P1 folder containing people.sqlite")
    parser.add_argument(
        "--area",
        default="XS",
        help="XS (default), province, district, commune code or place ID",
    )
    parser.add_argument(
        "--min-age",
        type=int,
        default=0,
        help="Inclusive, 0 by default. Use 100 for 100+.",
    )
    parser.add_argument(
        "--max-age", type=int, help="Inclusive up to 99. Omit for no upper limit."
    )
    parser.add_argument(
        "--season", choices=SEASONS, default="rainy", help="Default rainy"
    )
    parser.add_argument(
        "--mode",
        choices=MODES,
        default="mixed",
        help="Mixed (default), foot only or mixed with the Pyr ferry suspended",
    )
    parser.add_argument(
        "--minutes",
        type=float,
        default=60,
        help="Inclusive hospital travel limit, default 60",
    )
    parser.add_argument(
        "--water-cm",
        type=int,
        choices=LEVELS,
        help="Also count residents in C3 coastal cells at this level",
    )
    try:
        print(json.dumps(query(**vars(parser.parse_args())), indent=2))
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
