"""Export the offline address atlas from a sealed G2 reference folder."""

import argparse
from base64 import b64encode
from collections import defaultdict
from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import re
import shutil
import sqlite3
from xml.sax.saxutils import quoteattr
from zipfile import ZipFile

from osgeo import gdal, ogr
import shapely as sh
from shapely.ops import substring

import address_export as export
import field_addresses as field
from field_addresses import replace_once
from reference_register import ADDRESS, HOMES, NATIONAL

STEPS = "Steps on local lanes are unknown. Only terrace walks count steps from door to gate."


def verify_sources(folder, db, atlas):
    files = folder / "addresses"
    if (
        atlas.execute(
            "SELECT id FROM model_releases ORDER BY fid DESC LIMIT 1"
        ).fetchone()[0]
        != NATIONAL
    ):
        raise ValueError(f"Expected national {NATIONAL}")
    for table, version, parent, path in (
        ("edition", ADDRESS, NATIONAL, folder / "solmara.gpkg"),
        ("h.housing_edition", HOMES, ADDRESS, files / "addresses.gpkg"),
    ):
        rows = db.execute(f"SELECT version,parent,sha256 FROM {table}").fetchall()
        if rows != [(version, parent, field.digest(path))]:
            raise ValueError(f"Expected {version} with matching {parent} digest")
    if db.execute("SELECT 1 FROM h.directions LIMIT 1").fetchone():
        raise ValueError("Current labels must be in the register")


def effective_walks(db, rows):
    """Use one set of distances for the cards and settlement means.

    Only the line itself remains the recorded plan here. Cut it at the
    first contact after the gate for the small set of Market Square walks.
    """
    db.execute("""CREATE TEMP TABLE routes(
        id TEXT PRIMARY KEY,door_id TEXT UNIQUE,place_id TEXT,edge_id TEXT,
        plan_m REAL NOT NULL,effective_m REAL NOT NULL CHECK(effective_m>=0))""")
    db.executemany(
        "INSERT INTO routes VALUES(?,?,?,?,?,?)",
        (
            (
                r["walk_id"],
                r["door_id"],
                r["place_id"],
                r["edge_id"],
                float(r["plan_m"]),
                float(r["effective_m"]),
            )
            for r in rows
        ),
    )
    db.execute("""CREATE TEMP VIEW walks AS
        SELECT w.fid,w.id,w.geom,w.door_id,w.place_id,r.edge_id,
               r.effective_m AS distance_m,w.max_grade_pct
        FROM main.walks w JOIN routes r USING(id,door_id,place_id)
        WHERE w.distance_m=r.plan_m""")
    check = db.execute(
        "SELECT (SELECT count(*) FROM main.walks),(SELECT count(*) FROM routes),(SELECT count(*) FROM walks)"
    ).fetchone()
    if len(set(check)) != 1:
        raise ValueError(
            "Effective walk IDs or plan lengths disagree with the register"
        )


def kerb(door, join, path):
    """Intersect the unrounded route, including contacts between vertices."""
    point = sh.Point(float(join["easting"]), float(join["northing"]))
    start, gate, *rest = path.coords
    approach = sh.LineString([start, gate])
    tail = sh.LineString([gate, *rest]) if rest else sh.Point(gate)
    along = tail.project(point) if rest else 0
    effective = float(join["effective_m"])
    if tail.distance(point) > 0.001 or abs(approach.length + along - effective) > 0.001:
        raise ValueError(f"Unexpected kerb contact at {door['id']}")
    coords = [start, gate]
    if along:
        coords.extend(list(substring(tail, 0, along).coords)[1:])
    door.update(
        edge=join["edge_id"],
        distance=effective,
        tail=None,
        path=export.flat(sh.LineString(coords)),
    )
    plan = float(join["plan_m"])
    if plan > effective + 0.01:
        door.setdefault("notes", []).append(
            f"The walk joins Market Square at the first kerb. The full recorded approach measures {plan:.1f} m."
        )


def annotate(door, historic, site, split):
    field.annotate(door, [], site)
    if historic:
        door.setdefault("aliases", []).extend(historic)
        door["historic"] = historic
    if split:
        door["terrace"].update(
            {key: split[key] for key in ("rear_m", "internal_risers")}
        )


