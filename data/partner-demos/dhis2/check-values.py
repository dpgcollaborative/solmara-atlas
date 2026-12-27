"""Compare a DHIS2 dataValueSets JSON export from a Solmara training instance."""

import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import re
import sys


def key(cell):
    return cell["orgUnit"], cell["period"], cell["dataElement"]


def expected(folder, islands):
    names = ["readback.csv"]
    if islands:
        names.append("islands-readback.csv")
    stored = {}
    for name in names:
        with (folder / name).open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                # The correction replaces the earlier state of the same observation.
                stored[key(row)] = row
    if len(stored) != (997 if islands else 899):
        raise ValueError("Check the original readback files beside the script")
    return stored


def verify(doc, stored):
    if not isinstance(doc, dict) or not isinstance(doc.get("dataValues"), list):
        raise ValueError("Expected a DHIS2 dataValueSets JSON export")
    seen = set()
    combinations = set()
    for i, cell in enumerate(doc["dataValues"], 1):
        if not isinstance(cell, dict) or not all(
            isinstance(cell.get(k), str) and cell[k]
            for k in (
                "orgUnit",
                "period",
                "dataElement",
                "categoryOptionCombo",
                "attributeOptionCombo",
            )
        ):
            raise ValueError(f"Incomplete cell at row {i}")
        k = key(cell)
        if k not in stored or cell.get("deleted"):
            raise ValueError(f"Unexpected or deleted cell at row {i}")
        row = stored[k]
        label = f"{row['site_id']} {row['period']} {row['code']}"
        if k in seen:
            raise ValueError(f"Duplicate cell for {label}")
        seen.add(k)
        combinations.add((cell["categoryOptionCombo"], cell["attributeOptionCombo"]))
        value = str(cell.get("value"))
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) or Decimal(value) != Decimal(
            row["value"]
        ):
            raise ValueError(f"Check the stored value for {label}")
    if len(seen) != len(stored):
        raise ValueError(
            f"Missing {len(stored) - len(seen)} cells. Check access, data sets and periods."
        )
    if len(combinations) != 1:
        raise ValueError("Expected a single pair of default combinations")
    return len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--islands", action="store_true", help="Include all climate and island cells"
    )
    args = parser.parse_args()
    try:
        stored = expected(Path(__file__).resolve().parent, args.islands)
        count = verify(json.load(sys.stdin), stored)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Readback failed. {exc}\n")
    print(f"Matched {count} final Solmara aggregate values.")


if __name__ == "__main__":
    main()
