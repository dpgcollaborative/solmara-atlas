"""Offline detail maps in metres, with the original traces available on demand."""

from collections import defaultdict
from contextlib import closing
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import shapely as sh

import national_catalog as nc
from map_districts import shapes
from place_setting import grid, UTM
from site_terraces import ground
from field_network import PARENT


def load(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def xy(p):
    return [round(float(x), 3) for x in p[:2]]


def paths(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return paths(g.exterior)
    if g.geom_type in {"LineString", "LinearRing"}:
        return [[xy(q) for q in g.coords]]
    if g.geom_type == "Point":
        return []
    return [part for geom in g.geoms for part in paths(geom)]


def indices(db, table, field="id", where="", params=(), geo=False):
    rows = db.execute(f"SELECT {field},geom FROM {table} " + where, params).fetchall()
    geom = shapes(r[-1] for r in rows)
    if geo:
        geom = sh.transform(geom, UTM, interleaved=False)
    return {r[0]: g for r, g in zip(rows, geom, strict=True)}


def streets(db):
    roads = indices(db, "net_edges", geo=True)
    cats = {
        k: ("road" if v else "trail")
        for k, v in db.execute("SELECT id,dry_vehicle FROM net_edges")
    }
    return roads, cats


def detail(address, place):
    return {
        key: indices(address, table, where="WHERE place_id=?", params=(place,))
        for key, table in (
            ("houses", "structures"),
            ("lanes", "lanes"),
            ("lots", "lots"),
            ("doors", "doors"),
            ("marks", "landmarks"),
        )
    }


def crop(info, network, centre, w, omit=()):
    x, y = centre
    box = sh.box(x - w * 0.56, y - w * 0.375, x + w * 0.56, y + w * 0.375)
    result = dict(centre=xy(centre), width=round(w, 3))
    for key in ("lots", "houses", "lanes"):
        source = info[key]
        hits = np.flatnonzero(sh.intersects(list(source.values()), box))
        ids = list(source)
        result[key] = [part for i in hits for part in paths(source[ids[i]])]
    roads, cats = network
    result.update(road=[], trail=[])
    for eid, g in roads.items():
        if eid not in omit and box.intersects(g):
            result[cats[eid]].extend(paths(g.intersection(box)))
    return result


def relief(centre, width, dem, transform):
    # Intersect 1 m contour levels with the sampled background, without
    # implying the national elevation grid resolves building-scale details.
    x, y = centre
    eps = 1
    ref = np.array([[x - eps, y], [x + eps, y], [x, y - eps], [x, y + eps]])
    a, b, c, d = ground(ref, dem, transform)
    change_x = abs(b - a) > abs(d - c)
    u = np.linspace(-width * 0.55, width * 0.55, 41)
    xx, yy = np.meshgrid(x + u, y + u)
    z = ground(np.stack([xx.ravel(), yy.ravel()], axis=1), dem, transform).reshape(
        xx.shape
    )
    if not change_x:
        z = z.T
    result = []
    for level in range(int(np.ceil(z.min())), int(z.max() + 1)):
        line = []
        for t, values in zip(u, z, strict=True):
            if values.min() <= level <= values.max():
                axis = (
                    np.interp(level, values, u)
                    if values[0] < values[-1]
                    else np.interp(level, values[::-1], u[::-1])
                )
                line.append(xy([x + axis, y + t] if change_x else [x + t, y + axis]))
        if len(line) > 1:
            result.append([level, line])
    return result


def sites(field, a, network, names):
    dem, tr = grid("elevation")
    result = []
    times = {t["walk_id"]: t for t in load(field / "walks/changes.csv")}
    with closing(nc.read(field / "terraces/terraces.gpkg")) as db:
        areas = indices(db, "terraces", "building_id")
        approaches = indices(db, "approaches", "building_id")
    entries = json.loads((field / "terraces/terraces.json").read_text())["sites"]
    previous = None
    for key, t in sorted(entries.items(), key=lambda item: item[1]["place_id"]):
        place = t["place_id"]
        if previous != place:
            neighborhood = detail(a, place)
            previous = place
        house = neighborhood["houses"][key]
        path = approaches[key]
        gate = np.array(path.coords[-1][:2])
        door = np.array(path.coords[0][:2])
        c = np.array(house.centroid.coords[0])
        bounds = areas[key].bounds
        centre = ((bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2)
        span = max(52, (bounds[2] - bounds[0]) * 1.75, (bounds[3] - bounds[1]) * 2.4)
        along = (gate - door) / np.linalg.norm(gate - door)
        starter = (door - c) / np.linalg.norm(door - c)
        line = sh.LineString([door - starter * 80, door])
        back = house.intersection(line).length
        edge = areas[key].intersection(line).length
        xs = np.linspace(-edge - 4, t["run_m"] + 4, 101)
        world = door + np.where((xs <= 0)[:, None], starter, along) * xs[:, None]
        heights = ground(world, dem, tr)
        coords = sh.get_coordinates(path, include_z=True)
        finished = [[-round(edge, 3), t["pad_m"]]] + [
            xy([np.linalg.norm(r[:2] - door), r[2]]) for r in coords
        ]
        walk = times[t["walk_id"]]
        result.append(
            t
            | crop(neighborhood, network, centre, span)
            | dict(
                name=names[place],
                contours=relief(centre, span, dem, tr),
                pad=paths(areas[key]),
                house=paths(house),
                parcel=paths(neighborhood["lots"][t["parcel_id"]]),
                approach=paths(path),
                door=xy(door),
                gate=xy(gate),
                roof_back=round(back, 3),
                profile=finished,
                original=[xy(p) for p in zip(xs, heights)],
                rainy=float(walk["rainy_hospital_min"]),
                dry=float(walk["dry_hospital_min"]),
            )
        )
    return sorted(result, key=lambda r: (-r["steps"], r["name"]))


def marks(field, a, network, names):
    changes = load(field / "landmarks/landmark_changes.csv")
    directions = defaultdict(list)
    for r in load(field / "landmarks/direction_changes.csv"):
        directions[r["landmark_id"]].append(r)
    result = []
    previous = None
    for r in changes:
        place = r["place_id"]
        if place != previous:
            local = detail(a, place)
            previous = place
        pos = local["marks"][r["landmark_id"]]
        records = directions[r["landmark_id"]]
        for pair in records:
            pair["xy"] = xy(local["doors"][pair["door_id"]].coords[0])
        distance = max([pos.distance(sh.Point(row["xy"])) for row in records] + [90])
        result.append(
            r
            | crop(local, network, pos.coords[0], distance * 3.65)
            | dict(place=names[place], directions=records)
        )
    return sorted(result, key=lambda r: (not r["directions"], r["place"], r["name"]))


def directions(trip, paths):
    """Combine contiguous legs on one street without losing the turns at the square."""
    compass = (
        "east",
        "northeast",
        "north",
        "northwest",
        "west",
        "southwest",
        "south",
        "southeast",
    )
    result = []
    for i, (step, (mode, line)) in enumerate(zip(trip["steps"], paths, strict=True)):
        name = step["name"]
        if i == 0:
            name = trip["steps"][1]["name"] + " approach"
        elif i == len(paths) - 1:
            name = {"MK-001": "the hall’s south door", "AT-002": "the east ATM"}[name]
        theta = np.arctan2(line[-1][1] - line[0][1], line[-1][0] - line[0][0])
        heading = compass[round(theta * 4 / np.pi) % 8]
        key = dict(name=name, mode=mode, heading=heading)
        if not result or any(result[-1][k] != v for k, v in key.items()):
            result.append(key | dict(metres=0, minutes=0))
        result[-1]["metres"] += step["metres"]
        result[-1]["minutes"] += step["minutes"]
    return result


def market(field, a, national, network):
    local = detail(a, "ST-0516")
    hall = local["houses"]["B-0516-10948"]
    centre = hall.centroid.coords[0]
    with closing(nc.read(field / "market/market.gpkg")) as db:
        ring = indices(db, "net_edges", where="WHERE name='Market Square'")
        stops = indices(db, "net_stops")
        retired = {
            r[0] for r in db.execute("select distinct old_edge from market_links")
        }
    with closing(nc.read(PARENT / "solmara.gpkg")) as db:
        old = indices(db, "net_edges", geo=True)
    journeys = json.loads((field / "market/journeys.json").read_text())
    trips = []
    for j in journeys:
        steps = [
            (
                s["mode"],
                paths(
                    sh.transform(
                        sh.LineString(s["coordinates"]), UTM, interleaved=False
                    )
                )[0],
            )
            for s in j["steps"]
        ]
        trips.append(
            {k: j[k] for k in ("destination", "season", "mode", "metres", "minutes")}
            | dict(path=steps, directions=directions(j, steps))
        )
    home = trips[0]["path"][0][1][0]
    (origin,) = {j["origin"] for j in journeys}
    (address,) = national.execute(
        "SELECT address_id FROM household_links WHERE id=?", (origin,)
    ).fetchone()
    ((door, label),) = a.execute(
        "SELECT id,label FROM doors WHERE source_id=? AND place_id='ST-0516'",
        (address,),
    ).fetchall()
    offset = local["doors"][door].distance(sh.Point(home))

    def scale(cx, cy, width):
        box = sh.box(cx - width, cy - width, cx + width, cy + width)
        return crop(local, network, (cx, cy), width, set(ring)) | dict(
            hall=paths(hall),
            old=[paths(old[k].intersection(box))[0] for k in sorted(retired)],
            ring=[paths(line)[0] for line in ring.values()],
            stops={k: xy(g.coords[0]) for k, g in stops.items()},
            home=home,
        )

    x, y = centre
    return dict(
        market=scale(x, y, 318),
        district=scale((x + home[0]) / 2, (y + home[1]) / 2, 724),
        trips=trips,
        start=dict(id=door, label=label, offset=round(offset, 3)),
    )


def dataset(field):
    with (
        closing(nc.read(field / "addresses/addresses.gpkg")) as a,
        closing(nc.read(field / "solmara.gpkg")) as db,
    ):
        names = dict(a.execute("select id,name from localities"))
        network = streets(db)
        return market(field, a, db, network) | dict(
            terraces=sites(field, a, network, names),
            landmarks=marks(field, a, network, names),
        )


def build(field):
    template = Path(__file__).with_suffix(".html").read_text()
    raw = json.dumps(
        dataset(field), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    (field / "index.html").write_text(template.replace("%%VIEW%%", raw))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    build(cli.parse_args().field.resolve())
