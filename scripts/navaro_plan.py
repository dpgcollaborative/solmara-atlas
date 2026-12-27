"""Build the reversible Navaro streets study from the selected Atlas editions."""

import base64
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3

import numpy as np
import shapely as s
import navaro_layout as layout

DATA = Path(__file__).resolve().parents[1] / "data"
CENTRE = (408191.21, 8881772.08)


def character(name, x, y):
    # These are design choices for continuous streets, not new boundaries.
    if name == "Western extension":
        return "hills"
    if 406890 <= x <= 407575 and 8881300 <= y <= 8881790:
        return "civic"
    if name == "Port centre" or (x >= 407560 and y <= 8881990 and name == "North east"):
        return "port"
    if name == "South west" or (name == "North east" and y >= 8883620):
        return "courts"
    return "residential"


def pairs(flat):
    return np.asarray(flat).reshape(-1, 2)


def checked_file(name, manifest):
    path = DATA / "reference" / name
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != manifest[name]:
            raise ValueError(f"Changed reference input {name}")
    return path


def polygon(blob):
    # GeoPackageBinary WKB follows the 8-byte header and the optional envelope.
    return s.from_wkb(blob[8 + 8 * (0, 4, 6, 6, 8)[(blob[3] >> 1) & 7] :])


def reference(context):
    base = DATA / "reference"
    hashes = (base / "SHA256SUMS").read_bytes()
    if hashlib.sha256(hashes).hexdigest() != context["reference"][0]:
        raise ValueError("Re-export urban source for this G2 release")
    manifest = {
        n: h for h, n in (r.split("  ", 1) for r in hashes.decode().splitlines())
    }
    place = context["place"]
    if place != "ST-0649":
        raise ValueError("Review local rules and protected sites for this settlement")
    chunk = checked_file(f"addresses/places/{place}.js", manifest)
    raw = json.loads(
        gzip.decompress(
            base64.b64decode(chunk.read_text().split('"')[3], validate=True)
        )
    )
    gpkg = checked_file("addresses/addresses.gpkg", manifest)
    db = sqlite3.connect(gpkg.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        # Adjacent G2 settlements interlock with the capital, especially Rava.
        xy = np.array([(e["x"], e["y"]) for e in raw["doors"]])
        west, south = xy.min(axis=0) - 125
        east, north = xy.max(axis=0) + 125
        foreign = [
            polygon(b)
            for (b,) in db.execute(
                """SELECT geom FROM lots INNER JOIN rtree_lots_geom
            ON lots.fid=rtree_lots_geom.id WHERE place_id<>? AND minx<? AND maxx>?
            AND miny<? AND maxy>? ORDER BY fid""",
                (place, east, west, north, south),
            )
        ]
    finally:
        db.close()
    return raw, foreign


def protected(door, building, anchors, compounds):
    # This study can change a synthetic residential plan, even when a national
    # sample also includes the house. The original locations and their hazard
    # estimates always live on the register side of the comparison.
    return bool(
        door.get("notes")
        or door.get("case")
        or door.get("site")
        or door.get("basis") != "generated"
        or door["id"] in anchors
        or building[7] in compounds
        or building[3] not in ("housing", "mixed")
    )


class City:
    """Door-order arrays keep the same map between plan and register."""

    def __init__(self, source):
        contents = Path(source).read_bytes()
        self.key = hashlib.sha256(contents).hexdigest()
        c = self.context = json.loads(contents)
        raw, foreign = reference(c)
        self.raw = raw
        d = raw["doors"]
        buildings = raw["buildings"]
        self.gates = np.array([[a["gx"], a["gy"]] for a in d])
        self.doors = np.array([[a["x"], a["y"]] for a in d])
        self.blocks = [buildings[a["b"]] for a in d]
        self.rings = [pairs(b[1]) for b in self.blocks]
        self.lots = np.array([s.Polygon(pairs(b[2])) for b in self.blocks])
        self.face = layout.fronts(self.rings, self.doors, self.gates, self.lots)
        self.kind = np.array([b[8][0] for b in self.blocks])
        self.district = np.array(
            [character(v["neighbourhood"], v["gx"], v["gy"]) for v in d]
        )
        self.doc = np.array([v["label"] for v in d])
        anchors = set(c["lock"])
        stores = {b[7] for b in buildings if b[3] == "store"}
        self.locked = np.array(
            [protected(v, b, anchors, stores) for v, b in zip(d, self.blocks)]
        )
        records = [
            (k, name, s.LineString(pairs(coords)))
            for k, name, coords in raw["lines"]
            if k in ("lane", "road", "path", "link", "trail", "jetty")
        ]
        self.lanes = np.array([r[2] for r in records])
        self.types = np.array([r[0] for r in records])
        self.names = np.array([r[1] for r in records])
        self.parks = [
            s.Polygon(pairs(coords)) for k, _, coords in raw["areas"] if k == "park"
        ]
        self.land = s.Polygon(c["land"][0]).intersection(s.Polygon(c["coast"]))
        s.prepare(self.land)
        self.walk = s.LineString(c["walk"])
        site = raw["site"]
        self.shelter = [
            s.Polygon(pairs(site["outline"])),
            s.LineString(pairs(site["path"])).buffer(1.0),
        ]
        self.water = [s.LineString(r).buffer(14) for r in c["rivers"]] + [
            s.Polygon(r) for r in c["lakes"]
        ]
        self.water.extend(
            s.LineString(pairs(r)).buffer(14)
            for k, _, r in raw["lines"]
            if k == "river"
        )
        self.barriers = [
            *self.parks,
            *self.shelter,
            *self.water,
            *foreign,
            *[s.Polygon(f) for f in c["fields"]],
        ]
        self.exclusions = [
            *self.barriers,
            self.walk.buffer(1.3),
            *[s.LineString(r).buffer(4) for r in c["regional"]],
            *[s.Point(pt).buffer(3) for pt in c["sites"]],
        ]


CHARACTERS = ("port", "civic", "residential", "courts", "hills")


def plan_trees(c, p, network, paths):
    # Carry park groves and garden trees with their ground. Test each crown
    # again after the move, including any intervening gate access.
    from navaro_planting import planting, shared_courts

    existing = np.asarray(c.context["trees"])
    xy = existing[:, :2].copy()
    i, j = s.STRtree(c.lots).query(s.points(xy), predicate="within")
    turns = layout.rotate(c.face[j], p.face[j])
    xy[i] = np.einsum("ni,nij->nj", xy[i] - c.gates[j], turns) + p.gates[j]
    xy = np.round(xy, 2)
    points = s.points(xy)
    radius = existing[:, 2]
    walkways = [
        s.LineString(path) for path in paths if len(path) > 1 and path[0] != path[-1]
    ]
    veto = np.zeros(len(points), bool)
    for shapes, margin in [(network, 1.3), (walkways, 0.35), ([c.walk], 1.3)]:
        conflicts, _ = s.STRtree(shapes).query(
            points, predicate="dwithin", distance=radius + margin
        )
        veto[conflicts] = True
    kept = np.column_stack([xy, radius])[~veto].tolist()
    additions, lawns = planting(c, p.lots, p.gates, network, paths)
    courts, court_links = shared_courts(
        p.lots,
        p.gates,
        p.face,
        c.district,
        paths,
        network,
        c.land,
        [*c.exclusions, *lawns],
    )
    tree = s.STRtree([*courts, *court_links])
    if additions:
        rows = np.array(additions)
        eligible = np.ones(len(rows), bool)
        eligible[
            tree.query(
                s.points(rows[:, :2]), predicate="dwithin", distance=rows[:, 2] + 0.12
            )[0]
        ] = False
        additions = rows[eligible].tolist()
    return kept + additions, lawns, courts, court_links


def export(c, p, links, passages):
    from navaro_paths import approaches
    from navaro_comparison import survey

    origin = np.asarray(c.context["origin"])

    def relative(coords, unit=100):
        return (
            np.rint((np.asarray(coords) - origin) * unit).astype(int).ravel().tolist()
        )

    # Some entrances, including the bank and bus station, have short G2
    # connections in the country chart that the local tile omits.
    regional = [s.LineString(line) for line in c.context["regional"]]
    roads = np.asarray([*p.lanes, *passages, *regional])
    paths, missing = approaches(p.gates, p.lots, roads, c.barriers)
    if missing:
        raise ValueError(f"Unconnected street approaches {missing}")
    checked = []
    ids = []
    short = []
    for i, coords in enumerate(paths):
        encoded = relative(coords[1:], 10000)
        rebuilt = np.vstack(
            [p.gates[i], origin + np.asarray(encoded).reshape(-1, 2) / 10000]
        )
        leg = s.LineString(rebuilt)
        if leg.length < 0.0002:
            short.append([])
            continue
        ids.append(i)
        short.append(encoded)
        checked.append(leg)
    # A centimetre grid can cut a corner when rounding long passages.
    # Check the exact precision delivered, allowing a gate on its own plot.
    a, b = s.STRtree([*p.lots, *c.barriers]).query(checked, predicate="intersects")
    if np.any(np.asarray(ids)[a] != b) or not np.all(s.is_simple(checked)):
        raise ValueError("Check passage rounding against plots")
    moved = np.flatnonzero(p.moved)
    directions = np.rint(
        layout.rotate(c.face[moved], p.face[moved])[:, 0] * 1e7
    ).astype(int)
    target = np.rint((p.gates[moved] - origin) * 100).astype(int)
    moves = np.column_stack([moved, target, directions])
    after = c.rings.copy()
    for i, e, n, u, v in moves:
        rotation = np.array([[u, v], [-v, u]]) / 1e7
        after[i] = np.round((c.rings[i] - c.gates[i]) @ rotation + p.gates[i], 2)
    canopy, lawns, courts, court_links = plan_trees(c, p, roads, paths)
    from navaro_gardens import backyards

    extra_trees, gardens = backyards(
        c,
        p,
        roads,
        paths,
        canopy,
        lawns,
        [*courts, *[line.buffer(0.65) for line in court_links]],
    )
    canopy.extend(extra_trees)
    stats = {
        "before": survey(CENTRE, c.lanes, c.rings),
        "after": survey(CENTRE, p.lanes, after),
        "fixed": int(sum(c.locked)),
        "gates": len(paths),
        "moved": len(moves),
        "streetCount": len(links),
        "passageCount": len(passages),
        "trees": len(canopy),
    }
    return {
        "source": c.key,
        "stats": stats,
        "characters": "".join(str(CHARACTERS.index(name)) for name in c.district),
        "moves": moves.tolist(),
        "paths": short,
        "newStreets": [relative(v.coords) for v in links],
        "passages": [relative(v.coords) for v in passages],
        "trees": [[*relative([x, y]), round(r * 100)] for x, y, r in canopy],
        "courts": [relative(s.get_coordinates(v)[:-1]) for v in courts],
        "courtLinks": [relative(v.coords) for v in court_links],
        "gardens": [[kind, relative(s.get_coordinates(v)[:-1])] for kind, v in gardens],
        "lawns": [relative(s.get_coordinates(v)[:-1]) for v in lawns],
    }


def main():
    import argparse
    import navaro_streets as streets
    import navaro_rows as rows

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="Local JSON from maps/explore/urban-source.mjs"
    )
    parser.add_argument("output", type=Path, help="Output .json.gz file")
    args = parser.parse_args()
    c = City(args.source)
    links = streets.avenues(c, CENTRE)
    p = rows.rebuild(c, links)
    design = export(c, p, links, streets.passages(c, p))
    raw = json.dumps(design, allow_nan=False, separators=(",", ":")).encode()
    args.output.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    print(json.dumps(design["stats"], indent=2))


if __name__ == "__main__":
    main()