def page():
    html = field.view().replace(field.A3, ADDRESS).replace(field.H2, HOMES)
    html = replace_once(
        html,
        'door.grade+"% · 100 m grid"',
        'door.grade+"% · "+(place.id==="ST-0904"?"25 m":"100 m")+" grid"',
    )
    html = html.replace("Field addresses", "Reference addresses")
    html = replace_once(
        html, "<p>Address register", f"<p>Layout {NATIONAL} · Address register"
    )
    html = replace_once(
        html,
        '<button id="landing"',
        f'<p id="stepsNote">{STEPS}</p>\n    <button id="landing"',
    )
    html = replace_once(
        html,
        "#landing{",
        "#stepsNote{font-size:13px;color:var(--secondary);margin-top:8px}\n#landing{",
    )
    html = replace_once(
        html,
        '    append($("notes"),"p","Ground slope under the roof falls from "',
        '''    if (t.internal_risers) {
      append($("notes"),"p","Split level · 2026.8-S1. The entry is at "+t.pad_m.toFixed(2)+
        " m and the rear floor at "+t.rear_m.toFixed(2)+" m. There are "+t.internal_risers+
        " internal steps. The highest retaining edge is "+t.max_wall_m.toFixed(2)+
        " m. The walk starts outside the door.");
    } else append($("notes"),"p","Ground slope under the roof falls from "''',
    )
    html = replace_once(
        html,
        '  if (door.aliases?.length) append($("notes"),"p","Also indexed as "+door.aliases.join(" · "));',
        """  if (door.historic?.length) {
    append($("notes"),"strong","Historic wording");
    append($("notes"),"p",door.historic.join(" · "));
    append($("notes"),"p","This wording comes from an earlier layout. Use the address above for a visit.");
  }""",
    )
    # Show the warning before selection, even if a unit was part of the query.
    html = replace_once(
        html,
        "found.push({door,unit:unit[0],rank:rest?1:0});",
        "found.push({door,unit:unit[0],match:rest?find(rest)?.[0]:null,rank:rest?1:0});",
    )
    html = replace_once(
        html,
        "match!==door.label && match!==door.site",
        """door.historic?.includes(match)?"Historic · "+match:
      match!==door.label && match!==door.site""",
    )
    return html


def search_script():
    text = field.search_script().replace(field.A3, ADDRESS).replace(field.H2, HOMES)
    text = replace_once(
        text,
        "    housing = path.with_name(",
        f'''    if tuple(db.execute("SELECT version,parent FROM edition").fetchone() or ()) != ("{ADDRESS}", "{NATIONAL}"):
        db.close()
        raise ValueError("Expected the {ADDRESS} register on {NATIONAL}")
    housing = path.with_name(''',
    )
    text = replace_once(
        text,
        'history[row["door_id"]].append(dict(row))',
        """alias = dict(row)
        if alias["kind"] == "alternate":
            alias["kind"] = "historic"
        history[row["door_id"]].append(alias)""",
    )
    return replace_once(
        text,
        '"Modelled entrances help locate a visit.',
        f'"{ADDRESS} · Historic wording is for lookup only. Visit the current address. Modelled entrances help locate a visit.',
    )


def project_xml(xml, version, points):
    """Move the two housing bookmarks tied to a door. Keep QGIS XML intact."""
    text = xml.decode()
    if "../current/solmara.gpkg" not in text:
        raise ValueError("Missing national context")
    text = text.replace("../current/solmara.gpkg", "../solmara.gpkg")
    # Match address_export.context. Access within a property is drawn from
    # the current A4 walk, never from an inherited private regional spur.
    roads = "../solmara.gpkg|layername=net_edges"
    if text.count(roads) != 2:
        raise ValueError("Missing QGIS road source")
    text = text.replace(roads, roads + "|subset=kind != 'approach'")
    text = text.replace("Solmara · ", f"Solmara · {version} · ")
    text = replace_once(
        text,
        "Occupancy includes history.",
        f"Layout {NATIONAL}. Alternate labels are historic lookup keys. Use the current entrance label. "
        f"Walk lines show the full plan. Use ../walks/effective.csv.gz for routing distances. {STEPS} Occupancy includes history.",
    )
    for name, (label, x, y) in points.items():
        match = re.search(r'<Bookmark [^>]*name="' + re.escape(name) + r'"[^>]*>', text)
        if not match:
            raise ValueError(f"Missing bookmark {name}")
        tag = match.group()
        extent = re.search(r'extent="([^"]+)"', tag).group(1)
        old = sh.from_wkt(extent)
        dx, dy = old.centroid.coords[0]
        moved = sh.transform(old, lambda coords: coords + [x - dx, y - dy])
        updated = tag.replace(extent, moved.wkt).replace(
            f'name="{name}"', "name=" + quoteattr(label)
        )
        text = replace_once(text, tag, updated)
    return text.encode()


def projects(files, db):
    points = {}
    for name, key in (
        ("Pine Drive", "D-0649-198873"),
        ("Twin Pepper House", "D-0904-100273"),
    ):
        label, blob = db.execute(
            "SELECT label,geom FROM doors WHERE id=?", (key,)
        ).fetchone()
        points[name] = (label, *export.geom(blob).coords[0])
    for name, version in (("Addresses", ADDRESS), ("Housing", HOMES)):
        with (
            ZipFile(field.ADDRESS.parent / f"{name}.qgz") as src,
            ZipFile(files / f"{name}.qgz", "x") as dst,
        ):
            for entry in src.infolist():
                body = src.read(entry)
                if entry.filename == f"{name}.qgs":
                    body = project_xml(
                        body, version, points if name == "Housing" else {}
                    )
                dst.writestr(entry, body)


