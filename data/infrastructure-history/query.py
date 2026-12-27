"""Read the fictional infrastructure record from an unpacked Atlas history package."""

import argparse
import csv
import json
from pathlib import Path
import sys

from infrastructure_history_model import (
    INTERVAL_FIELDS,
    export,
    intervals,
    iso,
    ledger,
    read,
    restore,
    sha,
    visible,
)


MAP_MANIFEST = "GIS-SHA256SUMS"


def map_hashes(folder):
    """Keep the optional QGIS companion paired with the exact core package."""
    lines = []
    for name in ("SHA256SUMS", "gis/History.gpkg", "gis/History.qgz"):
        path = folder / name
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Missing GIS companion file {name}")
        lines.append(f"{sha(path)}  {name}\n")
    return "".join(lines)


def check_maps(folder):
    manifest = folder / MAP_MANIFEST
    if not (folder / "gis").exists() and not manifest.exists():
        return False
    if not manifest.is_file() or manifest.read_text(encoding="utf-8") != map_hashes(
        folder
    ):
        raise ValueError("Check GIS companion files and GIS-SHA256SUMS")
    return True


def verify(folder):
    lines = (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    found = set()
    for line in lines:
        digest, name = line.split("  ", 1)
        if not name or Path(name).name != name or name in found:
            raise ValueError(f"Invalid manifest entry {name}")
        path = folder / name
        if not path.is_file() or path.is_symlink() or sha(path) != digest:
            raise ValueError(f"Check failed for {name}")
        found.add(name)
    if (
        not {
            "history.json",
            "index.html",
            "changes.csv",
            "sites.csv",
            "query.py",
            "infrastructure_history_model.py",
        }
        <= found
    ):
        raise ValueError("Incomplete manifest")
    info = json.loads((folder / "history.json").read_text(encoding="utf-8"))
    for name, n in info["rows"].items():
        if name not in found or len(read(folder / name)) != n:
            raise ValueError(f"Check row count for {name}")
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--verify",
        action="store_true",
        help="Check the packaged files and table counts",
    )
    mode.add_argument("--on", help="Effective local date, YYYY-MM-DD")
    parser.add_argument(
        "--known", help="Include records available by this date, defaults to --on"
    )
    parser.add_argument("--case", choices=("cyclone", "marindi", "pyr"))
    parser.add_argument("--site", help="One site ID from sites.csv")
    view = parser.add_mutually_exclusive_group()
    view.add_argument(
        "--intervals",
        action="store_true",
        help="Reconstruct status periods through the selected day",
    )
    view.add_argument(
        "--ledger",
        action="store_true",
        help="All effective changes to date excluding superseded versions",
    )
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    try:
        info = verify(folder)
        if args.verify:
            if args.known or args.case or args.site or args.ledger or args.intervals:
                parser.error("Use --on with query filters")
            maps = " and GIS companion" if check_maps(folder) else ""
            print(f"{info['edition']} core{maps} verified")
            return
        known = args.known or args.on
        for value in (args.on, known):
            try:
                iso(value)
            except ValueError:
                parser.error(f"Invalid date {value}. Use YYYY-MM-DD")
            if not info["from"] <= value <= info["through"]:
                parser.error(f"Date outside {info['from']} to {info['through']}")
        if args.site and args.site not in {
            s["site_id"] for s in read(folder / "sites.csv")
        }:
            parser.error(f"Unknown site {args.site}. See sites.csv")
        facts = read(folder / "changes.csv")
        select = intervals if args.intervals else ledger if args.ledger else visible
        result = select([restore(f) for f in facts], args.on, known)
        columns = list(facts[0])
        if args.intervals:
            columns.extend(INTERVAL_FIELDS)
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", newline="")
        writer = csv.DictWriter(sys.stdout, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in result:
            if (not args.case or args.case == row["case"]) and (
                not args.site or args.site == row["site"]
            ):
                writer.writerow(export(row))
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
