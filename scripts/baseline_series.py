"""Separate annual estimates, the January population and a small dated replay."""

from collections import Counter
from contextlib import closing
from datetime import date
from itertools import groupby
import re

from population_households import open_db, read_csv, write_csv, write_json
from reconcile_population import check_source
from reconcile_verify import PARENTS
from baseline_sources import P2

DAY = "2026-01-01"
EDITIONS = ("2026.8-P1", "2026.8-P2")
REPLAY = "QUAY-01"


def key(edition, household, member):
    """Snapshot key only. Never infer identity from household membership."""
    if edition not in EDITIONS or not re.fullmatch(r"HH-[0-9]{7}", household):
        raise ValueError("Invalid snapshot series or household")
    if type(member) is not int or member < 1:
        raise ValueError("Invalid member number")
    return f"{edition}/{DAY}/{household}/{member}"


def require_series(token, edition):
    parts = token.split("/")
    if (
        len(parts) != 4
        or parts[:2] != [edition, DAY]
        or token != key(edition, parts[2], int(parts[3]))
    ):
        raise ValueError("Member belongs to another snapshot series")
    return parts[2], int(parts[3])


def enumerate_rows(data, edition=EDITIONS[1]):
    """Stream import-ready source keys. Call from an already verified parent."""
    if edition not in EDITIONS:
        raise ValueError("Unknown snapshot series")
    source = data if edition == EDITIONS[0] else data / "reconciled"
    with closing(open_db(source / "population/people.sqlite")) as db:
        if db.execute("select edition, as_of from scenario").fetchall() != [
            (edition, DAY)
        ]:
            raise ValueError("Unexpected snapshot")
        for hh, n, age, story in db.execute(
            "select household_id,member_no,age_years,story_id from members order by 1,2"
        ):
            yield dict(
                source_key=key(edition, hh, n), age_at_opening=age, story_id=story or ""
            )


def compare(data):
    stats = Counter()
    stories = []
    with closing(open_db(data / "reconciled/population/people.sqlite")) as db:
        db.execute(
            "attach database ? as prior",
            ((data / "population/people.sqlite").resolve().as_uri() + "?mode=ro",),
        )
        if db.execute(
            "select edition,as_of from prior.scenario union all select edition,as_of from main.scenario"
        ).fetchall() != [(e, DAY) for e in EDITIONS]:
            raise ValueError("Incompatible opening dates or editions")
        rows = db.execute("""select a.household_id,a.member_no,a.age_years,b.age_years,a.story_id,b.story_id
                   from main.members a join prior.members b using(household_id,member_no)
                   order by 1,2""")
        for hh, group in groupby(rows, lambda r: r[0]):
            children = adults = 0
            net = Counter()
            for _, n, new, old, story, previous in group:
                stats["paired_rows"] += 1
                stats["age_diff"] += new != old
                stats["adult_diff"] += (new >= 18) != (old >= 18)
                stats["older_diff"] += (new >= 65) != (old >= 65)
                children += new < 18
                adults += new >= 18
                net[new] += 1
                net[old] -= 1
                if story or previous:
                    if not story or story != previous or old != new:
                        raise ValueError("Changed story anchor")
                    stories.append(
                        dict(
                            story_id=story,
                            age=new,
                            p1=key(EDITIONS[0], hh, n),
                            p2=key(EDITIONS[1], hh, n),
                        )
                    )
            stats["one_adult_four_minors"] += adults == 1 and children >= 4
            mismatch = sum(x for x in net.values() if x > 0)
            stats["minimum_mismatch"] += mismatch
            stats["households_affected"] += mismatch > 0
        totals = db.execute(
            "select (select count(*) from main.members),(select count(*) from prior.members)"
        ).fetchone()
        if (
            totals != (stats["paired_rows"],) * 2
            or len({s["story_id"] for s in stories}) != 24
        ):
            raise ValueError("Incomplete pairing")
    stats["named"] = len(stories)
    return dict(stats), stories


