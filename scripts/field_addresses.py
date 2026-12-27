"""Adapt fresh, migrated field copies to A3 and H2 without changing A2/H1.

build(field) expects field/solmara.gpkg, field/terraces/terraces.json and a
working addresses pair after landmark promotion and network reanchoring.
Finish the national file first. The H2 signature covers the final A3 bytes.
"""

import argparse
from base64 import b64encode
from collections import defaultdict
from contextlib import closing
import csv
import gzip
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import sqlite3
from zipfile import ZipFile

from osgeo import gdal, ogr

import address_export as export
from map_districts import ADDRESS

A3, H2, PARENT = "2026.8-A3", "2026.8-H2", "2026.8"
SCRIPTS = Path(__file__).resolve().parent


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def check_parent(db):
    if tuple(
        db.execute(
            "SELECT id,parent FROM n.model_releases ORDER BY fid DESC LIMIT 1"
        ).fetchone()
        or ()
    ) != (PARENT, "2026.7"):
        raise ValueError(f"Expected national atlas {PARENT} on 2026.7")


def seal(folder):
    """Use a separate transaction for H2, after committing and closing A3."""
    files = folder / "addresses"
    register = files / "addresses.gpkg"
    housing = files / "housing.gpkg"
    national = folder / "solmara.gpkg"
    for path in (register, housing):
        if (
            path.parent.samefile(ADDRESS.parent)
            or path.is_symlink()
            or path.stat().st_nlink != 1
        ):
            raise ValueError("Use fresh working copies of A2 and H1")
    if (files / "places").exists():
        raise FileExistsError(files / "places")
    with closing(sqlite3.connect(register.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("ATTACH ? AS h", (housing.as_uri() + "?mode=ro",))
        db.execute("ATTACH ? AS n", (national.as_uri() + "?mode=ro",))
        check_parent(db)
        if db.execute("SELECT version,parent FROM edition").fetchall() != [
            ("2026.7-A2", "2026.7")
        ] or db.execute("SELECT version,parent FROM h.housing_edition").fetchall() != [
            ("2026.7-H1", "2026.7-A2")
        ]:
            raise ValueError("Expected A2 and H1 before publication")
        if (
            db.execute("SELECT 1 FROM h.directions LIMIT 1").fetchone()
            or not db.execute(
                "SELECT 1 FROM address_aliases WHERE kind='alternate' LIMIT 1"
            ).fetchone()
        ):
            raise ValueError("Promote the landmark corrections first")
        if db.execute(
            "SELECT edge_id FROM walks EXCEPT SELECT id FROM n.net_edges LIMIT 1"
        ).fetchone():
            raise ValueError("Address walks reference missing national edges")
        db.execute(
            "UPDATE edition SET version=?,parent=?,sha256=?",
            (A3, PARENT, digest(national)),
        )
        db.execute(
            "UPDATE gpkg_contents SET description=? WHERE table_name='walks'",
            (
                "Recorded A3 walks. For routing join walk IDs to walks/effective.csv.gz including terrace distances and first kerb contact at Market Square.",
            ),
        )
        db.execute(
            "UPDATE gpkg_contents SET description=? WHERE table_name='address_aliases'",
            (
                "Previous and disputed wordings. Alternate A2 directions do not indicate a move.",
            ),
        )
    with closing(sqlite3.connect(housing.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute(
            "UPDATE housing_edition SET version=?,parent=?,sha256=?",
            (H2, A3, digest(register)),
        )
        db.execute(
            "UPDATE gpkg_contents SET description=? WHERE table_name='directions'",
            (
                "No overrides. A3 doors carry the updated directions and address_aliases holds the alternatives.",
            ),
        )


def annotate(door, alternates, terrace):
    """Separate alternate wording from the existing dispute and history cases."""
    if alternates:
        door.setdefault("aliases", []).extend(alternates)
        door.setdefault("notes", []).append(
            "Alternate directions from A2 still lead to this entrance."
        )
    if terrace:
        door["terrace"] = {
            k: terrace[k]
            for k in (
                "steps",
                "footprint_pct",
                "after_pct",
                "pad_m",
                "max_wall_m",
                "run_m",
                "length_m",
            )
        }


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected address template at {old!r}")
    return text.replace(old, new)


def view():
    html = (SCRIPTS / "address_view.html").read_text(encoding="utf-8")
    html = replace_once(
        html,
        "<title>Solmara · Address atlas</title>",
        f"<title>Solmara · Field addresses · {A3} · {H2}</title>",
    )
    html = replace_once(html, "<h1>Address atlas</h1>", "<h1>Field addresses</h1>")
    html = replace_once(
        html,
        "<p>Choose a settlement",
        f"<p>Address register {A3} · Homes {H2}</p>\n      <p>Choose a settlement",
    )
    html = replace_once(
        html,
        '<option value="market">Marindi · Market stalls</option>',
        '<option value="market">Marindi · Market stalls</option>\n    <option value="terrace">Alvindi · Terrace steps</option>',
    )
    html = replace_once(
        html,
        'market:["ST-0516","MK-001","Stall 12"],',
        'market:["ST-0516","MK-001","Stall 12"],\n  terrace:["LC-040303-01","D-040303-01-04743"],',
    )
    return replace_once(
        html,
        '$("notes").replaceChildren();',
        """$("notes").replaceChildren();
  if (door.terrace) {
    const t=door.terrace;
    const steps=t.steps?t.steps+" steps":"no steps in this design";
    $("access").textContent="To the gate · "+steps;
    append($("notes"),"strong","Modelled terrace");
    append($("notes"),"p","Ground slope under the roof falls from "+t.footprint_pct.toFixed(1)+"% to "+
      t.after_pct.toFixed(1)+"% on a level pad at "+t.pad_m.toFixed(1)+" m. The highest retaining edge is "+
      t.max_wall_m.toFixed(1)+" m.");
    append($("notes"),"p","Door to gate measures "+t.run_m.toFixed(1)+" m on the map and "+
      t.length_m.toFixed(1)+" m along the design. Terrain flags and the walk grade below use the original 100 m grid. Check access and structural stability on site.");
  }""",
    )


def search_script():
    # Keep the original CLI's edition guard intact in the old distribution.
    text = (SCRIPTS / "address_search.py").read_text(encoding="utf-8")
    return replace_once(
        text, 'version != "2026.7-H1"', f'(version, parent) != ("{H2}", "{A3}")'
    )


def projects(files):
    """Relocate both portable styled projects without opening a writable GIS session."""
    for name, version in (("Addresses", A3), ("Housing", H2)):
        with (
            ZipFile(ADDRESS.parent / f"{name}.qgz") as src,
            ZipFile(files / f"{name}.qgz", "x") as dst,
        ):
            for entry in src.infolist():
                data = src.read(entry)
                if entry.filename == f"{name}.qgs":
                    old = b"../current/solmara.gpkg"
                    if old not in data:
                        raise ValueError(f"Missing national context in {name}")
                    data = data.replace(old, b"../solmara.gpkg")
                    data = data.replace(
                        "Solmara · ".encode(), f"Solmara · {version} · ".encode()
                    )
                dst.writestr(entry, data)


def kerb(door, join, nodes):
    """Stop the public map at the first road junction without altering shared tails."""
    x, y = float(join["easting"]), float(join["northing"])
    path = list(door["path"])
    at = door["tail"]
    while abs(path[-2] - x) > 0.01 or abs(path[-1] - y) > 0.01:
        if at is None:
            raise ValueError(f"Missing kerb vertex for {door.get('id')}")
        a, b, at = nodes[at]
        path.extend((a, b))
    door.update(
        edge=join["edge_id"], distance=float(join["effective_m"]), path=path, tail=None
    )
    if float(join["plan_m"]) > door["distance"] + 0.01:
        door.setdefault("notes", []).append(
            f"The walk joins Market Square at the first kerb. The recorded path continues along the road for a total of {float(join['plan_m']):.1f} m."
        )


def write_view(files, db, atlas, terraces):
    with (files.parent / "walks/market_joins.csv").open() as stream:
        joins = {r["door_id"]: r for r in csv.DictReader(stream)}
    # The A2 exporter treats every non-former alias as a dispute. Feed it
    # only the original kinds, then add alternate phrases to its search keys.
    aliases = defaultdict(list)
    for door, label in db.execute(
        "SELECT door_id,label FROM address_aliases WHERE kind='alternate' ORDER BY fid"
    ):
        aliases[door].append(label)
    db.execute(
        "CREATE TEMP VIEW address_aliases AS SELECT * FROM main.address_aliases WHERE kind<>'alternate'"
    )
    paths = files / "places"
    paths.mkdir()
    index = []
    for row in export.rows(db, "localities"):
        place = {k: row[k] for k in row.keys() if k not in ("fid", "geom")}
        place.update(cases=[], version=A3)
        place["x"], place["y"] = export.flat(export.geom(row["geom"]))
        data = export.payload(db, atlas, place)
        for door in data["doors"]:
            key = door["id"]
            if key in joins:
                kerb(door, joins.pop(key), data["nodes"])
            site = terraces.pop(key, None)
            if site and (
                site["building_id"] != data["buildings"][door["b"]][0]
                or site["place_id"] != row["id"]
            ):
                raise ValueError(f"Terrace building mismatch at {key}")
            annotate(door, aliases.pop(key, []), site)
        body = b64encode(
            gzip.compress(export.encode(data).encode(), compresslevel=5, mtime=0)
        ).decode()
        (paths / f"{row['id']}.js").write_text(
            f'window.inflatePlace("{row["id"]}","{body}");\n', encoding="utf-8"
        )
        index.append(place)
    if terraces or aliases or joins:
        raise ValueError("Unlinked terraces, kerbs or alternate directions")
    (files / "index.js").write_text(
        export.LOADER + "window.addressIndex(" + export.encode(index) + ");\n",
        encoding="utf-8",
    )
    (files / "Addresses.html").write_text(view(), encoding="utf-8")
    (files / "address_search.py").write_text(search_script(), encoding="utf-8")
    for name in ("market", "details", "elevation", "exercise"):
        shutil.copyfile(SCRIPTS / f"address_{name}.js", files / f"{name}.js")
    return len(index)


def build(folder):
    folder = Path(folder).resolve()
    files = folder / "addresses"
    import field_walks

    seal(folder)
    field_walks.build(folder)
    sites = json.loads((folder / "terraces/terraces.json").read_text(encoding="utf-8"))[
        "sites"
    ]
    terraces = {r["door_id"]: r for r in sites.values()}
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
        source.row_factory = sqlite3.Row
        db.row_factory = sqlite3.Row
        db.execute("ATTACH ? AS h", ((files / "housing.gpkg").as_uri() + "?mode=ro",))
        export.write_counts(files, db)
        with (files / "housing.csv").open("x", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            cols = "place_id,setting,kind,roof,form,wall,base"
            writer.writerow([*cols.split(","), "buildings"])
            writer.writerows(
                db.execute(
                    f"SELECT {cols},count(*) FROM h.homes GROUP BY {cols} ORDER BY {cols}"
                )
            )
        count = write_view(files, db, export.Atlas(source), terraces)
    projects(files)
    return dict(addresses=A3, housing=H2, places=count, terraces=len(sites))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(build(cli.parse_args().folder))