def write_places(files, db, atlas, terraces):
    # The original exporter maps unrecognised aliases to disputed claims.
    # Limit its input to those two kinds and join prior layouts separately.
    historic = defaultdict(list)
    for door, label in db.execute(
        "SELECT door_id,label FROM address_aliases WHERE kind='alternate' ORDER BY fid"
    ):
        historic[door].append(label)
    db.execute(
        "CREATE TEMP TABLE address_aliases AS SELECT * FROM main.address_aliases WHERE kind<>'alternate'"
    )
    db.execute("CREATE INDEX temp.alias_by_door ON address_aliases(door_id)")
    with (files.parent / "walks/market_joins.csv").open(encoding="utf-8") as stream:
        joins = {r["door_id"]: r for r in csv.DictReader(stream)}
    sites = {row["door_id"]: row for row in terraces["sites"].values()}
    split = terraces.get("split", {}).copy()
    paths = files / "places"
    paths.mkdir()
    index = []
    for row in export.rows(db, "localities"):
        key = row["id"]
        place = {k: row[k] for k in row.keys() if k not in ("fid", "geom")}
        place.update(cases=[], version=ADDRESS)
        place["x"], place["y"] = export.flat(export.geom(row["geom"]))
        data = export.payload(db, atlas, place)
        for door in data["doors"]:
            did = door["id"]
            if join := joins.pop(did, None):
                if (
                    join["edge_id"] != door["edge"]
                    or float(join["effective_m"]) != door["distance"]
                ):
                    raise ValueError(f"Conflicting kerb records at {did}")
                blob = db.execute(
                    "SELECT geom FROM main.walks WHERE door_id=?", (did,)
                ).fetchone()[0]
                kerb(door, join, export.geom(blob))
            site = sites.pop(did, None)
            building = data["buildings"][door["b"]][0]
            if site and (site["building_id"] != building or site["place_id"] != key):
                raise ValueError(f"Terrace building mismatch at {did}")
            annotate(
                door,
                historic.pop(did, []),
                site,
                split.pop(building, None) if site else None,
            )
        body = b64encode(
            gzip.compress(export.encode(data).encode(), compresslevel=5, mtime=0)
        ).decode()
        (paths / f"{key}.js").write_text(
            f'window.inflatePlace("{key}","{body}");\n', encoding="utf-8"
        )
        index.append(place)
    if sites or split or joins or historic or len(index) != 415:
        raise ValueError("Unlinked terraces, kerbs, historic labels or settlements")
    (files / "index.js").write_text(
        export.LOADER + "window.addressIndex(" + export.encode(index) + ");\n",
        encoding="utf-8",
    )
    return len(index)


def build(folder):
    folder = Path(folder).resolve()
    files = folder / "addresses"
    scripts = ["market", "details", "elevation", "exercise"]
    for name in (
        "places",
        "settlements.csv",
        "housing.csv",
        "index.js",
        "Addresses.html",
        "address_search.py",
        "Addresses.qgz",
        "Housing.qgz",
        *(f"{s}.js" for s in scripts),
    ):
        if (files / name).exists() or (files / name).is_symlink():
            raise FileExistsError(files / name)
    terraces = json.loads(
        (folder / "terraces/terraces.json").read_text(encoding="utf-8")
    )
    with (
        gdal.ExceptionMgr(),
        ogr.ExceptionMgr(),
        closing(
            sqlite3.connect((folder / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
        ) as source,
        closing(
            sqlite3.connect((files / "addresses.gpkg").as_uri() + "?mode=ro", uri=True)
        ) as db,
    ):
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("ATTACH ? AS h", ((files / "housing.gpkg").as_uri() + "?mode=ro",))
        verify_sources(folder, db, source)
        source.row_factory = db.row_factory = sqlite3.Row
        with gzip.open(
            folder / "walks/effective.csv.gz", "rt", encoding="utf-8"
        ) as stream:
            effective_walks(db, csv.DictReader(stream))
        export.write_counts(files, db)
        with (files / "housing.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            cols = "place_id,setting,kind,roof,form,wall,base"
            writer.writerow([*cols.split(","), "buildings"])
            writer.writerows(
                db.execute(
                    f"SELECT {cols},count(*) FROM h.homes GROUP BY {cols} ORDER BY {cols}"
                )
            )
        projects(files, db)
        count = write_places(files, db, export.Atlas(source), terraces)
    (files / "Addresses.html").write_text(page(), encoding="utf-8")
    (files / "address_search.py").write_text(search_script(), encoding="utf-8")
    for name in scripts:
        shutil.copyfile(field.SCRIPTS / f"address_{name}.js", files / f"{name}.js")
    return dict(
        addresses=ADDRESS, housing=HOMES, places=count, terraces=len(terraces["sites"])
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(build(cli.parse_args().folder))
