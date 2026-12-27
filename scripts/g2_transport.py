"""Read the G2 household approaches without changing the regional network.

    python -B g2_transport.py solmara.gpkg HH-0000008 HF-002 --season rainy

Keep national_transport.py beside this module. Only GDAL's Python bindings are
required. Public edge IDs stay valid for both fractional lookups and closures.
"""

import argparse
from collections import defaultdict
from itertools import pairwise
import json
import math

from osgeo import ogr, osr

from national_transport import MODES, SEASONS, Router as RegionalRouter


def _crs(code):
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(code)
    crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return crs


class Router(RegionalRouter):
    """Apply private, two-way foot connections to matching household stops."""

    def __init__(self, package, baseline=False):
        super().__init__(package, baseline)
        self._retired = set()
        self._parts = defaultdict(set)
        with ogr.Open(str(package)) as db:
            layer = db.GetLayerByName("home_access")
            if layer is None:
                return
            if layer.GetSpatialRef().GetAuthorityCode(None) != "32744":
                raise ValueError("Expected home_access in EPSG:32744")
            groups = defaultdict(list)
            homes = set()
            for row in layer:
                home = row["id"]
                if home in homes or self.stops.get(home, {}).get("kind") != "home":
                    raise ValueError(f"Unknown or duplicate home {home}")
                homes.add(home)
                line = row.geometry()
                if (
                    line.GetGeometryName() != "LINESTRING"
                    or not 0 <= row["fraction"] <= 1
                    or not row["length_m"] > 0
                    or not math.isclose(line.Length(), row["length_m"], abs_tol=0.001)
                ):
                    raise ValueError(f"Invalid approach to {home}")
                groups[row["edge_id"]].append((row.items(), line.GetPoints()))
        wgs, utm = _crs(4326), _crs(32744)
        self._project = osr.CoordinateTransformation(wgs, utm)
        self._unproject = osr.CoordinateTransformation(utm, wgs)
        for key, rows in groups.items():
            self._join(key, rows)

    def _add(self, edge):
        key = edge["id"]
        if key in self.closures:
            raise ValueError(f"Duplicate routing key {key}")
        self.edges[key] = edge
        self.closures.add(key)

    def _join(self, key, rows):
        edge = self.edges.get(key)
        if (
            not edge
            or edge["kind"] == "approach"
            or edge["ferry_id"]
            or any(
                edge[f"{s}_walk_min"] is None or edge[f"{s}_wait_min"] for s in SEASONS
            )
        ):
            raise ValueError(f"Invalid public pedestrian connection on {key}")
        coords = edge["coordinates"]
        metric = ogr.Geometry(ogr.wkbLineString)
        vertices = []
        for point in coords:
            metric.AddPoint_2D(*self._project.TransformPoint(*point)[:2])
            vertices.append(metric.Length())
        length = metric.Length()
        # A fraction describes distance along the projected polyline, whereas
        # costs and recorded distances retain the regional model's own units.
        cuts = {0: (edge["from_node"], coords[0]), 1: (edge["to_node"], coords[-1])}
        for row, path in rows:
            f = row["fraction"]
            pt = metric.Value(f * length).GetPoint_2D()
            if math.dist(pt, path[-1][:2]) > 0.001:
                raise ValueError(f"Approach misses {key} at {f}")
            if f not in cuts:
                cuts[f] = (
                    f"join/{key}/{f}",
                    list(self._unproject.TransformPoint(*pt)[:2]),
                )
            node, xy = cuts[f]
            route = [list(p[:2]) for p in self._unproject.TransformPoints(path)]
            route[-1] = xy
            self._approach(row, route, node)
        if len(cuts) == 2:
            return
        self._retired.add(key)
        for i, (start, end) in enumerate(pairwise(sorted(cuts))):
            a, p = cuts[start]
            b, q = cuts[end]
            part = f"{key}/part/{i}"
            middle = [
                point
                for point, d in zip(coords, vertices, strict=True)
                if start * length < d < end * length
            ]
            leg = edge | dict(
                id=part,
                from_node=a,
                to_node=b,
                coordinates=[p, *middle, q],
                parent_id=key,
            )
            for column, value in edge.items():
                if value is not None and (
                    column == "length_m" or column.endswith("_min")
                ):
                    leg[column] = value * (end - start)
            self._add(leg)
            self._parts[key].add(part)

    def _approach(self, row, coords, node):
        home = row["id"]
        old = [
            key
            for key, edge in self.edges.items()
            if edge["kind"] == "approach" and edge["name"] == home
        ]
        if len(old) != 1:
            raise ValueError(f"Expected one regional approach for {home}")
        self._retired.add(old[0])
        key = f"home/{home}"
        self._parts[old[0]].add(key)
        start = f"door/{row['door_id']}"
        self.stops[home]["node_id"] = start
        edge = dict(
            id=key,
            kind="approach",
            name=home,
            modelled=0,
            ferry_id=None,
            length_m=row["length_m"],
            coordinates=coords,
            from_node=start,
            to_node=node,
            walk_id=row["walk_id"],
            door_id=row["door_id"],
        )
        edge["class"] = "footpath"
        for season, speed in (("dry", 3), ("rainy", 2)):
            edge[f"{season}_vehicle"] = edge[f"{season}_wait_min"] = 0
            for mode in MODES:
                edge[f"{season}_{mode}_min"] = row["length_m"] * 0.06 / speed
        self._add(edge)

    def _graph(self, mode, season, closed):
        # Excluding an unsplit parent internally must not close its children.
        # A caller explicitly closing the same ID closes all its parts.
        blocked = set(closed)
        parts = {piece for key in blocked for piece in self._parts.get(key, ())}
        return super()._graph(mode, season, blocked | self._retired | parts)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("package")
    cli.add_argument("origin")
    cli.add_argument("destination")
    cli.add_argument("--season", choices=SEASONS, default="dry")
    cli.add_argument("--mode", choices=MODES, default="mixed")
    cli.add_argument("--close", action="append", default=[])
    cli.add_argument("--baseline", action="store_true")
    args = cli.parse_args()
    trip = Router(args.package, args.baseline).route(
        args.origin, args.destination, args.mode, args.season, args.close
    )
    print(json.dumps(trip, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
