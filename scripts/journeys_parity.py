"""Compare the Atlas story and service tables with a published source ZIP."""

import argparse
import csv
import io
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
KEYS = {
    **{
        f"country/{name}": ("id",)
        for name in (
            "business-roles",
            "businesses",
            "facts",
            "formats",
            "households",
            "livelihoods",
            "locations",
            "people",
            "premises",
            "registration-offices",
            "registration-staff",
            "rules",
            "scenarios",
            "services",
            "sites",
            "staff",
            "timeline",
        )
    },
    "country/age-bands": ("ageBand",),
    "country/budgets": ("householdId",),
    "country/case-steps": ("eventId",),
    "country/districts": ("districtCode",),
    "country/facility-travel": ("originId", "siteId", "season", "mode"),
    "country/institutions": ("code",),
    "country/population-by-age": ("areaCode", "sex", "ageBand"),
    "country/population-by-year": ("areaCode", "year"),
    "country/registration-coverage": ("areaCode",),
    "country/resources": ("householdId",),
    "country/zone-rates": ("zone",),
    "health/catchments": ("placeId", "facilityId"),
    "health/condition-rates": ("conditionId", "zone"),
    "health/conditions": ("id",),
    "health/coverage": ("indicator", "zone", "year"),
    "health/facilities": ("id",),
    "health/hospital-access": ("settlementId", "season", "mode"),
    "health/infrastructure": ("facilityId",),
    "health/reporting": ("zone", "season"),
    "health/seasonality": ("conditionId", "month"),
    "health/staff": ("id",),
    "health/staffing": ("facilityId",),
    "health/stories": ("id",),
    "health/timeline": ("id",),
    "health/vaccine-supply": ("zone",),
    "context/facilities": ("id",),
    "context/travel-times": ("travelId",),
    "administrative/solmara-administrative-areas": ("admin_code",),
    "administrative/solmara-gazetteer": ("place_id",),
}

# Routes are recomputed on local geometry. Compare the inputs and trip keys.
DERIVED = {
    "country/facility-travel": {"status", "minutes", "metres", "ferryWait"},
    "health/hospital-access": {"minutes", "hospitalId"},
    "context/travel-times": {
        "status",
        "minutes",
        "destinationId",
        "destinationName",
        "distanceKm",
        "ferryRouteId",
        "ferryWaitMinutes",
    },
}
ORIGINALS = {"health/facilities", "health/hospital-access", "context/travel-times"}
POPULATION = {
    "country/population-by-age": ("area_age_sex", KEYS["country/population-by-age"]),
    "country/registration-coverage": ("area_services", ("code",)),
    "administrative/solmara-gazetteer": ("places", ("place_id",)),
}
LEVELS = {"0": "country", "1": "province", "2": "district", "3": "commune"}


def records(name, raw, keys=None):
    reader = csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
    )
    fields = reader.fieldnames or []
    keys = keys or KEYS.get(name, ("id",))
    if not set(keys) <= set(fields) or len(fields) != len(set(fields)) or "" in fields:
        raise ValueError("missing key or invalid column names")
    result = {}
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f"wrong field count at line {reader.line_num}")
        key = tuple(row[k] for k in keys)
        if not all(part.strip() for part in key) or key in result:
            raise ValueError(f"empty or duplicate key {key} at line {reader.line_num}")
        result[key] = row
    if not result:
        raise ValueError("no records")
    return result


def apply_placements(root, published, local):
    """Accept only moves documented at both ends within the same settlement."""
    path = root / "data/source/services/placements.csv"
    if not path.exists():
        return 0
    moves = records("placements", path.read_bytes())
    authored = records(
        "country/services", (root / "data/country/services.csv").read_bytes()
    )
    for key, move in moves.items():
        old, new = published.get(key), local.get(key)
        if key in authored:
            raise ValueError(f"{key[0]} cannot move an authored service")
        if not old or not new or not move.get("reason", "").strip():
            raise ValueError(f"{key[0]} unknown or unexplained placement")
        if not 0 < float(move.get("offset_m", 0)) < float("inf"):
            raise ValueError(f"{key[0]} invalid placement offset")
        if not old["settlementId"] == move.get("settlementId") == new["settlementId"]:
            raise ValueError(f"{key[0]} changed settlement")
        coordinates = ("longitude", "latitude")
        for field in coordinates:
            if old[field] != move.get("original_" + field) or new[field] != move.get(
                field
            ):
                raise ValueError(f"{key[0]} placement disagrees on {field}")
        if all(old[field] == new[field] for field in coordinates):
            raise ValueError(f"{key[0]} placement has not moved")
        old.update({field: new[field] for field in coordinates})
    return len(moves)


