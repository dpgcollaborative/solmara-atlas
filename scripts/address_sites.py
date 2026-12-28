"""Illustrative staging areas on vacant ground. No inference of tenure or safety."""

from itertools import pairwise
import math

import numpy as np
import shapely as s

# Target shelter counts exclude water and wash facilities.
TARGETS = {
    "ST-0907": 5,
    "ST-0904": 3,
    "ST-0739": 4,
    "ST-0649": 12,
    "ST-0516": 8,
    "ST-0012": 10,
    "LC-020203-02": 4,
    "LC-040102-02": 7,
    "LC-010202-01": 5,
}


def layout(count, dispersed=False):
    """Metres along and across a straight foot spine, entrance at (0,0)."""
    slots = []
    # Keep water near the entrance and wash at the opposite end.
    # Small loads for a foot or boat transfer favour sheeting and local frames.
    # This is a supply scenario. It does not describe existing dwellings.
    kits = [
        "tarp" if (i % 3 != 1 if dispersed else i % 3 == 0) else "tent"
        for i in range(count)
    ]
    kinds = ["water", *kits, "wash"]
    for i, kind in enumerate(kinds):
        x = 8 + 8 * (i // 2)
        side = 1 if i % 2 == 0 else -1
        half = 1.5 if kind in ("wash", "water") else 2
        depth = {"water": 3, "tarp": 5}.get(kind, 4)
        a, b = x - side * half, x + side * half
        offset = 0.65 if dispersed and i % 3 else 0
        y, z = (2 + offset) * side, (2 + offset + depth) * side
        slots.append((kind, s.Polygon([(a, y), (b, y), (b, z), (a, z)])))
    path = s.LineString([(0, 0), (x + 2, 0)])
    # A shorter flank leaves the unused end of an odd row outside the site.
    outline = s.union_all(
        [
            s.box(4, -2, x + 3, 8),
            s.box(4, -8, x + 3 - 8 * (count % 2), -2),
        ]
    )
    return outline, path, slots


def frontages(lines):
    for line in lines:
        for a, b in pairwise(line.coords):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            if length < 1:
                continue
            n = math.ceil(length / 5)
            for i in range(n):
                t = (i + 0.5) / n
                for sign in (-1, 1):
                    yield (
                        a[0] + t * dx,
                        a[1] + t * dy,
                        -sign * dy / length,
                        sign * dx / length,
                    )


def find_site(atlas, place, lines, obstacles, walks, lanes):
    from address_build import mask, sample

    key = place["place_id"]
    area = atlas.zones[key]["residential"]
    _, clear, _, _ = mask(atlas, place, area)
    s.prepare(clear)
    rivers = s.STRtree([g for _, g in atlas.streams.within(area.envelope.buffer(150))])
    for count in range(TARGETS[key], 1, -1):
        template, spine, slots = layout(
            count,
            place["zone"]
            in (
                "remote-highland",
                "outer-island",
                "rural-smallholder",
                "irrigated-farming",
            ),
        )
        for x, y, u, v in frontages(lines):
            # Reject occupied frontages before rotating the entire layout.
            first = s.Point(x + 8 * u, y + 8 * v)
            if len(obstacles.query(first, predicate="dwithin", distance=4)):
                continue

            def rotate(g):
                return s.transform(
                    g,
                    lambda a, b: (x + u * a - v * b, y + v * a + u * b),
                    interleaved=False,
                )

            outline = rotate(template)
            if (
                len(obstacles.query(outline, predicate="intersects"))
                or len(lanes.query(outline, predicate="dwithin", distance=2))
                or not clear.covers(outline)
                or len(rivers.query(outline, predicate="dwithin", distance=150))
            ):
                continue
            path = rotate(spine)
            if not clear.covers(path) or len(
                obstacles.query(path, predicate="intersects")
            ):
                continue
            probes = s.segmentize(outline.exterior, 5)
            grades = 100 * np.tan(np.radians(sample(atlas.slope, probes)))
            if not (grades < 12).all():
                continue
            if (
                outline.distance(atlas.coast) < 300
                and not (sample(atlas.elevation, probes) >= 10).all()
            ):
                continue
            pads = [(k, rotate(g)) for k, g in slots]
            if any(len(walks.query(g, predicate="intersects")) for _, g in pads):
                continue
            return dict(place_id=key, outline=outline, path=path, slots=pads)
    raise ValueError(f"No clear staging area found at {key}")


def sites(db, atlas):
    from address_build import geom, projected, rows

    present = {r["id"] for r in rows(db, "localities")}
    places = {r["place_id"]: r for r, _ in projected(atlas.source, "places")}
    obstacles = s.STRtree(
        [
            *(
                geom(r["geom"])
                for name in ("lots", "landmarks")
                for r in rows(db, name)
            ),
            *(g for _, g in projected(atlas.source, "services")),
        ]
    )
    walks = s.STRtree([geom(r["geom"]) for r in rows(db, "walks")])
    lanes = s.STRtree([geom(r["geom"]) for r in rows(db, "lanes")])
    for key in TARGETS:
        if key in present:
            lines = [
                geom(r["geom"])
                for r in rows(db, "lanes", key)
                if r["kind"] in ("lane", "path", "steps")
            ]
            yield find_site(atlas, places[key], lines, obstacles, walks, lanes)
