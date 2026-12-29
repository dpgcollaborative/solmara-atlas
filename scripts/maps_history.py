"""Build the optional Maps timeline or compare it with its sources using --check.

Restore data/growth/national/phases.csv from the Atlas data pack first.
The other inputs are part of the compact checkout.
"""

import argparse
from base64 import b64decode, b64encode
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "data/infrastructure-history"
OUTPUT = ROOT / "maps/history/timeline.js"
EDITION = "history-v1"
SNAPSHOTS = (1949, 1979, 1999, 2014, 2026)


def verify_inputs():
    pack = json.loads((ROOT / "data/atlas-pack.json").read_text())
    digests = {item["path"]: item["sha256"] for item in pack["files"]}
    checks = {
        "data/country/population-by-year.csv": digests[
            "data/reconciled/registers/country/population-by-year.csv"
        ],
        "data/growth/national/phases.csv": digests["data/growth/national/phases.csv"],
    }
    inventory = {
        name: digest
        for digest, name in (
            line.split("  ")
            for line in (HISTORY / "SHA256SUMS").read_text().splitlines()
        )
    }
    for name in ("facilities.csv", "history.json"):
        checks["data/infrastructure-history/" + name] = inventory[name]
    for path, digest in checks.items():
        if sha256((ROOT / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Changed Maps history source: {path}")
    inputs = json.loads((HISTORY / "history.json").read_text())["inputs"]
    for key, name in (("G2", "atlas"), ("P2", "services")):
        pointer = json.loads((ROOT / f"data/{name}.json").read_text())
        if pointer["manifest_sha256"] != inputs[key]:
            raise ValueError(f"Incompatible history source for {key}")


def rows(source):
    with source.open(encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def series(source, key, field, years):
    by_id = {}
    for row in rows(source):
        counts = by_id.setdefault(row[key], {})
        year = int(row["year"])
        if year in counts:
            raise ValueError(f"Duplicate year for {row[key]} in {source.name}")
        counts[year] = int(row[field])
    result = {}
    for area, counts in by_id.items():
        if set(counts) != set(years):
            raise ValueError(f"Unexpected years for {area} in {source.name}")
        result[area] = [counts[year] for year in years]
    return result


def timeline():
    verify_inputs()
    population = series(
        ROOT / "data/country/population-by-year.csv",
        "areaCode",
        "residents",
        range(2007, 2027),
    )
    # A site may represent an earlier yard without a surviving building plan.
    urban = series(
        ROOT / "data/growth/national/phases.csv",
        "place_id",
        "sites",
        SNAPSHOTS,
    )
    facilities = []
    for row in rows(HISTORY / "facilities.csv"):
        if row["location_as_of"] != "2026-01-01" or row["place_id"] not in urban:
            raise ValueError(f"Incompatible location for {row['site_id']}")
        facilities.append(
            dict(
                id=row["site_id"],
                place=row["place_id"],
                year=int(row["opening_year"]),
                category=row["category"],
            )
        )
    return dict(
        edition=EDITION,
        population=population,
        urban=urban,
        infrastructure=facilities,
    )


def write_tile(path, data, check):
    raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    prefix, suffix = f'solmaraTile("history-{path.stem}","', f'","{EDITION}");\n'
    if check:
        encoded = path.read_text().removeprefix(prefix).removesuffix(suffix)
        if gzip.decompress(b64decode(encoded, validate=True)) != raw:
            raise ValueError(f"Outdated Maps history tile: {path}")
    else:
        path.parent.mkdir(exist_ok=True)
        encoded = b64encode(gzip.compress(raw, compresslevel=9, mtime=0)).decode()
        path.write_text(prefix + encoded + suffix)
    print(f"{path.name}: {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Verify the installed tile"
    )
    write_tile(OUTPUT, timeline(), parser.parse_args().check)
