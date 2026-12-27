"""Measure street alignment in projected metres from local plans or Overpass ways."""

import argparse
import json
from pathlib import Path

import numpy as np
from pyproj import Transformer
import shapely as s

WINDOWS = {
    "mauritius-sample": ("Port Louis", 32740, 57.5034, -20.1611),
    "reunion-urban": ("Saint-Denis", 32740, 55.4519, -20.879),
    "fiji-sample": ("Suva", 32760, 178.4259, -18.136),
    "comores-sample": ("Moroni", 32738, 43.2532, -11.704),
}
STREETS = set(
    "residential secondary tertiary unclassified primary pedestrian living_street "
    "trunk motorway primary_link tertiary_link secondary_link trunk_link".split()
)


def ways(records, epsg):
    """Read closed building ways and public street lines from Overpass out geom."""
    project = Transformer.from_crs(4326, epsg, always_xy=True)
    lines, homes = [], []
    for record in records:
        if record["type"] != "way":
            continue
        tags = record.get("tags", {})
        road = tags.get("highway") in STREETS and tags.get("access") != "private"
        building = tags.get("building") not in (None, "no", "roof", "construction")
        if not road and not building:
            continue
        xy = [
            project.transform(pt["lon"], pt["lat"], errcheck=True)
            for pt in record["geometry"]
        ]
        if road and len(xy) >= 2:
            lines.append(s.LineString(xy))
        if building and len(xy) >= 4 and xy[0] == xy[-1]:
            home = s.Polygon(xy)
            if home.is_valid and home.area >= 12:
                homes.append(home)
    return lines, homes


def errors(homes, streets, centres):
    """Acute deviation from the closer of the two perpendicular plan axes."""
    at = s.line_locate_point(streets, centres)
    start = s.line_interpolate_point(streets, np.maximum(0, at - 8))
    end = s.line_interpolate_point(streets, np.minimum(s.length(streets), at + 8))
    tangent = s.get_coordinates(end) - s.get_coordinates(start)
    # Fit near the origin to avoid cancellation at large UTM northings.
    # Even an axis-aligned square sets both floating-point flags in GEOS 3.15.
    # Check every result, including enclosure to one micrometre.
    origin = s.get_coordinates(centres[0])[0]
    local = s.transform(homes, lambda xy: xy - origin)
    with np.errstate(divide="ignore", invalid="ignore"):
        rectangles = s.oriented_envelope(local)
    if (
        not np.isfinite(s.get_coordinates(rectangles)).all()
        or not s.is_valid(rectangles).all()
        or not (s.area(rectangles) > 0).all()
        or not s.covers(s.buffer(rectangles, 1e-6), local).all()
    ):
        raise ValueError("Invalid minimum-area rectangle")
    corners = s.get_coordinates(rectangles).reshape(-1, 5, 2)
    axis = corners[:, 1] - corners[:, 0]
    if not np.linalg.norm(tangent, axis=1).all():
        raise ValueError("Undefined building or street direction")
    angles = np.arctan2(axis[:, 1], axis[:, 0]) - np.arctan2(
        tangent[:, 1], tangent[:, 0]
    )
    return np.abs((np.degrees(angles) + 45) % 90 - 45)


def survey(centre, lines, footprints, radius=700):
    """Square half-width in metres. Alignment is a percentage of near buildings.

    Distance is the wall-to-centreline gap for the street nearest the centroid.
    The gap median covers all buildings. The angle median covers only near ones.
    Empty samples return zeros, distinguished by count, near and blocks.
    """
    x, y = centre
    window = s.box(x - radius, y - radius, x + radius, y + radius)
    parts = s.get_parts(s.intersection(lines, window))
    streets = parts[(s.get_type_id(parts) == 1) & (s.length(parts) > 0)]
    faces = s.get_parts(s.polygonize(s.get_parts(s.union_all(streets))))
    areas = s.area(faces)
    blocks = areas[(areas >= 650) & (areas <= 55000)] / 10000
    homes = np.asarray(
        [p if isinstance(p, s.Polygon) else s.Polygon(p) for p in footprints],
        dtype=object,
    )
    centres = s.centroid(homes)
    inside = s.contains(window, centres)
    homes, centres = homes[inside], centres[inside]
    gaps = angles = np.array([])
    if len(homes) and len(streets):
        closest = streets[s.STRtree(streets).nearest(centres)]
        gaps = s.distance(homes, closest)
        near = gaps <= 12
        if near.any():
            angles = errors(homes[near], closest[near], centres[near])
    if not np.isfinite(gaps).all() or not np.isfinite(angles).all():
        raise ValueError("Non-finite street measurement")
    return {
        "count": len(homes),
        "near": len(angles),
        "aligned": float(np.mean(angles <= 10 + 1e-9) * 100) if len(angles) else 0,
        "median_error": float(np.median(angles)) if len(angles) else 0,
        "median_distance": float(np.median(gaps)) if len(gaps) else 0,
        "blocks": len(blocks),
        "median_ha": float(np.median(blocks)) if len(blocks) else 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "samples", type=Path, nargs="*", help="Overpass JSON files or folder"
    )
    parser.add_argument("--source", type=Path, help="Navaro urban-source JSON")
    args = parser.parse_args()
    result = {}
    if args.source:
        from navaro_plan import CENTRE, City

        city = City(args.source)
        result["Navaro"] = survey(CENTRE, city.lanes, city.rings)
    for path in args.samples:
        files = [path / f"{key}.json" for key in WINDOWS] if path.is_dir() else [path]
        for file in files:
            if file.stem not in WINDOWS:
                parser.error(
                    f"Unknown sample {file.name}. Expected one of {', '.join(WINDOWS)}"
                )
            name, epsg, lon, lat = WINDOWS[file.stem]
            centre = Transformer.from_crs(4326, epsg, always_xy=True).transform(
                lon, lat
            )
            sample = json.loads(file.read_bytes())
            if sample.get("remark"):
                raise ValueError(sample["remark"])
            result[name] = survey(centre, *ways(sample["elements"], epsg))
    if not result:
        parser.error("Supply --source or at least one sample")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
