"""Keep H2 exercise pads, adapt the empty site margins and paths to G2 lanes."""

from contextlib import closing
import struct

import numpy as np
import shapely as s

from address_build import Atlas, geom, mask, projected, rows
from growth_build import read
from map_districts import shapes


def connect(path, lanes, obstacles, pads, ground, area, slots):
    """Join either end of the aisle to visible lane frontage on vacant ground."""
    # The first four metres in H2 were a connector outside the exercise.
    entry = path.interpolate(4)
    far = s.get_point(path, -1)
    options = []
    fronts = [s.LineString(list(p.exterior.coords)[:2]).centroid for p in slots]
    for start, end in ((entry, far), (far, path.interpolate(4.5))):
        if not area.contains(end):
            continue
        nearby = lanes[s.dwithin(lanes, start, 120)]
        points = s.get_coordinates(s.segmentize(nearby, 2))
        points = np.vstack(
            [s.get_coordinates(s.get_point(s.shortest_line(nearby, start), 0)), points]
        )
        for p in points:
            line = s.LineString([p, start.coords[0], end.coords[0]])
            options.append(line)
    for line in sorted(options, key=lambda g: g.length):
        if (
            line.is_simple
            and not len(obstacles.query(line, predicate="dwithin", distance=0.1))
            and not len(pads.query(line, predicate="dwithin", distance=1.99))
            and ground.covers(line)
            and np.allclose(
                s.distance(line, slots), s.distance(line, fronts), atol=1e-7, rtol=0
            )
        ):
            return line
    raise ValueError(f"No unobstructed walk to {entry}")


def adapt(db, src, national):
    with closing(read(national)) as package:
        atlas = Atlas(package)
        places = {p["place_id"]: p for p, _ in projected(package, "places")}
        lots = shapes(
            r["geom"] for name in ("lots", "landmarks") for r in rows(src, name)
        )
        pads = shapes(r["geom"] for r in rows(db, "shelter_pads"))
        obstacles = s.STRtree(
            np.concatenate([lots, [g for _, g in projected(package, "services")]])
        )
        pad_tree = s.STRtree(pads)

        def update(table, key, shape):
            blob = (
                b"GP\x00\x01" + struct.pack("<i", 32744) + s.to_wkb(shape, byte_order=1)
            )
            db.execute(f"update {table} set geom=? where place_id=?", (blob, key))

        for site in list(rows(db, "shelter_sites")):
            key = site["place_id"]
            area = geom(site["geom"])
            path = geom(next(rows(db, "shelter_paths", key))["geom"])
            lanes = shapes(
                r["geom"]
                for r in rows(src, "lanes", key)
                if r["kind"] in ("path", "lane")
            )
            near = lanes[s.dwithin(lanes, area, 2.1)]
            if len(near):
                area = area.difference(s.union_all(s.buffer(near, 2.05)))
                if area.geom_type != "Polygon" or any(
                    not area.covers(geom(r["geom"]))
                    for r in rows(db, "shelter_pads", key)
                ):
                    raise ValueError(f"Exercise margin reaches a pad in {key}")
                update("shelter_sites", key, area)
            if s.distance(lanes, s.get_point(path, 0)).min() > 0.001:
                ground = mask(atlas, places[key], atlas.zones[key]["residential"])[1]
                s.prepare(ground)
                slots = shapes(r["geom"] for r in rows(db, "shelter_pads", key))
                path = connect(path, lanes, obstacles, pad_tree, ground, area, slots)
                update("shelter_paths", key, path)
            print(key, round(path.length, 1), "m", flush=True)
        for table in ("shelter_sites", "shelter_paths"):
            bounds = s.total_bounds(shapes(r["geom"] for r in rows(db, table)))
            db.execute(
                "update gpkg_contents set min_x=?,min_y=?,max_x=?,max_y=? where table_name=?",
                (*bounds, table),
            )
