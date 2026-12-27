"""Rebind the sealed national G2 timeline to the reference register and walks."""

import argparse
from base64 import b64decode, b64encode
from contextlib import closing
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re

from address_build import geom, rows
from field_addresses import replace_once
from growth_build import read
from reference_register import ADDRESS, GROWTH, NATIONAL
from reference_view import effective_walks, kerb

TIMELINE = GROWTH.with_name("Growth.html")
SEALED = "3110196e2945037e8fb036719cde592e554c8940ca02f6b0114d377fdae2cc7c"
BLOCK = re.compile(
    rb'(<script type="application/octet-stream" id="([^"]+)">)([^<]+)</script>'
)


def check_edition(db):
    editions = [tuple(r) for r in db.execute("SELECT version,parent FROM edition")]
    if editions not in ([("STAGED-A4", NATIONAL)], [(ADDRESS, NATIONAL)]):
        raise ValueError(f"Expected staged or final {ADDRESS} on {NATIONAL}")


def page(body):
    """Keep the original history controls and identify both sides of the comparison."""
    for old, new in (
        ("Six fictional places", "415 fictional places"),
        ("Simulated history · G1", "Simulated history · G2"),
        ('hidden>Register<input id="swipe"', 'hidden>Field A3<input id="swipe"'),
        ('value="50">Growth</div>', 'value="50">G2 A4</div>'),
        ("Find a register reference", "Find a 2026 address"),
        ("Door ID or original address", "Current address, door or building ID"),
        ("No matching register reference.", "No matching 2026 address."),
        (
            "The comparison slider holds the viewpoint still.",
            "The slider compares two layouts for 2026. Field A3 is on the left and the G2 reference with register 2026.8-A4 is on the right. Differences do not show household moves. Earlier scenes are simulated.",
        ),
        (
            "Street names and directions belong to the original register, so they may no longer locate a moved house.",
            "Search opens the current door in 2026. Walk lengths account for slopes at the 26 terraced sites. At Market Square the walk ends at the first public kerb. Local steps may be missing.",
        ),
        ("year),a[4],a[3]])", 'year),a[4],year===2026?a[3]:""])'),
        (
            '<p id="address"></p>',
            '<p id="address"></p><a id="currentDoor" hidden>Open in the address map ↗</a>',
        ),
        (
            "#card button{",
            "#currentDoor{display:block;color:var(--sea);font-weight:600;margin:8px 0 12px}#card button{",
        ),
        ('"Register reference · "', '"Current address · "'),
        (
            'num(v[4])+" m to the network."',
            'num(Math.round(v[4]))+" m to the network."',
        ),
        (
            '$("showWalk").hidden=year!==2026||!v;',
            """const door=$("currentDoor");
 door.hidden=$("showWalk").hidden=year!==2026||!v;
 $("address").hidden=year!==2026;
 if(!door.hidden)door.href="addresses/Addresses.html#"+encodeURIComponent(key)+"/"+encodeURIComponent(v[1]);
 else door.removeAttribute("href");""",
        ),
    ):
        body = replace_once(body, old, new)
    return body


def trim(data, visit, join, route):
    """Rebuild only this walk, leaving any suffix shared with other doors intact."""
    door = {"id": visit[1]}
    kerb(door, join, route)
    points = list(zip(door["path"][::2], door["path"][1::2], strict=True))
    # Keep the original intersection coordinates until decimetre rounding.
    points[-1] = (float(join["easting"]), float(join["northing"]))
    x, y = data["origin"]
    tail = -1
    for a, b in reversed(points):
        data["nodes"].append([round((a - x) * 10), round((b - y) * 10), tail])
        tail = len(data["nodes"]) - 1
    visit[3] = tail
    visit[6] = min(visit[6], len(points))


def refresh(db, key, data, joins):
    # The sealed viewer has no lane IDs. A4 preserves G2 order within each
    # settlement. Check the actual geometry before assigning a current name.
    x, y = data["origin"]
    for lane, row in zip(data["lanes"], rows(db, "lanes", key), strict=True):
        xy = [
            n
            for a, b in geom(row["geom"]).coords
            for n in (round((a - x) * 10), round((b - y) * 10))
        ]
        if lane[0] != row["kind"] or lane[4] != xy:
            raise ValueError(f"Different lane at {row['id']}")
        lane[3] = row["name"]
    visits = {
        r["id"]: r
        for r in db.execute(
            """
        SELECT d.id,d.building_id,d.label,w.distance_m,w.edge_id,w.id walk_id
        FROM doors d JOIN walks w ON d.id=w.door_id AND d.place_id=w.place_id
        WHERE d.place_id=?""",
            (key,),
        )
    }
    for visit in data["visits"]:
        door = visit[1]
        r = visits.pop(door)
        if r["building_id"] != data["plots"][visit[0]][0] or not r["label"]:
            raise ValueError(f"Different building or missing label at {door}")
        visit[2], visit[4] = r["label"], r["distance_m"]
        if join := joins.pop(door, None):
            if (
                join["walk_id"],
                join["place_id"],
                join["edge_id"],
                float(join["effective_m"]),
            ) != (r["walk_id"], key, r["edge_id"], visit[4]):
                raise ValueError(f"Conflicting kerb records at {door}")
            blob = db.execute(
                "SELECT geom FROM main.walks WHERE id=?", (r["walk_id"],)
            ).fetchone()[0]
            trim(data, visit, join, geom(blob))
    if visits:
        raise ValueError(f"Missing visits at {key}")


def build(folder, output=None):
    """Write a fresh timeline only after checking every settlement."""
    source = TIMELINE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SEALED:
        raise ValueError("Restore the sealed national G2 timeline")
    head, sep, payload = source.partition(b'<script type="application/octet-stream"')
    payload, clock, tail = payload.partition(b'<script id="clock">')
    marker = "<!--DATA-->"
    before, after = page(head.decode() + marker + (clock + tail).decode()).split(marker)
    with (folder / "walks/market_joins.csv").open() as stream:
        contacts = list(csv.DictReader(stream))
        joins = {r["door_id"]: r for r in contacts}
    if len(contacts) != 10 or len(joins) != 10:
        raise ValueError("Expected ten Market Square kerb joins")
    with closing(read(folder / "addresses/addresses.gpkg")) as db:
        check_edition(db)
        db.execute("PRAGMA temp_store=MEMORY")
        with gzip.open(folder / "walks/effective.csv.gz", "rt") as stream:
            effective_walks(db, csv.DictReader(stream))
        places = {k for (k,) in db.execute("SELECT id FROM localities")}
        if len(places) != 415:
            raise ValueError("Expected 415 places")

        def rebind(match):
            tag, raw, packed = match.groups()
            key = raw.decode()
            places.remove(key)
            data = json.loads(gzip.decompress(b64decode(packed)))
            refresh(db, key, data, joins)
            blob = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
            return (
                tag
                + b64encode(gzip.compress(blob, compresslevel=5, mtime=0))
                + b"</script>"
            )

        blocks = BLOCK.sub(rebind, sep + payload)
        if places or joins:
            raise ValueError("Missing G2 settlements or Market Square walks")
    with (output or folder / "Growth.html").open("xb") as stream:
        stream.write(before.encode())
        stream.write(blocks)
        stream.write(after.encode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    build(cli.parse_args().folder.resolve())
