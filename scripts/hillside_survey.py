"""Independent geometry audit of Solmara's 26 hillside plots, in EPSG:32744.

Measure the model as drawn, including discontinuities inside a patch. The
3 m review limit is a scenario choice. Sampling a bilinear 100 m DEM at
decimetre intervals checks geometric joins, not engineering feasibility.
"""

from contextlib import closing
import csv
from pathlib import Path
import sqlite3

import numpy as np
from osgeo import gdal
from pyproj import Transformer
import shapely as sh

from map_districts import shapes

FIELD = Path(__file__).resolve().parents[1] / "data/field"
EPS = 1e-6  # metric geometry tolerance for clipped faces
ROUNDING = 0.000051  # the summaries are published with four decimals


def require(ok, message):
    if not ok:
        raise ValueError(message)


def matches(actual, expected, label, atol=ROUNDING):
    require(np.allclose(actual, expected, rtol=0, atol=atol), f"{label} mismatch")


def limit(external, internal):
    for kind, height in (("external", external), ("internal", internal)):
        require(height <= 3 + EPS, f"{kind} wall {height:.4f} m exceeds 3 m")


def terrain(path):
    """Sample pixel centres directly, independently of the builder."""
    with gdal.ExceptionMgr(), gdal.Open(str(path)) as src:
        grid = src.ReadAsArray().astype(float)
        grid[grid == src.GetRasterBand(1).GetNoDataValue()] = np.nan
        x, dx, rx, y, ry, dy = src.GetGeoTransform()
        project = Transformer.from_crs(32744, src.GetProjection(), always_xy=True)
    require(rx == ry == 0, "Rotated reference DEM")

    def sample(xy):
        u, v = project.transform(xy[:, 0], xy[:, 1])
        col = (u - x) / dx - 0.5
        row = (v - y) / dy - 0.5
        i, j = np.floor(col).astype(int), np.floor(row).astype(int)
        require(
            i.min() >= 0
            and j.min() >= 0
            and i.max() + 1 < grid.shape[1]
            and j.max() + 1 < grid.shape[0],
            "Outside reference DEM",
        )
        a, b = col - i, row - j
        z = (1 - b) * ((1 - a) * grid[j, i] + a * grid[j, i + 1]) + b * (
            (1 - a) * grid[j + 1, i] + a * grid[j + 1, i + 1]
        )
        require(np.isfinite(z).all(), "Missing reference elevation")
        return z

    return sample