def cohorts(root):
    births = {
        (r["areaCode"], int(r["year"])): int(r["estimatedBirths"])
        for r in read_csv(root / "registers/country/population-by-year.csv")
    }
    counts = Counter()
    for r in read_csv(root / "population/area_age_sex.csv"):
        counts[r["areaCode"], r["ageBand"]] += int(r["residents"])
    for row in read_csv(root / "population/area_services.csv"):
        code = row["code"]
        for age, first, last in [
            ("0-4", 2021, 2025),
            ("5-9", 2016, 2020),
            ("10-14", 2011, 2015),
            ("0-17", 2008, 2025),
        ]:
            residents = int(row["age0_17"]) if age == "0-17" else counts[code, age]
            total = sum(births[code, y] for y in range(first, last + 1))
            yield dict(
                level=row["level"],
                code=code,
                name=row["name"],
                age=age,
                birth_year_first=first,
                birth_year_last=last,
                residents=residents,
                estimated_births=total,
                residual=residents - total,
                above_even_with_next_year=max(
                    0, residents - total - births[code, last + 1]
                ),
            )


def example(data):
    """Two neighbouring units at one entrance. Assign durable IDs only here."""
    rows = []
    with closing(open_db(data / "reconciled/population/people.sqlite")) as db:
        people = db.execute("""select household_id,member_no,age_years,unit_id,door_id
             from members join households using(household_id)
             where household_id in ('HH-1000076','HH-1000077') order by 1,2""")
        for i, (hh, n, age, unit, door) in enumerate(people, 1):
            rows.append(
                dict(
                    person=f"{REPLAY}/P{i:02d}",
                    source_key=key(EDITIONS[1], hh, n),
                    household=hh,
                    age_open=age,
                    unit=unit,
                    door=door,
                )
            )
    if len({r["door"] for r in rows}) != 1 or len(rows) != 11:
        raise ValueError("Check opening composition")
    # Same door, two units, same ages. This alternative never seeds a history.
    alt = [
        {k: v for k, v in r.items() if k not in ("source_key", "person")} for r in rows
    ]
    alt[2]["age_open"], alt[7]["age_open"] = alt[7]["age_open"], alt[2]["age_open"]
    for i, group in groupby(alt, lambda x: x["unit"]):
        ages = [r["age_open"] for r in group]
        if max(ages) - max(a for a in ages if a < 18) < 16 or (
            i == rows[0]["unit"] and sum(a < 18 for a in ages) != 4
        ):
            raise ValueError("Alternative violates the age constraints")
    if Counter(r["age_open"] for r in rows) != Counter(r["age_open"] for r in alt):
        raise ValueError("Changed the age distribution")
    units = [rows[0]["unit"], rows[-1]["unit"]]

    def event(
        eid, kind, effective, recorded, people, unit=None, household=None, corrects=None
    ):
        return dict(
            id=eid,
            series=REPLAY,
            kind=kind,
            effective="2026-" + effective,
            recorded="2026-" + recorded,
            people=[f"{REPLAY}/P{n:02d}" for n in people],
            unit=unit,
            household=household,
            corrects=corrects,
        )

    # Moves retain the original membership. The later split creates a new household.
    events = [
        event("E1", "move", "02-18", "02-19", range(1, 6), units[1]),
        event("E2", "move", "02-12", "02-25", range(1, 6), units[1], corrects="E1"),
        event("E3", "split", "03-01", "03-02", [3, 4], units[0], REPLAY + "/H3"),
        event("E4", "birth", "03-12", "04-08", [12], units[0], REPLAY + "/H3"),
        event("E5", "death", "04-12", "04-14", [6]),
    ]
    return rows, events, alt


