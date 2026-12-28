"""Fit a new P2 allocation to published communes on the sealed G2 homes."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
from pathlib import Path
from random import Random
import sqlite3

import population_ages
import population_households as ph
import population_profile
from population_verify import digest

VERSION = "2026.8-P2"
P1 = "c80531499d261f941900c0b3e1e7dd3276d4780afefec58f318eba93da5c203f"
SEXES = ("male", "female")
LEVELS = ("country", "province", "district", "commune")
MEASURES = (
    *ph.counts([0] * 101),
    "living_alone",
    "alone65",
    "homes_with_children",
    "homes_with_older",
    "homes_both",
    *SEXES,
    "residents",
    "households",
)
INPUTS = (
    "population-by-age.csv",
    "population-by-year.csv",
    "age-bands.csv",
    "registration-coverage.csv",
    "households.csv",
    "people.csv",
)


def partition(columns, rows, reserved):
    """Fill exact integer row and column margins after setting aside named residents."""
    if sum(columns) != sum(rows):
        raise ValueError("Inconsistent age margins")
    result = [row[:] for row in reserved]
    capacity = [size - sum(row) for size, row in zip(rows, result, strict=True)]
    remaining = [
        n - sum(col) for n, col in zip(columns, zip(*result, strict=True), strict=True)
    ]
    if any(n < 0 for row in reserved for n in row) or min(*capacity, *remaining) < 0:
        raise ValueError("An age margin cannot fit the reserved residents")
    # Allocate single years against the remaining capacity of each commune.
    # Distribute the smallest cohorts first so sparse old ages are represented.
    for j in sorted(range(len(columns)), key=remaining.__getitem__):
        allocation = population_profile.apportion(remaining[j], capacity)
        for i, n in enumerate(allocation):
            result[i][j] += n
            capacity[i] -= n
    return result


def check_source(folder, seal, names):
    manifest = folder / "SHA256SUMS"
    if digest(manifest) != seal:
        raise ValueError(f"Unexpected parent edition at {folder}")
    expected = {
        name: h
        for h, name in (s.split("  ", 1) for s in manifest.read_text().splitlines())
    }
    for name in names:
        if digest(folder / name) != expected[name]:
            raise ValueError(f"Changed parent input {name}")


def codes(p):
    return ("XS", p["province_code"], p["district_code"], p["commune_code"])


def controls_by_area(country, controls, places):
    levels = {key: str(i) for p in places.values() for i, key in enumerate(codes(p))}
    bands = controls["age_sex"]["bands"]
    expected = {(key, s, b) for key in levels for s in SEXES for b in bands}
    table = {}
    for r in ph.read_csv(country / "population-by-age.csv"):
        k = r["areaCode"], r["sex"], r["ageBand"]
        n = int(r["residents"])
        if k not in expected or k in table or n < 0 or levels[k[0]] != r["admLevel"]:
            raise ValueError(f"Invalid age control {k}")
        table[k] = n
    if set(table) != expected:
        raise ValueError("Incomplete age controls")
    national = list(ph.read_csv(country / "age-bands.csv"))
    if [r["ageBand"] for r in national] != bands:
        raise ValueError("National age bands changed")
    for s in SEXES:
        if [int(r[s]) for r in national] != controls["age_sex"][s] or [
            table["XS", s, b] for b in bands
        ] != controls["age_sex"][s]:
            raise ValueError(f"National {s} totals differ from P1")
    return table


def fixed_families(db, country):
    people = list(ph.read_csv(country / "people.csv"))
    families = list(ph.read_csv(country / "households.csv"))
    known = {
        r["id"]: (r["householdId"], ph.attained(date.fromisoformat(r["birthDate"])))
        for r in people
    }
    homes = {r["id"]: r["settlementId"] for r in families}
    if (
        len(people) != 24
        or len(families) != 9
        or homes
        != dict(
            db.execute(
                "SELECT household_id,place_id FROM households WHERE source='story'"
            )
        )
    ):
        raise ValueError("Authored household roster changed")
    names = defaultdict(list)
    for pid, h, a in db.execute(
        "SELECT story_id,household_id,age_years FROM members WHERE story_id IS NOT NULL ORDER BY household_id,member_no"
    ):
        if known.pop(pid, None) != (h, a):
            raise ValueError(f"Age or household changed for {pid}")
        names[h].append(a)
    if known or set(names) != set(homes):
        raise ValueError("Unmatched named residents")
    return names


def allocate(controls, places, homes, names, table):
    local = defaultdict(list)
    named = defaultdict(dict)
    for home in homes:
        h, p, _, _ = home
        code = places[p]["commune_code"]
        local[code].append(home)
        if h in names:
            named[code][h] = names[h]
    communes = sorted(local)
    known = {
        k: Counter(a for ages in named[k].values() for a in ages) for k in communes
    }
    targets = {k: [] for k in communes}
    for i, b in enumerate(controls["age_sex"]["bands"]):
        span = range(i * 5, 101 if i == 16 else i * 5 + 5)
        rows = partition(
            [controls["age_targets"][age] for age in span],
            [sum(table[k, s, b] for s in SEXES) for k in communes],
            [[known[k][age] for age in span] for k in communes],
        )
        for k, row in zip(communes, rows, strict=True):
            targets[k].extend(row)
    ages = {}
    for k in communes:
        draws = population_ages.allocate(
            local[k],
            named[k],
            controls | {"age_targets": targets[k]},
            f"{VERSION}:{ph.SEED}:{k}",
        )
        actual = Counter(a for members in draws.values() for a in members)
        if [actual[a] for a in range(101)] != targets[k]:
            raise ValueError(f"Unmatched local age counts at {k}")
        ages.update(draws)
    return ages


def split_sex(places, hist, bands, table):
    """Systematic rounding on counts only. No person gets a sex attribute."""
    by_commune = defaultdict(list)
    male = {p: [0] * 101 for p in places}
    for p in sorted(places):
        by_commune[places[p]["commune_code"]].append(p)
    for k, group in by_commune.items():
        for i, b in enumerate(bands):
            m = table[k, "male", b]
            size = m + table[k, "female", b]
            if not size:
                continue
            # One seeded offset keeps cumulative error below one and avoids
            # always rounding up the same age or alphabetically first village.
            remainder = Random(f"{VERSION}:{ph.SEED}:{k}:{b}").randrange(size)
            for p in group:
                for age in range(i * 5, 101 if i == 16 else i * 5 + 5):
                    male[p][age], remainder = divmod(hist[p][age] * m + remainder, size)
    return male


def area_profiles(profiles):
    areas = {}
    for p in profiles:
        values = {key: p[key] for key in MEASURES}
        parent = ""
        for level, code in zip(LEVELS, codes(p), strict=True):
            name = "Solmara" if level == "country" else p[level + "_name"]
            areas.setdefault((level, code, name, parent), Counter()).update(values)
            parent = code
    rows = [
        dict(level=level, code=k, name=name, parent=parent, **counts)
        for (level, k, name, parent), counts in sorted(
            areas.items(), key=lambda x: x[0][1]
        )
    ]
    if len(rows) != 83 or len(set(r["code"] for r in rows)) != 83:
        raise ValueError("Unexpected area hierarchy")
    return rows


def check_areas(country, areas):
    index = {r["code"]: r for r in areas}
    for source in ("population-by-year.csv", "registration-coverage.csv"):
        seen = set()
        for r in ph.read_csv(country / source):
            if r.get("year", "2026") != "2026":
                continue
            k = r["areaCode"]
            if (
                k in seen
                or k not in index
                or str(LEVELS.index(index[k]["level"])) != r["admLevel"]
            ):
                raise ValueError(f"Invalid area {k} in {source}")
            seen.add(k)
            if "year" in r:
                if any(int(r[f]) != index[k][f] for f in (*SEXES, "residents")):
                    raise ValueError(f"Annual population mismatch at {k}")
            elif int(r["under5"]) != index[k]["age0_4"] or not 0 <= int(
                r["under5Registered"]
            ) <= int(r["under5"]):
                raise ValueError(f"Under-five denominator mismatch at {k}")
        if seen != set(index):
            raise ValueError(f"Missing areas in {source}")


def audit(parent, out, places, hist, male, bands, table, areas):
    old = Counter()
    new = Counter()
    for r in ph.read_csv(parent / "ages.csv"):
        for k in codes(places[r["place_id"]]):
            old[k, bands[min(16, int(r["age_years"]) // 5)]] += int(r["residents"])
    for p, ages in hist.items():
        for a, n in enumerate(ages):
            b = bands[min(a // 5, 16)]
            for k in codes(places[p]):
                new[k, "male", b] += male[p][a]
                new[k, "female", b] += n - male[p][a]
    if dict(new) != table:
        raise ValueError("Reconciled age-by-sex margins differ from publication")
    levels = {r["code"]: LEVELS.index(r["level"]) for r in areas}
    ph.write_csv(
        out / "area_age_sex.csv",
        (
            dict(
                areaCode=k, admLevel=levels[k], sex=s, ageBand=b, residents=new[k, s, b]
            )
            for k, s, b in table
        ),
    )
    changes = []
    for k in levels:
        for b in bands:
            published = sum(table[k, s, b] for s in SEXES)
            changes.append(
                dict(
                    code=k,
                    admLevel=levels[k],
                    ageBand=b,
                    p1=old[k, b],
                    published=published,
                    reconciled=sum(new[k, s, b] for s in SEXES),
                    delta=published - old[k, b],
                )
            )
    ph.write_csv(out / "discrepancies.csv", changes)
    return sum(r["delta"] != 0 for r in changes)


def build(country, reference, parent, out):
    """Write the P2 population core without revising its P1 and G2 inputs."""
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise FileExistsError("Use a new or empty population directory")
    check_source(reference, ph.G2, ["solmara.gpkg", "addresses/addresses.gpkg"])
    check_source(parent, P1, ["controls.json", "ages.csv", "people.sqlite"])
    inputs = {name: digest(country / name) for name in INPUTS}
    controls = population_profile.load(parent / "controls.json")
    places, rows = ph.snapshot(reference)
    with closing(ph.open_db(parent / "people.sqlite")) as source:
        if any(
            a != b
            for a, b in zip(
                rows,
                source.execute("SELECT * FROM households ORDER BY household_id"),
                strict=True,
            )
        ):
            raise ValueError("P1 households and G2 homes differ")
        names = fixed_families(source, country)
        table = controls_by_area(country, controls, places)
        homes = [(h, p, places[p]["zone"], n) for h, p, n, *_ in rows]
        ages = allocate(controls, places, homes, names, table)
        profiles, hist = ph.summaries(places, homes, ages)
        if list(map(sum, zip(*hist.values(), strict=True))) != controls["age_targets"]:
            raise ValueError("National single years changed")
        bands = controls["age_sex"]["bands"]
        male = split_sex(places, hist, bands, table)
        for r in profiles:
            r["male"] = sum(male[r["place_id"]])
            r["female"] = r["residents"] - r["male"]
        areas = area_profiles(profiles)
        check_areas(country, areas)
        out.mkdir(parents=True, exist_ok=True)
        changed = audit(parent, out, places, hist, male, bands, table, areas)
        ph.write_csv(out / "areas.csv", areas)
        ph.write_csv(out / "places.csv", profiles)
        ph.write_csv(
            out / "ages.csv",
            (
                dict(
                    place_id=p,
                    age_years=i,
                    residents=n,
                    male=male[p][i],
                    female=n - male[p][i],
                )
                for p, counts in hist.items()
                for i, n in enumerate(counts)
            ),
        )
        with closing(sqlite3.connect(out / "people.sqlite")) as db, db:
            source.backup(db)
            db.execute("UPDATE scenario SET edition=?", (VERSION,))
            # Preserve the entire G2 door, household and story crosswalk.
            updated = db.executemany(
                "UPDATE members SET age_years=? WHERE household_id=? AND member_no=? AND story_id IS NULL",
                (
                    (age, h, i)
                    for h, *_ in rows
                    if h not in names
                    for i, age in enumerate(ages[h], 1)
                ),
            )
            if updated.rowcount != sum(controls["age_targets"]) - 24:
                raise ValueError("Anonymous member slots do not match the allocation")
    if any(digest(country / name) != expected for name, expected in inputs.items()):
        raise ValueError("Country inputs changed during allocation")
    summary = dict(
        edition=VERSION,
        as_of=controls["as_of"],
        seed=ph.SEED,
        reference_sha256=ph.G2,
        parent_sha256=P1,
        inputs=inputs,
        residents=sum(controls["age_targets"]),
        households=len(homes),
        places=len(places),
        areas=len(areas),
        named_people=24,
        age_sex_controls=len(table),
        changed_area_bands=changed,
        sex="Published area counts. Settlement and single-year splits modelled. No sex assigned to members.",
        scope="Usual residence. Household and named story keys persist. Anonymous slots are local to each allocation.",
    )
    ph.write_json(out / "controls.json", controls)
    ph.write_json(out / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("country", "reference", "parent", "out"):
        parser.add_argument(name, type=Path)
    print(build(**vars(parser.parse_args())))
