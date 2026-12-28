"""Export locally loadable settlement maps and reports from addresses.gpkg."""

import argparse
from base64 import b64encode
import csv
import gzip
import json
from pathlib import Path
import shutil
import sqlite3

from osgeo import gdal, ogr
import shapely as s

from address_build import Atlas, SOURCE, rows, parts, geom
from address_register import details
from address_search import open_package, has_housing

# Decompress a single settlement at a time. Shared walk suffixes are stored
# once, even when hundreds of yards lead to the same footbridge.
LOADER = """window.inflatePlace=async function(id,body){
  try {
    const bytes=Uint8Array.from(atob(body),c=>c.charCodeAt(0));
    const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    const data=await new Response(stream).json();
    const nodes=data.nodes;
    for(const door of data.doors){
      let at=door.tail;
      while(at!=null){
        const [x,y,next]=nodes[at];
        door.path.push(x,y);
        at=next;
      }
    }
    delete data.nodes;
    window.addressPlace(data);
  } catch(error) {
    window.addressLoadError(id);
    console.error(error);
  }
};
"""


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def flat(g):
    xy = s.get_coordinates(g)
    if g.geom_type == "Polygon":
        xy = s.get_coordinates(g.exterior)[:-1]
    return xy.round(2).ravel().tolist()


def context(a, place, extent):
    areas = []
    lines = []
    key = place["id"]

    def fill(g, kind, name=""):
        for part in parts(g.intersection(extent), "Polygon"):
            areas.append([kind, name, flat(part.simplify(0.25))])

    def line(g, kind, name=""):
        for part in parts(g.intersection(extent), "LineString"):
            lines.append([kind, name, flat(part.simplify(0.08))])

    # Keep coastlines beyond the viewport so the clip cannot look like
    # a straight shoreline when the reader zooms out or follows the ferry.
    for island in s.get_parts(a.land):
        if island.intersects(extent):
            areas.append(["land", "", flat(island.simplify(1))])
    for r, g in a.lakes.within(extent):
        fill(g, "lake", r["name"])
    for _, g in a.fields.within(extent):
        fill(g, "field")
    for _, g in a.parks.within(extent):
        fill(g, "park")
    for g in a.zones[key].values():
        fill(g, "built")
    for r, g in a.contours.within(extent):
        line(g, "contour", str(r["height_m"]))
    for r, g in a.streams.within(extent):
        if r["kind"] == "river":
            line(g, "river", r["river_name"])
    for r, g in a.edges.within(extent):
        if r["kind"] == "approach":
            continue
        kind = (
            "ferry"
            if r["kind"] == "ferry"
            else "trail"
            if r["class"] == "trail"
            else "road"
        )
        if key == "ST-0516":
            g = g.difference(s.Polygon(a.square))
        name = r["name"] if r["kind"] != "access_path" else ""
        line(g, kind, name)
    stops = [[p["name"], *flat(pt)] for p, pt in a.ports.within(extent)]
    return areas, lines, stops


def payload(db, a, place):
    key = place["id"]
    lots = {r["id"]: flat(geom(r["geom"])) for r in rows(db, "lots", key)}
    extent = (
        s.box(*s.union_all(list(a.zones[key].values())).bounds).buffer(1600).envelope
    )
    if key == "ST-0739":
        pt = next(g for r, g in a.ports.items if r["id"] == "PT-0739")
        extent = extent.union(pt.buffer(900)).envelope
    areas, lines, stops = context(a, place, extent)
    enhanced = has_housing(db)
    profiles = {}
    changes = {}
    site = None
    if enhanced:
        place["housing"] = db.execute(
            "select version from h.housing_edition"
        ).fetchone()[0]
        profiles = {
            r[0]: r[1:]
            for r in db.execute(
                "select id,roof,kind,form,wall,base,finish,detail,roof_year,original_roof,extension_year,setting from h.homes where place_id=?",
                (key,),
            )
        }
        changes = {
            r[0]: r[1:]
            for r in db.execute(
                "select door_id,label,previous from h.directions where place_id=?",
                (key,),
            )
        }
        boundary = next(rows(db, "h.shelter_sites", key), None)
        place["shelter"] = bool(boundary)
        if boundary:
            site = dict(
                outline=flat(geom(boundary["geom"])),
                path=flat(geom(next(rows(db, "h.shelter_paths", key))["geom"])),
                pads=[
                    [r["id"], r["initial"], r["recovery"], flat(geom(r["geom"]))]
                    for r in rows(db, "h.shelter_pads", key)
                ],
                phases=dict(
                    db.execute("select phase,label from h.phases order by fid")
                ),
            )
    for r in rows(db, "h.waymarks" if enhanced else "landmarks", key):
        stops.append([r["name"], *flat(geom(r["geom"]))])
    for r in rows(db, "lanes", key):
        kind = r["kind"]
        lines.append([kind, r["name"], flat(geom(r["geom"]).simplify(0.05))])
    buildings = []
    index = {}
    for r in rows(db, "structures", key):
        index[r["id"]] = len(buildings)
        buildings.append(
            [
                r["id"],
                flat(geom(r["geom"])),
                lots[r["parcel_id"]],
                r["use"],
                r["floors"],
                profiles[r["id"]][0] if enhanced else r["roof"],
                r["built_year"],
                r["parcel_id"],
                profiles[r["id"]][1:] if enhanced else None,
            ]
        )
    extra = details(db, key)
    for r in db.execute(
        """SELECT u.door_id,p.id,p.name,u.label FROM premises p JOIN address_units u ON u.id=p.unit_id
                          JOIN doors d ON u.door_id=d.id WHERE d.place_id=? AND u.label IS NOT NULL""",
        (key,),
    ):
        extra[r[0]].setdefault("unitRefs", {}).update({r[1]: r[3], r[2]: r[3]})
    gates = {r["door_id"]: flat(geom(r["geom"])) for r in rows(db, "gates", key)}
    walks = {r["door_id"]: r for r in rows(db, "walks", key)}
    nodes = {}
    doors = []
    for r in rows(db, "doors", key):
        did = r["id"]
        x, y = flat(geom(r["geom"]))
        gx, gy = gates[did]
        d = dict(
            id=did,
            b=index[r["building_id"]],
            label=r["label"],
            state=r["number_state"],
            basis=r["basis"],
            access=r["access_point"],
            x=x,
            y=y,
            gx=gx,
            gy=gy,
            path=[],
            households=r["households"],
            residents=r["residents"],
            neighbourhood=r["neighbourhood"],
            hazards=r["exposure"].split("|") if r["exposure"] else [],
        )
        if r["site_id"]:
            d["site"] = r["site_id"]
        if did in walks:
            w = walks[did]
            d.update(
                edge=w["edge_id"],
                path=[x, y, gx, gy],
                distance=w["distance_m"],
                grade=w["max_grade_pct"],
            )
            # Preserve the door and gate separately from the common tail.
            path = flat(geom(w["geom"]))
            tail = None
            for j in range(len(path) - 2, 2, -2):
                node = (path[j], path[j + 1], tail)
                tail = nodes.setdefault(node, len(nodes))
            d["tail"] = tail
        if did in extra:
            d.update({k: v for k, v in extra[did].items() if v})
            if "case" in d:
                place["cases"].append([d["case"], did])
        if did in changes:
            d["label"], previous = changes[did]
            d.setdefault("aliases", []).append(previous)
        doors.append(d)
    return dict(
        id=key,
        buildings=buildings,
        doors=doors,
        areas=areas,
        lines=lines,
        stops=stops,
        nodes=list(nodes),
        site=site,
    )


