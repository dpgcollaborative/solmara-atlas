"""Illustrate irrigated field strips in the agricultural belt around Marindi."""

import math
from itertools import pairwise
from random import Random

import shapely as geo
from shapely.affinity import rotate


def shapes(atlas, name):
    for feature in atlas.GetLayerByName(name):
        yield geo.from_wkb(bytes(feature.geometry().ExportToWkb()))


def strips(basin, rng):
    """Follow the long axis of each reach between roads and waterways."""
    corners = basin.minimum_rotated_rectangle.exterior.coords
    a, b = max(pairwise(corners), key=lambda edge: math.dist(*edge))
    angle = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    origin = basin.centroid
    aligned = rotate(basin, -angle, origin=origin)
    left, bottom, right, top = aligned.bounds
    # The ends of adjoining rows meet along a slightly sloping headland.
    # Reset the direction and spacing of the furrows at each headland.
    low = high = left - 100
    while min(low, high) < right:
        length = rng.uniform(315, 540)
        skew = rng.uniform(-85, 85)
        end_low, end_high = low + length, high + length + skew
        row = geo.Polygon(
            [(low, bottom), (high, top), (end_high, top), (end_low, bottom)]
        )
        # Rotate around the centre of the row so cuts stay parallel over
        # the full reach, with a shared edge on neighbouring plots.
        axis = rng.uniform(-12, 12)
        centre = row.centroid
        local = rotate(row.intersection(aligned), -axis, origin=centre)
        if not local.is_empty:
            x1, y, x2, end = local.bounds
            width = rng.uniform(100, 185)
            while y < end:
                next_y = y + width * rng.uniform(0.65, 1.35)
                plot = geo.box(x1, y, x2, next_y).intersection(local)
                # Grass strips, access lanes and drains separate the plots.
                plot = plot.buffer(-rng.uniform(2, 5), join_style="mitre")
                for part in geo.get_parts(plot):
                    if part.area >= 3400 and not part.buffer(-16).is_empty:
                        yield rotate(rotate(part, axis, centre), angle, origin)
                y = next_y
        low, high = end_low, end_high


def valley_fields(atlas, dry, rivers, developed):
    """Yield WGS 84 / UTM zone 44S polygons with stable display attributes."""
    # The original 24 shapes are regional farming indicators. Close their
    # wide map-scale gaps before tracing a continuous irrigated valley.
    source = geo.union_all(list(shapes(atlas, "farmland")))
    belt = source.buffer(330).buffer(-300).simplify(22)
    district = next(
        geo.from_wkb(bytes(f.geometry().ExportToWkb()))
        for f in atlas.GetLayerByName("admin_districts")
        if f["admin_code"] == "XS-0202"
    )
    roads = geo.union_all(list(shapes(atlas, "roads")))
    land = belt.intersection(district).intersection(dry.buffer(-45))
    reaches = (
        land.difference(roads.buffer(14, quad_segs=3))
        .difference(rivers.buffer(42, quad_segs=3))
        .difference(developed.buffer(24, quad_segs=3))
    )
    rng = Random("Marindi valley")
    number = 0
    for basin in sorted(geo.get_parts(reaches), key=lambda g: g.bounds):
        if basin.area < 3400:
            continue
        for polygon in strips(basin, rng):
            # Leave some patches uncultivated between the irrigated rows.
            if rng.random() < 0.08:
                continue
            number += 1
            properties = dict(
                area_id=f"MV-{number:04d}",
                name=f"Marindi Valley field {number}",
                district_code="XS-0202",
                land_use="cropland",
                tone=rng.randrange(6),
            )
            yield properties, polygon