class Surface:
    """Reconstruct affine faces from their vertices, without using finish_m."""

    def __init__(self, area, faces):
        self.area = area
        self.faces = sh.force_2d(faces)
        require(
            area.is_valid
            and not area.is_empty
            and len(faces)
            and sh.has_z(faces).all()
            and sh.is_valid(faces).all()
            and (sh.area(faces) > 0).all(),
            "Invalid surface geometry",
        )
        require(
            abs(sh.area(faces).sum() - area.area) < 1e-5
            and sh.union_all(self.faces).symmetric_difference(area).area < 1e-5,
            "Incomplete or overlapping surface coverage",
        )
        self.tree = sh.STRtree(self.faces)
        self.centres = sh.get_coordinates(sh.centroid(self.faces))
        planes = []
        for face, centre in zip(faces, self.centres, strict=True):
            xyz = sh.get_coordinates(face, include_z=True)
            require(np.isfinite(xyz).all(), "Missing surface Z")
            design = np.column_stack((xyz[:, :2] - centre, np.ones(len(xyz))))
            plane, _, rank, _ = np.linalg.lstsq(design, xyz[:, 2], rcond=None)
            require(rank == 3, "Degenerate face")
            matches(design @ plane, xyz[:, 2], "Nonplanar face", EPS)
            planes.append(plane)
        self.planes = np.array(planes)
        self.vertices = np.unique(sh.get_coordinates(self.faces), axis=0)

    def heights(self, xy, face):
        planes = self.planes[face]
        return planes[..., 2] + ((xy - self.centres[face]) * planes[..., :2]).sum(
            axis=-1
        )

    def incidence(self, xy):
        point, face = self.tree.query(sh.points(xy), predicate="dwithin", distance=EPS)
        require(len(np.unique(point)) == len(xy), "Point outside graded surface")
        return point, self.heights(xy[point], face)

    def internal(self):
        # The difference along a shared straight edge is linear. Check all
        # incident faces at every vertex, including T joins and point contacts.
        point, levels = self.incidence(self.vertices)
        lo = np.full(len(self.vertices), np.inf)
        hi = np.full(len(self.vertices), -np.inf)
        np.minimum.at(lo, point, levels)
        np.maximum.at(hi, point, levels)
        return float((hi - lo).max())

    def external(self, dem):
        edge = self.area.boundary
        on_edge = sh.dwithin(sh.points(self.vertices), edge, EPS)
        xy = np.vstack(
            (self.vertices[on_edge], sh.get_coordinates(edge.segmentize(0.1)))
        )
        point, levels = self.incidence(xy)
        return float(np.abs(dem(xy)[point] - levels).max())

    def relief(self, dem):
        """Report steep continuous faces and earthwork depths separately from walls."""
        point, levels = self.incidence(self.vertices)
        change = levels - dem(self.vertices)[point]
        slope = np.linalg.norm(self.planes[:, :2], axis=1)
        return dict(
            max_face_pct=round(float(slope.max()) * 100, 4),
            vertex_cut_m=round(float((-change).max(initial=0)), 4),
            vertex_fill_m=round(float(change.max(initial=0)), 4),
        )

    def check_support(self, footprint, level):
        require(self.area.buffer(EPS).covers(footprint), "Uncovered roof or apron")
        overlap = sh.intersection(self.faces, footprint)
        inside = np.flatnonzero(sh.area(overlap) > 1e-9)
        xy, index = sh.get_coordinates(overlap[inside], return_index=True)
        matches(self.heights(xy, inside[index]), level, "Roof support")

    def check_path(self, xyz):
        # Split every nonvertical run at all face boundaries. Agreement at
        # each end of a fragment implies agreement throughout that fragment.
        change = np.diff(xyz, axis=0)
        run = np.linalg.norm(change[:, :2], axis=1)
        rising = run <= EPS
        require(
            len(run)
            and not rising[0]
            and not rising[-1]
            and not (rising[:-1] & rising[1:]).any()
            and (np.abs(change[rising, 2]) > EPS).all(),
            "Missing tread or duplicate riser",
        )
        require((np.abs(change[rising, 2]) <= 0.17 + EPS).all(), "Oversize riser")
        require(
            (np.abs(change[~rising, 2]) <= 0.08 * run[~rising] + EPS).all(),
            "Steep approach",
        )
        starts = xyz[:-1][~rising]
        delta = change[~rising]
        lines = sh.linestrings(
            np.stack((starts[:, :2], (starts + delta)[:, :2]), axis=1)
        )
        leg, face = self.tree.query(lines, predicate="intersects")
        pieces = sh.intersection(lines[leg], self.faces[face])
        keep = sh.length(pieces) > EPS
        leg, face = leg[keep], face[keep]
        # A run can follow a shared edge. Check both supporting heights
        # below, but count the coincident section only once here.
        fragments = pieces[keep]
        matches(
            [sh.union_all(fragments[leg == i]).length for i in range(len(lines))],
            run[~rising],
            "Incomplete approach coverage",
            EPS,
        )
        xy, piece = sh.get_coordinates(fragments, return_index=True)
        idx = leg[piece]
        dist = np.linalg.norm(xy - starts[idx, :2], axis=1)
        z = starts[idx, 2] + dist * delta[idx, 2] / run[~rising][idx]
        matches(self.heights(xy, face[piece]), z, "Unsupported approach", EPS)
        # A3 replaces the direct segment. A bent spur can be longer in XY.
        return dict(
            run_m=float(np.linalg.norm(xyz[0, :2] - xyz[-1, :2])),
            horizontal_m=float(run.sum()),
            length_m=float(np.linalg.norm(change, axis=1).sum()),
            steps=int(rising.sum()),
        )