def export(folder):
    gdal.UseExceptions()
    ogr.UseExceptions()
    db = open_package(folder / "addresses.gpkg")
    db.row_factory = sqlite3.Row
    source = sqlite3.connect(f"file:{SOURCE}?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    atlas = Atlas(source)
    (folder / "places").mkdir(exist_ok=True)
    [(version,)] = db.execute("select version from edition")
    index = []
    for row in rows(db, "localities"):
        place = {k: row[k] for k in row.keys() if k not in ("fid", "geom")}
        place.update(cases=[], version=version)
        place["x"], place["y"] = flat(geom(row["geom"]))
        data = payload(db, atlas, place)
        body = b64encode(
            gzip.compress(encode(data).encode(), compresslevel=5, mtime=0)
        ).decode()
        (folder / "places" / f"{row['id']}.js").write_text(
            f'window.inflatePlace("{row["id"]}","{body}");\n'
        )
        index.append(place)
    (folder / "index.js").write_text(
        LOADER + "window.addressIndex(" + encode(index) + ");\n"
    )
    shutil.copyfile(Path(__file__).with_name("address_market.js"), folder / "market.js")
    shutil.copyfile(
        Path(__file__).with_name("address_view.html"), folder / "Addresses.html"
    )
    for name in ("details", "elevation", "exercise"):
        shutil.copyfile(
            Path(__file__).with_name(f"address_{name}.js"), folder / f"{name}.js"
        )
    write_counts(folder, db)
    db.close()
    print("Exported", len(index), "settlements")


def write_counts(folder, db):
    report = db.execute("""WITH profile AS (
      SELECT d.place_id, count(*) AS doors, count(w.id) AS linked,
        sum(d.number_state='assigned') AS numbered, sum(d.number_state='unknown') AS unknown_number,
        sum(d.number_state='inapplicable') AS no_number, round(avg(w.distance_m),1) AS mean_walk_m,
        sum(CASE WHEN w.id IS NULL THEN d.residents ELSE 0 END) AS unlinked_residents,
        sum(CASE WHEN d.exposure LIKE '%Low coast%' THEN d.residents ELSE 0 END) AS low_coast_residents,
        count(w.id)-count(w.max_grade_pct) AS unknown_grade_walks,
        sum(CASE WHEN w.id IS NOT NULL AND w.max_grade_pct IS NULL THEN d.households ELSE 0 END) AS unknown_grade_households,
        sum(CASE WHEN w.id IS NOT NULL AND w.max_grade_pct IS NULL THEN d.residents ELSE 0 END) AS unknown_grade_residents,
        sum(CASE WHEN w.max_grade_pct>25 THEN d.residents ELSE 0 END) AS steep_walk_residents
      FROM doors d LEFT JOIN walks w ON w.door_id=d.id GROUP BY d.place_id)
      SELECT l.name,l.commune_code,l.postcode,l.zone,l.households,l.residents,round(l.area_ha,2) AS residential_ha,
      round(l.households/l.area_ha,1) AS households_per_ha,profile.* FROM localities l JOIN profile ON profile.place_id=l.id ORDER BY l.id""")
    with (folder / "settlements.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([d[0] for d in report.description])
        writer.writerows(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    export(parser.parse_args().directory)
