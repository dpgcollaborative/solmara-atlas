"""Bake Marindi from the field edition and package the file-based 3D viewer."""

import argparse
from contextlib import closing
from hashlib import file_digest
import importlib.util
import json
from pathlib import Path
import re
import shutil
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "explorer"
RELEASE, ADDRESS, HOUSING = "2026.8", "2026.8-A3", "2026.8-H2"


def read(path):
    return sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True)


def housing(data, addresses):
    """Match H2 to A3 by the issued structure key, including unaddressed stores."""
    with (
        closing(read(addresses.with_name("housing.gpkg"))) as db,
        addresses.open("rb") as source,
    ):
        if db.execute(
            "SELECT version,parent,sha256 FROM housing_edition"
        ).fetchall() != [(HOUSING, ADDRESS, file_digest(source, "sha256").hexdigest())]:
            raise ValueError(
                f"Expected matching {HOUSING} housing and {ADDRESS} register"
            )
        db.execute("ATTACH ? AS a", (addresses.as_uri() + "?mode=ro",))
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT coalesce(s.source_id,s.id) AS key, s.id AS structureId,
                   h.roof, h.form, h.wall, h.base, h.height_m, h.setting, h.finish,
                   h.detail, h.kind AS housingKind
            FROM a.structures s JOIN homes h ON s.id=h.id AND s.place_id=h.place_id
            AND s.geom=h.geom AND s.floors=h.floors AND s.built_year=h.built_year
            WHERE s.place_id='ST-0516'
        """)
        structures = {}
        for row in rows:
            profile = dict(row)
            key = profile.pop("key")
            if key in structures:
                raise ValueError(f"Ambiguous housing record for {key}")
            structures[key] = profile
        for building in data["buildings"] + data["additionalBuildings"]:
            key = building["id"]
            if key not in structures:
                raise ValueError(f"Missing or mismatched housing record for {key}")
            building.update(structures.pop(key))
    data["housingVersion"] = HOUSING


def district(national, addresses):
    """Use a private bake module so concurrent exports retain their own paths."""
    national = Path(national).resolve(strict=True)
    addresses = Path(addresses).resolve(strict=True)
    with closing(read(national)) as db:
        if db.execute(
            "SELECT id,parent FROM model_releases ORDER BY fid DESC LIMIT 1"
        ).fetchone() != (RELEASE, "2026.7"):
            raise ValueError(f"Expected national atlas {RELEASE}")
    with closing(read(addresses)) as db:
        if db.execute("SELECT version,parent FROM edition").fetchall() != [
            (ADDRESS, RELEASE)
        ]:
            raise ValueError(f"Expected {ADDRESS} on {RELEASE}")
    spec = importlib.util.spec_from_file_location("marindi_bake", VIEWER / "bake.py")
    bake = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bake)
    bake.PACKAGE = national
    # The field edition retains the national elevation and authored mobile
    # grids. The original exporter verifies the A3 parent byte for byte.
    data = bake.district(addresses)
    housing(data, addresses)
    # Address plans may follow the kerb after the first legal road contact.
    # End the local path where the national route starts, as in the A3 map.
    from field_walks import first_contact, shapes
    from functools import partial

    point = bake.utm_point(partial(bake.local, data["center"]))
    with closing(read(national)) as db:
        ring = shapes(
            [
                db.execute(
                    "SELECT geom FROM market_perimeter WHERE site_id='MK-001'"
                ).fetchone()[0]
            ]
        )[0]
    with closing(read(addresses)) as db:
        rows = db.execute(
            "SELECT door_id,geom FROM walks WHERE place_id='ST-0516'"
        ).fetchall()
    contacts = {}
    for (door, _), geometry in zip(rows, shapes(r[1] for r in rows), strict=True):
        if geometry.intersects(ring) and (
            hit := first_contact(geometry, {"perimeter": ring})
        ):
            contacts[door] = point(hit[3].coords[0])
    for building in data["buildings"] + data["additionalBuildings"]:
        for address in building["addresses"]:
            if (end := contacts.get(address["doorId"])) is not None:
                path = address["path"]
                del path[path.index(end, 1) + 1 :]
    return data


# The field graph has two east entrances missing from the original film set.
# Leave the archive alone and check every adaptation against its source.
MARKET = {
    "marindi/square.js": {
        "for(let j=0;j<9;j++) house(side*30.4,-24+10.2*j,-side*Math.PI/2,j>1);": """
    for(let j=0;j<9;j++){
      // Reserve two passages. Keep the seeds and signs of later shops.
      if(side===1 && [3,5,6].includes(j)){lot++;rand();continue;}
      house(side*30.4,-24+10.2*j,-side*Math.PI/2,j>1);
    }""",
        "kiosk(9,24.8,": "kiosk(10,20.8,",
    },
    "navigation.js": {
        # A shop spans 9.86 m in z on a 10.2 m pitch. Allow clearance at
        # either end of each passage and retain the whole western row.
        """if(x>12.2 && x<13.75 && Math.abs(z-6.75)<1.17)return true;
    if(ax>23.6 && ax<35.8 && z>-29 && z<53)return true;""": """
    const passage=x>0 && ((z>1.8 && z<11.4) || (z>22.2 && z<42));
    if(!passage && ax>23.6 && ax<35.8 && z>-29 && z<63)return true;""",
        "[9,24.8]": "[10,20.8]",
    },
    "life.js": {
        # Recess the cabinet in the bay, clear of the post at z=5.8.
        # Its whole walk-height footprint is inside the hall collision box.
        "atm.position.set(door.x,0,door.z);": """
  atm.position.set(door.x-.92,0,door.z+.23);
  atm.scale.x=.8;""",
        "nav.obstacles.push({x:door.x,z:door.z,radius:1.04});": "",
        "[10.23,24.5,-1.62]": "[11.23,20.5,-1.62]",
        "for (const z of [21.4,27,34,42])": "for (const z of [side===1?23.5:21.4,27,34,42])",
    },
    "journeys.js": {
        "// The regional graph stops at MK-001. At street scale we use its perimeter.": (
            "// Walk to the registered door. Vehicles stop at the perimeter."
        ),
        "const full=explorerPath(trip.points);": """const full=explorerPath(trip.points);
    if(trip.mode==="walk")return full;""",
        """    if(trip.mode==="walk"){
      // Market Walk meets the back of the market. Follow the west pavement
      // and use the south crossing to reach the central aisle.
      if(points.at(-1)[1]<-40)points.push([-18,-45],[-38,-45],[-41,-42]);
      points.push([-41,66],[-38,69],[-3,69],[0,66],[0,29]);
    }