def check_platforms(mesh, roof, door, pad, platforms, breaks, revised):
    """Require each occupied level to extend over its whole part of the apron."""
    roles = ["entry", "rear"] if revised else ["entry"]
    require(sorted(r["role"] for r in platforms) == roles, "Unexpected platform roles")
    by_role = {r["role"]: r for r in platforms}
    polygons = [r["geom"] for r in platforms]
    require(
        all(
            p.geom_type == "Polygon" and p.is_valid and not p.is_empty and not p.has_z
            for p in polygons
        ),
        "Invalid platform polygons",
    )
    apron = roof.buffer(0.3, join_style="mitre")
    require(
        abs(sh.area(polygons).sum() - apron.area) < 1e-5
        and sh.union_all(polygons).symmetric_difference(apron).area < 1e-5,
        "Incomplete or overlapping platform coverage",
    )
    entry = by_role["entry"]
    matches(entry["level_m"], pad, "Entry level")
    require(entry["geom"].buffer(EPS).covers(door), "Entry misses door")
    for row in platforms:
        mesh.check_support(row["geom"], row["level_m"])
    require(len(breaks) == int(revised), "Unexpected platform break count")
    if not revised:
        return None
    rear, seam = by_role["rear"], breaks[0]
    shared = entry["geom"].boundary.intersection(rear["geom"].boundary)
    line = seam["geom"]
    require(
        line.geom_type == "LineString"
        and not line.has_z
        and line.is_simple
        and line.length > EPS
        and abs(line.length - shared.length) < EPS
        and line.buffer(EPS).covers(shared)
        and shared.buffer(EPS).covers(line),
        "Break does not follow shared boundary",
    )
    height = abs(entry["level_m"] - rear["level_m"])
    require(height > EPS, "Missing platform height difference")
    matches(
        [seam["entry_m"], seam["rear_m"], seam["wall_m"]],
        [entry["level_m"], rear["level_m"], height],
        "Platform break height",
    )
    return rear["level_m"]


def neighbours(db, records, areas):
    """Scan all A3 layers in batches, including paths from other places."""
    index = sh.STRtree(areas)
    clearance = np.full(len(areas), np.inf)
    for layer, own in (
        ("lots", "parcel_id"),
        ("structures", "building_id"),
        ("walks", "walk_id"),
        ("lanes", None),
    ):
        cursor = db.execute(f"SELECT id,geom FROM {layer}")
        while batch := cursor.fetchmany(8192):
            ids, blobs = zip(*batch, strict=True)
            shapes_2d = shapes(blobs)
            radius = 20 if layer == "structures" else EPS
            hits, sites = index.query(shapes_2d, predicate="dwithin", distance=radius)
            for hit, site in zip(hits, sites, strict=True):
                if own and records[site][own] == ids[hit]:
                    continue
                geom, area = shapes_2d[hit], areas[site]
                if layer == "lots":
                    clear = geom.intersection(area).area < EPS
                else:
                    distance = geom.distance(area)
                    if layer == "structures":
                        clearance[site] = min(clearance[site], distance)
                    clear = distance > EPS
                require(
                    clear,
                    f"{records[site]['building_id']} intersects {layer} {ids[hit]}",
                )
    # A protected home may be isolated after replanning the surrounding
    # settlement. The short conflict-search radius is not a clearance cap.
    remote = np.flatnonzero(~np.isfinite(clearance))
    if remote.size:
        cursor = db.execute("SELECT id,geom FROM structures")
        while batch := cursor.fetchmany(8192):
            ids, blobs = zip(*batch, strict=True)
            block = shapes(blobs)
            for i in remote:
                distances = sh.distance(block, areas[i])
                distances[np.asarray(ids) == records[i]["building_id"]] = np.inf
                clearance[i] = min(clearance[i], distances.min())
    require(np.isfinite(clearance).all(), "No neighbouring structure in register")
    return clearance