def compare(name, published, local):
    fields = next(iter(published.values())).keys()
    actual = next(iter(local.values())).keys()
    if name == "administrative/solmara-gazetteer":
        actual = actual - {"elevation_m", "basin_id", "mobile"}
    if fields != actual:
        yield f"columns differ {sorted(fields ^ actual)}"
        return
    for key in sorted(published.keys() - local.keys()):
        yield f"missing {'/'.join(key)}"
    for key in sorted(local.keys() - published.keys()):
        yield f"unexpected {'/'.join(key)}"
    fixed = fields - DERIVED.get(name, set())
    for key in sorted(published.keys() & local.keys()):
        changed = sorted(k for k in fixed if published[key][k] != local[key][k])
        if changed:
            yield f"{'/'.join(key)} changed {', '.join(changed)}"


def controls(table, row):
    if table == "area_services":
        return {
            "level": LEVELS[row["admLevel"]],
            "births": row["estimatedBirths"],
            "registered_by_one": row["registeredWithinOneYear"],
            "missed_by_one": str(
                int(row["estimatedBirths"]) - int(row["registeredWithinOneYear"])
            ),
            "age0_4": row["under5"],
            "under5_registered": row["under5Registered"],
            "under5_unregistered": str(
                int(row["under5"]) - int(row["under5Registered"])
            ),
        }
    if table == "places":
        return {
            k: row[k]
            for k in (
                "province_code",
                "district_code",
                "commune_code",
                "residents",
                "households",
            )
        }
    return {"admLevel": row["admLevel"], "residents": row["residents"]}


def compare_population(table, published, actual):
    for key in sorted(published.keys() - actual.keys()):
        yield f"missing {'/'.join(key)}"
    for key in sorted(actual.keys() - published.keys()):
        yield f"unexpected {'/'.join(key)}"
    for key in sorted(actual.keys() & published.keys()):
        label = "/".join(key)
        row = actual[key]
        if table == "area_services":
            for part, total in (
                ("under5_registered", "age0_4"),
                ("registered_by_one", "births"),
            ):
                if int(row[part]) > int(row[total]):
                    yield f"{label} {part} {row[part]} exceeds {total} {row[total]}"
        for field, value in controls(table, published[key]).items():
            if row.get(field) != value:
                yield f"{label} {field} expected {value}, found {row.get(field, 'missing')}"


def check(archive, root, reconciled=None):
    counts, errors = [], []
    placements = 0
    edition = None
    for name in KEYS:
        path = f"data/{name}.csv"
        matches = [p for p in archive.namelist() if p.partition("/")[2] == path]
        if len(matches) != 1:
            errors.append(f"{path}: expected one copy in the published ZIP")
            continue
        folder = matches[0].partition("/")[0]
        if edition is None:
            edition = folder
        if folder != edition:
            errors.append(f"{path}: different edition directory in the published ZIP")
            continue
        try:
            raw = archive.read(matches[0])
            published = records(name, raw)
            local = records(name, (root / path).read_bytes())
            if name in ORIGINALS:
                source = root / "data/source/services" / Path(path).name
                if source.read_bytes() != raw:
                    errors.append(f"{source.relative_to(root)}: published copy differs")
            if name == "health/facilities":
                placements = apply_placements(root, published, local)
            errors.extend(
                f"{path}: {problem}" for problem in compare(name, published, local)
            )
            counts.append(f"{name} {len(local)}")
        except (OSError, ValueError, csv.Error, KeyError) as exc:
            errors.append(f"{path}: {exc}")
            continue
        if reconciled is not None and name in POPULATION:
            table, keys = POPULATION[name]
            target = reconciled / "population" / f"{table}.csv"
            try:
                actual = records(table, target.read_bytes(), keys)
                errors.extend(
                    f"{target.name}: {problem}"
                    for problem in compare_population(table, published, actual)
                )
                counts.append(f"population/{table} {len(actual)}")
            except (OSError, ValueError, csv.Error, KeyError) as exc:
                errors.append(f"{target.name}: {exc}")
    return counts, placements, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT, help="local Atlas checkout")
    parser.add_argument(
        "--reconciled",
        type=Path,
        metavar="DIR",
        help="also check age, registration and settlement counts in DIR/population",
    )
    args = parser.parse_args()
    try:
        with ZipFile(args.archive) as archive:
            counts, placements, errors = check(archive, args.root, args.reconciled)
    except (OSError, BadZipFile) as exc:
        parser.error(str(exc))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("\n".join(counts))
    print(f"Matched {len(counts)} tables with {placements} placement adjustments.")
    print(
        "Travel comparisons cover inputs and trip keys. Local travel results can differ."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