def state(roster, events, valid, recorded):
    """What was reported by 'recorded' about the population on 'valid'?"""
    for day in (valid, recorded):
        if date.fromisoformat(day).isoformat() != day or day < DAY:
            raise ValueError("This series begins on 1 January 2026")
    if len({p["person"] for p in roster}) != len(roster) or len(
        {p["source_key"] for p in roster}
    ) != len(roster):
        raise ValueError("Duplicate opening series member")
    for p in roster:
        household, _ = require_series(p["source_key"], EDITIONS[1])
        if not p["person"].startswith(REPLAY + "/") or p["household"] != household:
            raise ValueError("Foreign opening series")
    units = {p["unit"] for p in roster}
    live = {p["person"]: dict(p) for p in roster}
    observed = {}
    for e in events:
        if (
            e["series"] != REPLAY
            or not e["people"]
            or any(not p.startswith(REPLAY + "/") for p in e["people"])
        ):
            raise ValueError("Foreign series")
        if not (
            date.fromisoformat(DAY)
            <= date.fromisoformat(e["effective"])
            <= date.fromisoformat(e["recorded"])
        ):
            raise ValueError("Invalid dates")
        if observed.setdefault(e["id"], e) != e:
            raise ValueError("conflicting duplicate observation")
    known = {k: e for k, e in observed.items() if e["recorded"] <= recorded}
    superseded = set()
    for e in known.values():
        prev = e["corrects"]
        if not prev:
            continue
        if (
            prev not in known
            or prev in superseded
            or known[prev]["recorded"] >= e["recorded"]
            or (known[prev]["people"], known[prev]["kind"]) != (e["people"], e["kind"])
        ):
            raise ValueError("Invalid correction")
        superseded.add(prev)
    deaths, births = 0, 0
    born = set(live)
    for k, e in sorted(known.items(), key=lambda x: (x[1]["effective"], x[0])):
        if k in superseded or e["effective"] > valid:
            continue
        for pid in e["people"]:
            kind = e["kind"]
            if kind == "death" and pid in live:
                live.pop(pid)
                deaths += 1
                continue
            if e["unit"] not in units:
                raise ValueError("Unknown dwelling unit")
            if kind == "birth" and pid not in born:
                live[pid] = dict(
                    person=pid,
                    age_open=None,
                    source_key=None,
                    household=e["household"],
                    unit=e["unit"],
                    door=roster[0]["door"],
                )
                births += 1
                born.add(pid)
            elif kind in ("move", "split") and pid in live:
                live[pid]["unit"] = e["unit"]
                if kind == "split":
                    live[pid]["household"] = e["household"]
            else:
                raise ValueError("Inconsistent life event")
    return dict(
        people=list(live.values()),
        births=births,
        deaths=deaths,
        vacant=sorted(units - {p["unit"] for p in live.values()}),
    )


def build(data, folder):
    root = data / "reconciled"
    check_source(data / "population", PARENTS["population"], ["people.sqlite"])
    check_source(
        root,
        P2,
        [
            "population/" + p
            for p in ("people.sqlite", "area_age_sex.csv", "area_services.csv")
        ]
        + ["registers/country/population-by-year.csv"],
    )
    out = folder / "population"
    out.mkdir()
    stats, stories = compare(data)
    table = list(cohorts(root))
    stats.update(
        as_of=DAY,
        editions=EDITIONS,
        alternative_same_entrance=True,
        communes_under18_excess=sum(
            r["level"] == "commune" and r["age"] == "0-17" and r["residual"] > 0
            for r in table
        ),
    )
    roster, events, alt = example(data)
    write_csv(out / "cohorts.csv", table)
    write_csv(out / "stories.csv", stories)
    write_csv(out / "alternative.csv", alt)
    snapshots = []
    for valid, recorded in [
        ("01-01", "01-01"),
        ("02-16", "02-16"),
        ("02-16", "02-25"),
        ("03-01", "03-02"),
        ("03-12", "03-20"),
        ("03-12", "04-08"),
        ("04-30", "04-30"),
    ]:
        v, r = "2026-" + valid, "2026-" + recorded
        snapshots.append(dict(valid=v, recorded=r, **state(roster, events, v, r)))
    write_json(
        out / "replay.json",
        dict(series=REPLAY, opening=roster, events=events, snapshots=snapshots),
    )
    write_json(out / "summary.json", stats)
    return stats
