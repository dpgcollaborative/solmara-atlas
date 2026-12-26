"""Check the G2 scene against a verified pedestrian study. Write a separate optional index."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def link(doors, register, studies):
    """Use place and structure from A4. Never infer them from a tile or a label."""
    if doors.keys() - register.keys():
        raise ValueError("G2 register is missing a scene door")
    matched = {}
    for place, study in studies.items():
        if study["key"] != place:
            raise ValueError("Unexpected mobility settlement")
        unknown = set(study.get("entry_unknown", []))
        entries = {
            source[6:]: risers
            for _, _, source, risers, *_ in study["flights"]
            if source.startswith("ENTRY:")
        }
        for _, door_id, _, _, _, building in study["doors"]:
            if door_id not in doors:
                continue
            if register[door_id] != (place, building) or door_id in matched:
                raise ValueError(f"Ambiguous mobility join at {door_id}")
            if door_id in entries and door_id in unknown:
                raise ValueError(f"Conflicting mobility entry at {door_id}")
            if door_id in entries:
                matched[door_id] = {"entry": "hypothetical", "risers": entries[door_id]}
            else:
                matched[door_id] = {
                    "entry": "unknown"
                    if door_id in unknown
                    else "no entry flight specified"
                }
    result = {}
    for key, door in doors.items():
        place, building = register[key]
        if building != door["structureId"]:
            raise ValueError(f"Different structure for {key}")
        if place in studies and key not in matched:
            raise ValueError(f"Missing mobility door {key}")
        result[key] = {
            "place": place,
            "structureId": building,
            "scene": door["approach"],
            **matched.get(key, {"entry": "outside study"}),
        }
    return result


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def register_rows(doors, rows):
    result = {}
    for key, place, building, site, address in rows:
        if key not in doors:
            continue
        # Explorer retains a national source ID where one exists. Local
        # additions use the registered door itself for the address key.
        if (site, address if address is not None else key) != (
            doors[key].get("siteId"),
            doors[key]["addressId"],
        ):
            raise ValueError(f"Different site or address for {key}")
        result[key] = (place, building)
    return result


def compare(index, national):
    base = ROOT / "data/reference"
    pointer = json.loads((ROOT / "data/atlas.json").read_bytes())
    parent = digest(base / "SHA256SUMS")
    files = {
        line[66:]: line[:64] for line in (base / "SHA256SUMS").read_text().splitlines()
    }
    if not (
        index.get("version") == pointer["current"] == "2026.8-G2"
        and index.get("manifest") == pointer["manifest_sha256"] == parent
        and index.get("district") == files["explorer/district.js"]
        and index.get("doors")
        and index.get("schema") == 1
    ):
        raise ValueError("Expected G2 locations from the active release")
    name = "addresses/addresses.gpkg"
    source = base / name
    if digest(source) != files[name]:
        raise ValueError("Address register and G2 manifest disagree")
    doors = index["doors"]
    with closing(
        sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        if db.execute("SELECT version,parent FROM edition").fetchone() != (
            "2026.8-A4",
            "2026.8-G2",
        ):
            raise ValueError("Expected A4 with G2")
        register = register_rows(
            doors,
            db.execute("SELECT id,place_id,building_id,site_id,source_id FROM doors"),
        )
    if national:
        import mobility_n_data as api

        folder = ROOT / "data/mobility-national"
    else:
        import mobility_data as api

        folder = ROOT / "data/mobility"
    api.verify(folder)
    edition = json.loads((folder / "edition.json").read_bytes())
    if edition["manifest_sha256"] != parent:
        raise ValueError("Different mobility parent")
    places = {p for p, _ in register.values()}
    if not national:
        places.intersection_update(edition["pilots"])
    studies = {place: api.load(folder, place) for place in sorted(places)}
    rows = link(doors, register, studies)
    return {
        "edition": edition["edition"],
        "parent": index["version"],
        "manifest": parent,
        "study": digest(folder / "SHA256SUMS"),
        "doors": rows,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("locations", type=Path)
    cli.add_argument("output", nargs="?", type=Path)
    cli.add_argument(
        "--national", action="store_true", help="Use M2 instead of the six M1 pilots"
    )
    args = cli.parse_args()
    try:
        report = compare(json.loads(args.locations.read_bytes()), args.national)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(report, stream, separators=(",", ":"))
                stream.write("\n")
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
    print(report["edition"], len(report["doors"]), "doors")
    for field in ("place", "scene", "entry"):
        print(field, dict(Counter(d[field] for d in report["doors"].values())))
