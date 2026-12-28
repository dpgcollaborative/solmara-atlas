"""Verify a relocated national service package with the Python standard library."""

from collections import Counter
import argparse
import csv
import hashlib
import json
from pathlib import Path

EDITION = "2026.8-P2"
BASE = "2026.8-G2"
PARENTS = {
    "reference": "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b",
    "population": "c80531499d261f941900c0b3e1e7dd3276d4780afefec58f318eba93da5c203f",
    "infrastructure": "dccf89ca77fbfb6b5cf6c101627fec0b6c50c1718ac4988b7ab954a82c6a9c0c",
    "mobility-national": "dfb0c21503c4706165e51fc5d9d6fd954fe9ffe7e586c1055bc0e5b74756cf43",
    "service-journeys": "89a57c7d1ea4d761b23f85bb7c0ebc3f36b5b731c97fcdbb3b7c3b9da3511ba9",
    "regional-access": "047f22e69ec6c06124a9354654ff4cdfd7ece8ebbde2f8245cfd5172437991f7",
}
LOCAL = {
    "facilities.csv",
    "facilities.geojson",
    "hospital-access.csv",
    "travel-times.csv",
}


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def check_files(root, expected=None):
    root = root.resolve(strict=True)
    manifest = root / "SHA256SUMS"
    if expected and sha(manifest) != expected:
        raise ValueError(f"Changed manifest {root.name}")
    names = set()
    for line in manifest.read_text().splitlines():
        h, name = line.split("  ", 1)
        f = root / name
        if (
            name in names
            or not name
            or ".." in f.parts
            or Path(name).is_absolute()
            or not f.resolve().is_relative_to(root)
            or f.is_symlink()
        ):
            raise ValueError(f"Invalid manifest path {name}")
        if not f.is_file() or sha(f) != h:
            raise ValueError(f"Missing or modified {root.name}/{name}")
        names.add(name)
    if not names:
        raise ValueError("Empty manifest")
    return len(names)


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def keyed(path, fields):
    result = {}
    for row in read(path):
        key = tuple(row[k] for k in fields)
        if key in result:
            raise ValueError(f"Duplicate {key} in {path.name}")
        result[key] = row
    return result


def compare(folder, source, keys, dest):
    path = Path(source)
    main = keyed(folder / "published" / path.name, keys)
    current = keyed(folder / "registers" / source, keys)
    if current.keys() != main.keys():
        raise ValueError("Service origins changed")
    for key, row in main.items():
        local = current[key]
        if row.get("status") != local.get("status"):
            raise ValueError(f"Changed reachability {key}")
        yield dict(zip(keys, key)) | dict(
            published_destination=row[dest],
            local_destination=local[dest],
            published_minutes=row["minutes"],
            local_minutes=local["minutes"],
        )


def controls(folder, write=False):
    original = folder / "published"
    contract = json.loads((original / "published.json").read_text())
    for name, h in contract["files"].items():
        rel = Path(name).relative_to("data")
        f = original / rel.name if rel.name in LOCAL else folder / "registers" / rel
        if sha(f) != h:
            raise ValueError(f"Published table mismatch {name}")
    source = keyed(original / "facilities.csv", ["id"])
    placements = keyed(original / "placements.csv", ["id"])
    sites = keyed(folder / "registers/health/facilities.csv", ["id"])
    if sites.keys() != source.keys() or len(sites) != 261 or len(placements) != 19:
        raise ValueError("Wrong health inventory")
    for key, change in placements.items():
        row = source[key]
        for col in ("longitude", "latitude"):
            if (
                change["original_" + col] != row[col]
                or change["settlementId"] != row["settlementId"]
            ):
                raise ValueError(f"Wrong original location {key}")
            row[col] = change[col]
    if sites != source:
        raise ValueError("Unexpected local register changes")
    result = dict(moves=len(placements), published_files=len(contract["files"]))
    for path, keys, dest in [
        ("context/travel-times.csv", ["travelId"], "destinationId"),
        (
            "health/hospital-access.csv",
            ["settlementId", "season", "mode"],
            "hospitalId",
        ),
    ]:
        rows = list(compare(folder, path, keys, dest))
        stem = Path(path).stem
        target = original / (stem + "-comparison.csv")
        if write:
            with target.open("x", newline="") as f:
                out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
                out.writeheader()
                out.writerows(rows)
        if read(target) != rows:
            raise ValueError(f"Outdated {stem} comparison")
        result[stem] = dict(
            rows=len(rows),
            time_changes=sum(
                r["published_minutes"] != r["local_minutes"] for r in rows
            ),
            destination_changes=sum(
                r["published_destination"] != r["local_destination"] for r in rows
            ),
        )
    return result


def verify(folder, expected=None):
    count = check_files(folder, expected)
    meta = json.loads((folder / "reconciled.json").read_text())
    if (meta["edition"], meta["geography"], meta["sources"], meta["comparison"]) != (
        EDITION,
        BASE,
        PARENTS,
        controls(folder),
    ):
        raise ValueError("Unexpected service release")
    pop = folder / "population"
    areas = keyed(pop / "area_services.csv", ["code"])
    country = areas[("XS",)]
    coverage = keyed(
        folder / "registers/country/registration-coverage.csv", ["areaCode"]
    )
    if (
        len(areas) != 83
        or areas.keys() != coverage.keys()
        or int(country["residents"]) != 1318200
    ):
        raise ValueError("Wrong population geography")
    for code, row in areas.items():
        for a, b in [
            ("age0_4", "under5"),
            ("under5_registered", "under5Registered"),
            ("births", "estimatedBirths"),
            ("registered_by_one", "registeredWithinOneYear"),
        ]:
            if row[a] != coverage[code][b]:
                raise ValueError(f"Wrong {a} for {code}")
    directory = folder / "directory"
    agencies = keyed(directory / "sites.csv", ["site_id"])
    inventory = keyed(directory / "combined.csv", ["site_id"])
    if (
        len(inventory) != 2393
        or len(agencies) != 283
        or not agencies.keys() <= inventory.keys()
        or Counter(r["position"] for r in agencies.values())
        != {"entrance": 26, "centre": 257}
    ):
        raise ValueError("Wrong permanent site or entrance coverage")
    return meta | dict(files=count)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "folder", type=Path, nargs="?", default=Path(__file__).resolve().parent
    )
    cli.add_argument("--manifest", help="Expected SHA-256 of SHA256SUMS")
    args = cli.parse_args()
    info = verify(args.folder, args.manifest)
    print(info["edition"], info["geography"], info["files"], "files checked")