def check_retaining(mesh, rows, dem):
    lines = np.array([r["geom"] for r in rows], dtype=object)
    edge = mesh.area.boundary
    require(
        len(lines) and (sh.get_num_points(lines) == 2).all(),
        "Missing retaining segments",
    )
    matches(sh.length(lines).sum(), edge.length, "Retaining perimeter", EPS)
    require(
        edge.buffer(EPS).covers(sh.union_all(lines))
        and sh.union_all(lines).buffer(EPS).covers(edge),
        "Retaining gaps",
    )
    xy = sh.get_coordinates(lines)
    old = dem(xy).reshape(-1, 2)
    # Choose the inside face of this segment, avoiding either adjacent
    # riser at the ends. Evaluate both ends against the same plane.
    centres = xy.reshape(-1, 2, 2).mean(axis=1)
    face = mesh.tree.nearest(sh.points(centres))
    new = mesh.heights(xy, np.repeat(face, 2)).reshape(-1, 2)
    # Each retained segment must stay on the same grade. A midpoint can
    # miss a platform change, so test all intermediate vertices as well.
    vertices = sh.points(mesh.vertices)
    point, line = sh.STRtree(lines).query(vertices, predicate="dwithin", distance=EPS)
    inside = sh.distance(vertices[point], sh.boundary(lines[line])) > EPS
    if inside.any():
        locations = mesh.vertices[point[inside]]
        index, levels = mesh.incidence(locations)
        expected = mesh.heights(locations, face[line[inside]])
        matches(levels, expected[index], "Retaining segment crosses grade break", EPS)
    matches(old.mean(axis=1), [r["ground_m"] for r in rows], "Retaining ground")
    matches(new.mean(axis=1), [r["finish_m"] for r in rows], "Retaining finish")
    matches(abs(new - old).max(axis=1), [r["wall_m"] for r in rows], "Retaining height")


def measure(db, geo, dem, record, area, clearance, revised):
    key = record["building_id"]
    (row,) = db.execute(
        """
        SELECT s.geom,l.geom,d.geom,g.geom,w.geom,d.id,s.parcel_id,w.id,
               d.residents,d.households,d.place_id
        FROM structures s JOIN lots l ON l.id=s.parcel_id
        JOIN doors d ON d.building_id=s.id JOIN gates g ON g.door_id=d.id
        JOIN walks w ON w.door_id=d.id WHERE s.id=?
    """,
        (key,),
    )
    fields = ("door_id", "parcel_id", "walk_id", "residents", "households", "place_id")
    require(
        row[5:] == tuple(record[k] for k in fields), "A3 identity or occupancy changed"
    )
    roof, lot, door, gate, walk = shapes(row[:5])
    require(lot.buffer(EPS).covers(area), "Patch exceeds lot")
    matches(clearance, record["clearance_m"], "Neighbour clearance")
    matches(area.area, record["area_m2"], "Area")
    anchors = sh.get_coordinates([door, gate])
    matches(sh.get_coordinates(walk)[:2], anchors, "A3 anchors", EPS)
    require(
        area.intersection(sh.LineString(walk.coords[1:])).length < EPS,
        "Blocked onward walk",
    )

    def features(table):
        rows = geo.execute(
            f"SELECT * FROM {table} WHERE building_id=?", (key,)
        ).fetchall()
        return [
            dict(row, geom=geom)
            for row, geom in zip(rows, shapes(r["geom"] for r in rows), strict=True)
        ]

    faces = features("surface")
    mesh = Surface(area, [r["geom"] for r in faces])
    old, new = dem(mesh.centres), mesh.planes[:, 2]
    net = sh.area(mesh.faces) * (new - old)
    for k, values in (("ground_m", old), ("finish_m", new), ("net_m3", net)):
        matches(values, [r[k] for r in faces], f"Face {k}")
    cut = float(-net.clip(max=0).sum())
    fill = float(net.clip(min=0).sum())
    matches([cut, fill], [record["cut_m3"], record["fill_m3"]], "Earthworks")
    rear = None
    if revised is None:
        mesh.check_support(roof, record["pad_m"])
    else:
        rear = check_platforms(
            mesh,
            roof,
            door,
            record["pad_m"],
            features("platforms"),
            features("breaks"),
            revised,
        )

    (approach,) = features("approaches")
    path = approach["geom"]
    xyz = sh.get_coordinates(path, include_z=True)
    require(
        path.is_simple
        and area.buffer(EPS).covers(sh.force_2d(path))
        and path.intersection(roof).length < EPS,
        "Invalid access geometry",
    )
    matches(xyz[[0, -1], :2], anchors, "Door and gate", EPS)
    matches(
        xyz[[0, -1], 2], [record["pad_m"], record["gate_m"]], "Door and gate levels"
    )
    matches(xyz[-1, 2], dem(anchors)[1], "Gate terrain", EPS)
    metrics = mesh.check_path(xyz)
    for field in ("run_m", "length_m", "steps"):
        matches(metrics[field], record[field], f"Approach {field}")

    external, internal = mesh.external(dem), mesh.internal()
    limit(external, internal)
    check_retaining(mesh, features("retaining"), dem)
    matches(max(internal, external), record["max_wall_m"], "Maximum wall")
    return dict(
        external_m=round(external, 6),
        internal_m=round(internal, 6),
        pad_m=record["pad_m"],
        rear_m=rear,
        gate_m=record["gate_m"],
        **{k: round(v, 4) for k, v in metrics.items()},
        clearance_m=round(float(clearance), 4),
        cut_m3=round(cut, 4),
        fill_m3=round(fill, 4),
        faces=len(faces),
        **mesh.relief(dem),
    )


