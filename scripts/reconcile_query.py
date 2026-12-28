"""Read Solmara P2 area or site facts as JSON. Requires only Python's standard library."""

import argparse
import csv
from itertools import product
import json
from pathlib import Path

SERVICES = ("civilOffices", "healthCentres", "hospitals", "nursingStations")
SEASONS = ("dry", "rainy")
CASES = ("official", "plus15")
ACCESS = ("residents", "unreachable", "within15", "within30", "within60", "within120")
POPULATION = """residents households male female age0_4 age6_11 age12_14 age15_17 age12_17
age0_17 age18_plus age65_plus living_alone alone65 homes_with_children homes_with_older homes_both""".split()
CIVIL = """births registered_by_one missed_by_one under5_registered under5_unregistered
adult_cardholders adults_without_card""".split()
SCHOOLS = """primary_demand primary_offerings primary_named secondary_demand secondary_offerings
secondary_named lower_demand upper_demand upper_offerings""".split()


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def lookup(path, key, code):
    found = [r for r in rows(path) if r[key] == code]
    if len(found) > 1:
        raise ValueError(f"Duplicate {key} for {code}")
    return found[0] if found else None


def release(root):
    population, civil, directory = (
        json.loads((root / name / "summary.json").read_text(encoding="utf-8"))
        for name in ("population", "population/registration", "directory")
    )
    if not (
        population["edition"] == civil["edition"] == "2026.8-P2"
        and population["as_of"] == civil["as_of"] == "2026-01-01"
        and civil["geography"] == "2026.8-G2"
        and population["reference_sha256"] == directory["g2_manifest"]
    ):
        raise ValueError("Incompatible population or geography edition")
    return dict(
        edition=population["edition"],
        geography=civil["geography"],
        as_of=population["as_of"],
    )


def access(root, places, args):
    wanted = list(
        product(
            [args.service] if args.service else SERVICES,
            [args.season] if args.season else SEASONS,
            [args.case] if args.case else CASES,
        )
    )
    totals = {key: dict.fromkeys(ACCESS, 0) for key in wanted}
    seen = {key: set() for key in wanted}
    for r in rows(root / "directory/access/places.csv"):
        key = r["service"], r["season"], r["case"]
        pid = r["place_id"]
        if key not in totals or pid not in places:
            continue
        if pid in seen[key] or int(r["residents"]) != places[pid]:
            raise ValueError(f"Duplicate or inconsistent access population at {pid}")
        seen[key].add(pid)
        for field in ACCESS:
            totals[key][field] += int(r[field])
    if any(group != places.keys() for group in seen.values()):
        raise ValueError("Incomplete access totals for this area")
    return [
        dict(service=s, season=t, case=c, **counts)
        for (s, t, c), counts in totals.items()
    ]


def counts(row, fields):
    return {name: int(row[name]) for name in fields}


def area(root, args):
    pop = root / "population"
    code = args.code
    p = lookup(pop / "area_services.csv", "code", code)
    members = {
        r["place_id"]: int(r["residents"])
        for r in rows(pop / "places.csv")
        if code
        in (
            "XS",
            r["province_code"],
            r["district_code"],
            r["commune_code"],
            r["place_id"],
        )
    }
    if p:
        level, parent = p["level"], p["parent"] or None
        civil = school = p
    else:
        p = lookup(pop / "places.csv", "place_id", code)
        if not p:
            raise ValueError(f"Unknown area or settlement ID: {code}")
        level, parent = "settlement", p["commune_code"]
        civil = lookup(pop / "registration/places.csv", "place_id", code)
        school = lookup(pop / "schools/places.csv", "place_id", code)
        for source in (civil, school):
            if not source or any(source[k] != p[k] for k in p.keys() & source.keys()):
                raise ValueError(f"Mismatched settlement controls for {code}")
    if sum(members.values()) != int(p["residents"]):
        raise ValueError(f"Residents do not balance for {code}")
    population = counts(p, POPULATION)
    registration = counts(civil, CIVIL)
    if (
        min(registration.values()) < 0
        or registration["registered_by_one"] + registration["missed_by_one"]
        != registration["births"]
        or registration["under5_registered"] + registration["under5_unregistered"]
        != population["age0_4"]
        or registration["adult_cardholders"] + registration["adults_without_card"]
        != population["age18_plus"]
    ):
        raise ValueError(f"Registration counts do not balance for {code}")
    return dict(
        code=code,
        name=p["name"],
        level=level,
        parent=parent,
        settlements=len(members),
        population=population,
        registration=registration,
        schools=counts(school, SCHOOLS),
        access=access(root, members, args),
        scope="Annual births to age one. Under-five registration and adult cards are resident snapshots. School demand is modelled.",
        access_scope="Residents by origin, mixed travel to the nearest service stop. Thresholds are cumulative minutes. plus15 adds 15 minutes at settlement destinations before selection. No appointment, capacity or completed visit is implied.",
    )


def site(root, code):
    folder = root / "directory"
    sources = (
        ("permanent", "sites.csv"),
        ("supplementary", "supplementary.csv"),
        ("combined", "combined.csv"),
    )
    for directory, name in sources:
        if directory == "combined" and not (folder / name).is_file():
            continue
        r = lookup(folder / name, "site_id", code)
        if r:
            break
    else:
        raise ValueError(f"Unknown site ID: {code}")
    status = (
        "mapped" if r["door_id"] else ("unmapped" if r["place_id"] else "unlocated")
    )
    record = {name: value or None for name, value in r.items()}
    for field in (
        "opening_year",
        "assigned_residents",
        "midwives",
        "nurses",
        "beds",
        "appointment_slots",
        "stalls",
    ):
        if record.get(field) is not None:
            record[field] = int(record[field])
    for field in (
        "longitude",
        "latitude",
        "door_lon",
        "door_lat",
        "stop_lon",
        "stop_lat",
        "offset_m",
        "door_offset_m",
    ):
        if record.get(field) is not None:
            record[field] = float(record[field])
    return dict(
        directory=directory,
        entrance=status,
        site=record,
        scope="Null means unspecified or inapplicable. A settlement stop does not locate an entrance. Planning assignments do not count visits. Combined directory hours are scenario assumptions.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Reconciled folder, by default the folder containing this script",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    a = commands.add_parser(
        "area", help="Population, registration, schools and travel counts"
    )
    a.add_argument("code", help="Area or place ID, such as XS-040204 or ST-0739")
    a.add_argument("--service", choices=SERVICES)
    a.add_argument("--season", choices=SEASONS)
    a.add_argument("--case", choices=CASES)
    s = commands.add_parser(
        "site", help="Look up a facility, office or other service site"
    )
    s.add_argument("code", help="Site ID, such as HF-002")
    args = parser.parse_args()
    try:
        result = release(args.root)
        result.update(
            area(args.root, args)
            if args.command == "area"
            else site(args.root, args.code)
        )
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    except (ValueError, KeyError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
