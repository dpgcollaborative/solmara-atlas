"""Find fictional entrances offline. Coordinates are door points in EPSG:32744."""

import argparse
import heapq
import hashlib
import json
import math
import re
import sqlite3
import struct
import unicodedata
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

NOTICE = (
    "Modelled entrances help locate a visit. They do not prove residence or tenure."
)
# Preserve complete identifiers and bind a unit number to its type.
TOKEN = re.compile(
    r"(?:[a-z]+-)+\d+[a-z]?(?:-[a-z0-9]+)*|(?:flat|stall|locker|shop|counter)\s+\d+\b|[^\W_]+"
)


def words(text):
    folded = unicodedata.normalize("NFD", text.casefold())
    clean = (
        "".join(c for c in folded if not unicodedata.combining(c))
        if not folded.isascii()
        else folded
    )
    return set(TOKEN.findall(" ".join(clean.split())))


def point(blob):
    # address_build.put emits little-endian 2D points with no envelope.
    if len(blob) != 29 or blob[:13] != struct.pack(
        "<2sBBiBI", b"GP", 0, 1, 32744, 1, 1
    ):
        raise ValueError("Expected an Atlas EPSG:32744 door point")
    return struct.unpack_from("<dd", blob, 13)


def open_package(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    path = Path(path).resolve()
    housing = path.with_name("housing.gpkg")
    if path.name == "addresses.gpkg" and housing.is_file():
        db.execute("attach database ? as h", (housing.as_uri() + "?mode=ro",))
        version, parent, signature = db.execute(
            "select version,parent,sha256 from h.housing_edition"
        ).fetchone()
        with path.open("rb") as f:
            if (
                version != "2026.7-H1"
                or db.execute("select version from edition").fetchone()[0] != parent
                or hashlib.file_digest(f, "sha256").hexdigest() != signature
            ):
                db.close()
                raise ValueError(
                    "The adjacent housing file does not match this address register"
                )
    return db


def has_housing(db):
    return any(row[1] == "h" for row in db.execute("pragma database_list"))


def units(db, query):
    """Only materialise public premises and explicitly requested units."""
    result = defaultdict(list)
    for row in db.execute("""
        SELECT u.door_id,u.id,u.label,p.id,p.name FROM premises p
        JOIN address_units u ON u.id=p.unit_id"""):
        door, key, label, ref, name = row
        fields = words(f"{key} {label or ''} {ref}")
        if ref != "PR-007":
            fields.update(words(name))
        result[door].append((key, label, ref, fields))
    for token in query:
        if token.startswith("u-"):
            sql = "SELECT door_id,id,label FROM address_units WHERE id=?"
            value = token.upper()
        elif token.startswith(("flat ", "shop ")):
            sql = "SELECT door_id,id,label FROM address_units WHERE label=?"
            value = token.title()
        else:
            continue
        for door, key, label in db.execute(sql, (value,)):
            if not any(item[0] == key for item in result[door]):
                result[door].append(
                    (key, label, None, words(key + " " + (label or "")))
                )
    return result


def candidates(db, query, history, revised):
    needed = {
        key: query - words(f"{key} {name} {postcode}")
        for key, name, postcode in db.execute("SELECT id,name,postcode FROM localities")
    }
    by_unit = units(db, query)
    needles = {place: max(rest, key=len, default="") for place, rest in needed.items()}
    for key, place, label, hood, building, site, source in db.execute("""
        SELECT id,place_id,label,neighbourhood,building_id,site_id,source_id FROM doors"""):
        label = revised.get(key, label)
        rest = needed[place]
        if rest:
            ids = f"{key} {building} {site or ''} {source or ''}"
            # Avoid tokenising the whole country for one address.
            if key not in history and key not in by_unit:
                haystack = f"{hood} {label} {ids}"
                if haystack.isascii() and needles[place] not in haystack.lower():
                    continue
            rest = rest - words(ids)
            # "Orchard quarter" alone cannot supply "Orchard" in 6 Orchard Lane.
            neighbourhood = words(hood)
            if neighbourhood <= rest:
                rest -= neighbourhood
        # A match must use one wording and at most one unit at this entrance.
        for wording in [label, *(a["label"] for a in history.get(key, ()))]:
            extra = rest - words(wording)
            if not extra:
                yield key, wording, None, None, None
                break
            matches = [
                (key, wording, unit, name, ref)
                for unit, name, ref, fields in by_unit.get(key, ())
                if extra <= fields
            ]
            if matches:
                yield from matches
                break


def lookup(db, query=None, *, near=None, limit=10):
    history = defaultdict(list)
    for row in db.execute(
        "SELECT door_id,label,kind,valid_from,valid_to,evidence FROM address_aliases ORDER BY fid"
    ):
        history[row["door_id"]].append(dict(row))
    revised = {}
    if has_housing(db):
        for key, label, old in db.execute(
            "select door_id,label,previous from h.directions"
        ):
            revised[key] = label
            history[key].append(
                dict(
                    label=old,
                    kind="alternate",
                    valid_from=None,
                    valid_to=None,
                    evidence="A2 landmark wording",
                )
            )
    results = []
    response = {"notice": NOTICE, "crs": "EPSG:32744", "total": 0, "results": results}
    if near is None:
        tokens = words(query)
        if not tokens:
            raise ValueError("Enter an address or identifier")
        if re.search(r"\b(?:p\W*o|post\s+office)\W*box", query, re.I):
            response["notice"] = (
                "Postal boxes are for delivery only and have no residential coordinates."
            )
            return response
        hits = candidates(db, tokens, history, revised)
    else:
        if not all(map(math.isfinite, near)):
            raise ValueError("Coordinates must be finite")
        nearest = heapq.nsmallest(
            limit,
            (
                (math.dist(near, point(blob)), key)
                for key, blob in db.execute("SELECT id,geom FROM doors")
            ),
        )
        hits = ((key, None, None, None, None) for distance, key in nearest)

    for key, wording, unit_id, unit, ref in hits:
        response["total"] += 1
        if len(results) >= limit:
            continue
        row = dict(
            db.execute(
                """
            SELECT d.id door_id,d.place_id,l.name locality,l.postcode,d.neighbourhood,
                   d.label,d.number_state,d.basis,d.building_id,d.site_id,d.source_id,
                   d.access_point,d.geom FROM doors d JOIN localities l ON d.place_id=l.id
            WHERE d.id=?""",
                (key,),
            ).fetchone()
        )
        row["label"] = revised.get(key, row["label"])
        east, north = point(row.pop("geom"))
        target = key + "/" + quote(unit) if unit else ref or key
        row.update(
            east=round(east, 3),
            north=round(north, 3),
            unit_id=unit_id,
            unit=unit,
            premises_id=ref,
            matched_label=wording,
            aliases=history[key],
            map=f"Addresses.html#{row['place_id']}/{target}",
        )
        if near is not None:
            row["distance_m"] = round(math.dist(near, (east, north)), 3)
        results.append(row)
    return response


def display(response):
    print(response["notice"])
    print(
        f"Showing {len(response['results'])} of {response['total']} matches · {response['crs']}"
    )
    for row in response["results"]:
        address = ", ".join(
            filter(
                None,
                (
                    row["unit"],
                    row["label"],
                    row["neighbourhood"],
                    row["locality"],
                    row["postcode"],
                ),
            )
        )
        ids = " · ".join(
            filter(
                None,
                (row["door_id"], row["site_id"], row["premises_id"], row["unit_id"]),
            )
        )
        print(f"\n{address} · {row['access_point']} · {ids}")
        distance = (
            f" · {row['distance_m']} m straight line" if "distance_m" in row else ""
        )
        print(
            f"  {row['basis']} · number {row['number_state']} · {row['east']} E {row['north']} N{distance}"
        )
        for alias in row["aliases"]:
            until = f" until {alias['valid_to']}" if alias["valid_to"] else ""
            print(f"  {alias['kind']}{until} · {alias['label']} · {alias['evidence']}")
        print(f"  {row['map']}")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            'Examples: addresses.gpkg "MK-001 Stall 12" or addresses.gpkg --near 301920 8857240. '
            "Open the returned map link relative to the package directory."
        ),
    )
    parser.add_argument("package", type=Path, help="path to addresses.gpkg")
    parser.add_argument(
        "query",
        nargs="?",
        help="quoted address, locality, postcode, landmark, unit or public ID",
    )
    parser.add_argument(
        "--near",
        nargs=2,
        type=float,
        metavar=("EAST", "NORTH"),
        help="nearest entrances by straight-line distance in metres",
    )
    parser.add_argument(
        "--limit", type=int, default=10, help="maximum results (default 10)"
    )
    parser.add_argument("--json", action="store_true", help="emit structured results")
    args = parser.parse_args()
    if (args.query is None) == (args.near is None):
        parser.error("Provide either an address query or --near EAST NORTH")
    if args.limit < 1:
        parser.error("--limit must be positive")
    try:
        with closing(open_package(args.package)) as db:
            response = lookup(db, args.query, near=args.near, limit=args.limit)
    except (ValueError, sqlite3.Error) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(response, ensure_ascii=False))
    else:
        display(response)


if __name__ == "__main__":
    main()