def audit(folder: Path) -> dict:
    """Check all sites against A3 and the original high-wall selection."""
    with (FIELD / "terraces/terraces.csv").open(newline="", encoding="utf-8") as file:
        baseline = {
            r["building_id"]: float(r["max_wall_m"]) for r in csv.DictReader(file)
        }
    revised = sorted(key for key, height in baseline.items() if height > 3)
    require(len(baseline) == 26 and len(revised) == 13, "Missing baseline sites")
    dem = terrain(folder / "basemaps/elevation_100m.tif")
    sites = {}
    errors = []

    def reader(name):
        return closing(
            sqlite3.connect(
                (folder / f"{name}/{name}.gpkg").resolve().as_uri() + "?mode=ro",
                uri=True,
            )
        )

    with reader("addresses") as db, reader("terraces") as geo:
        geo.row_factory = sqlite3.Row
        for connection in (db, geo):
            require(
                {
                    r[0]
                    for r in connection.execute(
                        "SELECT srs_id FROM gpkg_geometry_columns"
                    )
                }
                == {32744},
                "Expected EPSG:32744",
            )
        records = geo.execute("SELECT * FROM terraces ORDER BY building_id").fetchall()
        layers = {
            row[0]
            for row in geo.execute("SELECT table_name FROM gpkg_geometry_columns")
        }
        split = layers.intersection(("platforms", "breaks"))
        require(len(split) != 1, "Missing platforms or breaks")
        for layer in split:
            ids = {
                row[0]
                for row in geo.execute(f"SELECT DISTINCT building_id FROM {layer}")
            }
            require(
                ids == set(revised if layer == "breaks" else baseline),
                f"Unexpected {layer} IDs",
            )
        require(
            [r["building_id"] for r in records] == sorted(baseline),
            "Unexpected terrace IDs",
        )
        areas = shapes(r["geom"] for r in records)
        matches(
            sh.area(areas).sum(), sh.union_all(areas).area, "Overlapping plots", EPS
        )
        distances = neighbours(db, records, areas)
        for record, area, clearance in zip(records, areas, distances, strict=True):
            key = record["building_id"]
            try:
                sites[key] = measure(
                    db,
                    geo,
                    dem,
                    record,
                    area,
                    clearance,
                    key in revised if split else None,
                )
                sites[key]["original_wall_m"] = baseline[key]
            except ValueError as exc:
                errors.append(f"{key} {exc}")
    require(not errors, "\n".join(errors))
    return dict(revised=revised, sites=sites)