""": "",
    },
}


def application(register):
    """Keep local links and journey descriptions consistent with the new graph."""
    updates = {
        "../data/addresses/Addresses.html": "../addresses/Addresses.html",
        '" m from the door and follows "+(p.wet?"Quay Lane and River Road.":"Market Street and Market Walk.")': '" m from the door. The walk crosses Market Square from the east and ends at the hall entrance."',
        "Playback follows the local streets to the market perimeter.": "The drive includes a final walk from Market Square. Vehicle playback stops at the perimeter.",
        "Rain can also change the walk.": "Rain slows the walk.",
        " adds lanes, gates and homes. ": ' adds lanes, gates and homes. Housing "+data.housingVersion+" supplies roof materials. ',
    }
    if not register:
        updates['$("register").hidden=false;'] = '$("register").hidden=true;'
    return adapt(VIEWER / "app.js", updates)


def adapt(source, updates):
    code = source.read_text(encoding="utf-8")
    for old, new in updates.items():
        if code.count(old) != 1:
            raise ValueError(f"Check the field viewer adaptation for {old}")
        code = code.replace(old, new)
    return code


def write(folder, data):
    """Copy the viewer's actual dependencies. Keep sibling applications independent."""
    out = folder / "explorer"
    out.mkdir()
    shell = (VIEWER / "index.html").read_text(encoding="utf-8")
    shell = shell.replace("../miniature/vendor/three/", "vendor/three/").replace(
        "../marindi/", "marindi/"
    )
    for path in re.findall(r'<script defer src="([^"]+)"></script>', shell) + [
        "screen.css",
        "vendor/three/LICENSE",
    ]:
        if path == "district.js":
            continue
        if path.startswith("vendor/three/"):
            source = ROOT / "miniature" / path
        elif path.startswith("marindi/"):
            source = ROOT / path
        else:
            source = VIEWER / path
        if Path(path).is_absolute() or ".." in Path(path).parts:
            raise ValueError(f"Unexpected viewer asset {path}")
        dest = out / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path == "app.js":
            code = application((folder / "addresses/Addresses.html").is_file())
            dest.write_text(code, encoding="utf-8")
        elif path in MARKET:
            dest.write_text(adapt(source, MARKET[path]), encoding="utf-8")
        else:
            shutil.copyfile(source, dest)
    shutil.copyfile(ROOT / "LICENSE", out / "LICENSE")
    shutil.copyfile(ROOT / "licenses/Azgaar-MIT.txt", out / "Azgaar-MIT.txt")
    (out / "district.js").write_text(
        "globalThis.marindiDistrict = "
        + json.dumps(data, separators=(",", ":"), allow_nan=False)
        + ";\n",
        encoding="utf-8",
    )
    page = out / "index.html"
    page.write_text(shell, encoding="utf-8")
    return page


def build(folder):
    folder = Path(folder)
    return write(
        folder, district(folder / "solmara.gpkg", folder / "addresses/addresses.gpkg")
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(build(cli.parse_args().folder))
