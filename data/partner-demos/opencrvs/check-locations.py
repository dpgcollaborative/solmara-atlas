"""Match a filtered OpenCRVS Core JSON export to both Solmara location seed files."""

import csv
import json
from pathlib import Path
import sys
from uuid import UUID


TARGETS = ("HF-002", "PS-002", "PS-004", "XS-030310")


def seed_tree(folder):
    expected = {}
    with (folder / "administrative-areas.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        for row in csv.DictReader(stream):
            for level in (1, 2, 3):
                code = row[f"admin{level}Pcode"]
                parent = None if level == 1 else row[f"admin{level - 1}Pcode"]
                if expected.setdefault(code, (parent, None)) != (parent, None):
                    raise ValueError(
                        "Conflicting parents in the administrative area seed"
                    )
    if len(expected) != 82:
        raise ValueError("Expected 82 administrative areas in the Solmara seed")
    with (folder / "locations.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            code = row["id"]
            parent = row["partOf"].removeprefix("Location/")
            if code in expected or parent not in expected or code == "PS-008":
                raise ValueError("Check IDs and parents in the Solmara location seed")
            expected[code] = (parent, row["locationType"])
    if len(expected) != 365 or not set(TARGETS) <= expected.keys():
        raise ValueError("Expected the complete Solmara location seeds")
    return expected


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


def identifier(value):
    if isinstance(value, str):
        try:
            parsed = UUID(value)
        except ValueError:
            pass
        else:
            if str(parsed) == value.lower() and parsed.version in range(1, 9):
                return str(parsed)
    raise ValueError("Expected a hyphenated Core UUID")


def match(doc, expected):
    if not isinstance(doc, dict) or set(doc) != {"administrativeAreas", "locations"}:
        raise ValueError("Supply only administrativeAreas and locations")
    ids, parents = {}, {}
    seen = set()
    for group, parent_key in (
        ("administrativeAreas", "parentId"),
        ("locations", "administrativeAreaId"),
    ):
        fields = {"id", "externalId", parent_key}
        if group == "locations":
            fields.add("locationType")
        if not isinstance(doc[group], list):
            raise ValueError(f"{group} must be an array")
        for i, row in enumerate(doc[group], 1):
            where = f"{group} row {i}"
            if not isinstance(row, dict) or set(row) != fields:
                raise ValueError(f"{where} must have only {', '.join(sorted(fields))}")
            code = row["externalId"]
            if code == "PS-008":
                raise ValueError("PS-008 is a visiting counter, not a seeded office")
            if not isinstance(code, str) or code not in expected:
                raise ValueError(f"Unknown externalId in {where}")
            uid = identifier(row["id"])
            if code in ids or uid in seen:
                raise ValueError(f"Duplicate externalId or UUID at {code}")
            _, kind = expected[code]
            if (kind is None) != (group == "administrativeAreas") or row.get(
                "locationType"
            ) != kind:
                raise ValueError(f"Wrong type for {code}")
            ids[code] = uid
            seen.add(uid)
            parent = row[parent_key]
            parents[code] = None if parent is None else identifier(parent)
    for code, (parent, _) in expected.items():
        if code not in ids:
            raise ValueError(f"Missing {code}")
        if parent is not None and parent not in ids:
            raise ValueError(f"Missing parent {parent} for {code}")
        if parents[code] != ids.get(parent):
            raise ValueError(f"Wrong parent for {code}. Expected {parent or 'null'}")
    return {code: ids[code] for code in TARGETS}


def main():
    try:
        tree = seed_tree(Path(__file__).resolve().parent)
        data = json.load(sys.stdin, object_pairs_hook=unique_fields)
        print(json.dumps(match(data, tree), indent=2))
    except (
        OSError,
        csv.Error,
        KeyError,
        RecursionError,
        UnicodeError,
        json.JSONDecodeError,
    ):
        sys.exit(
            "Check both adjacent seed CSVs and supply a valid UTF-8 JSON projection on stdin."
        )
    except ValueError as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
