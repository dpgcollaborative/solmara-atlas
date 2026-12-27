"""Add read-only S1 site plans and stair sections to a staged field atlas."""

from base64 import b64decode, b64encode
from contextlib import closing
import gzip
import json
from pathlib import Path

import numpy as np
import shapely as sh

from address_export import encode
from field_addresses import replace_once
from field_view import indices, xy
from hillside import BASE, FIELD, VERSION
import national_catalog as nc
from place_setting import grid
from site_terraces import ground


def section(entry, rear, seam, flight, elevation):
    """Measure from the entry edge to the rear edge along the flight, in metres."""
    xyz = np.asarray(flight.coords)
    a, b = xyz[[0, -1], :2]
    direction = (b - a) / np.linalg.norm(b - a)
    line = sh.LineString([a - 80 * direction, b + 80 * direction])
    axis = line.intersection(entry.union(rear))
    start, end = np.array(axis.coords)[[0, -1]]
    stations = (xyz[:, :2] - start) @ direction
    if not 0 < stations[0] < stations[-1] < axis.length:
        raise ValueError("Flight outside the section")
    x = np.linspace(-2, axis.length + 2, 101)
    z = ground(start + x[:, None] * direction, *elevation)
    return dict(
        entry=[xy(p) for p in entry.exterior.coords],
        rear=[xy(p) for p in rear.exterior.coords],
        seam=[xy(p) for p in seam.coords],
        axis=[xy(start), xy(end)],
        span_m=round(axis.length, 4),
        seam_m=round(axis.project(line.intersection(seam)), 4),
        stairs=np.column_stack([stations, xyz[:, 2]]).round(4).tolist(),
        ground=np.column_stack([x, z]).round(4).tolist(),
    )


def update_cards(cards, data, path):
    with closing(nc.read(path)) as db:
        entry, rear = [
            indices(db, "platforms", "building_id", "WHERE role=?", (role,))
            for role in ("entry", "rear")
        ]
        seams = indices(db, "breaks", "building_id")
        flights = indices(db, "connections", "building_id")
    if not (rear.keys() == seams.keys() == flights.keys() == data["split"].keys()):
        raise ValueError("Incomplete hillside geometry")
    elevation = grid("elevation")
    sites = data["sites"].copy()
    for t in cards:
        key = t["building_id"]
        row = sites.pop(key)
        if t["door_id"] != row["door_id"] or t["place_id"] != row["place_id"]:
            raise ValueError(f"Different address for {key}")
        t.update(row)
        if key in rear:
            # Keep the original route profile for comparison and older consumers.
            # Only design.stairs and design.ground describe the new section line.
            t["profile_role"] = "previous_single_pad"
            t["design"] = data["split"][key] | section(
                entry[key], rear[key], seams[key], flights[key], elevation
            )
    if sites:
        raise ValueError(f"Missing field cards for {list(sites)}")


def register(folder, data):
    changes = {}
    for key, design in data["split"].items():
        row = data["sites"][key]
        changes.setdefault(row["place_id"], {})[row["door_id"]] = (row, design)
    for place, doors in changes.items():
        path = Path("addresses/places") / f"{place}.js"
        script = (FIELD / path).read_text()
        body = script.split('"')[3]
        payload = json.loads(gzip.decompress(b64decode(body)))
        for door in payload["doors"]:
            if door["id"] not in doors:
                continue
            row, design = doors.pop(door["id"])
            if payload["buildings"][door["b"]][0] != row["building_id"]:
                raise ValueError(f"Terrace building mismatch at {door['id']}")
            note = door["terrace"]
            note.update({k: row[k] for k in note})
            note.update({k: design[k] for k in ("rear_m", "internal_risers")})
        if doors:
            raise ValueError(f"Missing terrace doors in {place}")
        packed = gzip.compress(encode(payload).encode(), compresslevel=5, mtime=0)
        (folder / path).write_text(
            replace_once(script, body, b64encode(packed).decode())
        )

    path = Path("addresses/Addresses.html")
    page = (FIELD / path).read_text()
    page = replace_once(
        page,
        '    append($("notes"),"p","Ground slope under the roof falls from "',
        f'''    if (t.internal_risers) {{
      append($("notes"),"p","Split level · {VERSION}. Entry at "+t.pad_m.toFixed(2)+
        " m. The rear floor is at "+t.rear_m.toFixed(2)+" m, reached by "+
        t.internal_risers+" internal steps. The highest retaining edge is "+
        t.max_wall_m.toFixed(2)+" m. The walk starts outside the door.");
    }} else append($("notes"),"p","Ground slope under the roof falls from "''',
    )
    (folder / path).write_text(page)


def build(folder: Path):
    if folder.resolve() == FIELD.resolve() or nc.sha(FIELD / "SHA256SUMS") != BASE:
        raise ValueError(
            "Expected a separate staging folder and the original field atlas"
        )
    data = json.loads((folder / "terraces/terraces.json").read_text())
    if data["revision"] != VERSION:
        raise ValueError("Unexpected site revision")
    html = (FIELD / "index.html").read_text()
    old = html.split('<script id="data" type="application/json">')[1].split(
        "</script>"
    )[0]
    db = json.loads(old)
    update_cards(db["terraces"], data, folder / "terraces/terraces.gpkg")
    html = replace_once(html, old, encode(db).replace("<", "\\u003c"))
    html = replace_once(html, "Edition 2026.8", f"Edition {VERSION}")
    footer = '<footer id="more"><div class="links">'
    html = replace_once(
        html, footer, footer + '<a href="Country.html">National overview</a>'
    )
    choose = "function choose(next,number=0){"
    html = replace_once(html, choose, choose + "\n sectionHome=null;")
    html = replace_once(
        html,
        """   if(t.steps){
     const u=end[0]-start[0],v=end[1]-start[1],l=Math.hypot(u,v);
     for(const [x,y] of p.slice(1,-1))s+=path([[x-.48*v/l,y+.48*u/l],[x+.48*v/l,y-.48*u/l]],ink,1.3);
   }""",
        "   if(t.steps)s+=outdoorRisers(p,path);",
    )
    script = Path(__file__).with_suffix(".js").read_text()
    html = replace_once(
        html, "function terraces(){", script + "\nfunction singleTerrace(){"
    )
    register(folder, data)
    (folder / "index.html").write_text(html)
