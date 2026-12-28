"""Build the display-only shore, contours and network on a verified parent."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import shutil

import numpy as np
from osgeo import ogr, osr
from osgeo_utils.samples import validate_gpkg
import shapely as sh

import map_contours
import map_interior
import map_network
import map_shores
import study_catalog

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "data/current/solmara.gpkg"
SOURCES = [
    "data/current/solmara.gpkg",
    "data/current/catalog.json",
    "data/addresses/addresses.gpkg",
    "data/national/elevation_100m.tif",
] + [
    "scripts/map_" + name + ".py"
    for name in ("contours", "districts", "interior", "linework", "network", "shores")
]


def fingerprint(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def layer(db, name, records):
    records = list(records)
    sample, example = records[0]
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32744)
    layout = {
        "Point": ogr.wkbPoint,
        "LineString": ogr.wkbLineString,
        "Polygon": ogr.wkbPolygon,
    }
    with_layer = db.CreateLayer(
        name,
        crs,
        layout[example.geom_type],
        options=[
            "DESCRIPTION=Cartographic representation only. Use the national model for measurement."
        ],
    )
    for key in sample:
        value = next((r[key] for r, g in records if r[key] is not None), "")
        kind = {int: ogr.OFTInteger, float: ogr.OFTReal, str: ogr.OFTString}[
            type(value)
        ]
        field = ogr.FieldDefn(key, kind)
        if key == "id":
            field.SetUnique(True)
            field.SetNullable(False)
        with_layer.CreateField(field)
    db.StartTransaction()
    try:
        for record, g in records:
            f = ogr.Feature(with_layer.GetLayerDefn())
            for key, value in record.items():
                if value is not None:
                    f.SetField(key, value)
            f.SetGeometry(ogr.CreateGeometryFromWkb(g.wkb))
            with_layer.CreateFeature(f)
        db.CommitTransaction()
    except Exception:
        db.RollbackTransaction()
        raise


def rows(src, table, key, columns, lines=None, include=None):
    records, geometry = map_shores.read(src, table)
    for r, g in zip(records, geometry):
        if include and not include(r):
            continue
        row = dict(id=str(r[key]), **{c: r[c] for c in columns.split()})
        yield row, lines[r[key]] if lines is not None else g


def join_coast(islands, arcs, bounds, shore_stats):
    """Node the internal drawing endpoints against the physical coastline.

    The registration polygons use an independently digitised outer ring.
    Inserting the foot of the perpendicular in the display ring preserves
    each existing coastal segment exactly. No admin polygon is edited.
    """
    lines = [g for _, _, g in arcs]
    ends, count = np.unique(
        np.vstack([sh.get_coordinates(sh.get_point(lines, k)) for k in (0, -1)]),
        return_counts=True,
        axis=0,
    )
    tips = sh.points(ends[count == 1])
    moves = {}
    for name, p in islands.items():
        xy = sh.get_coordinates(p.exterior)
        segments = sh.linestrings(np.stack([xy[:-1], xy[1:]], axis=1))
        nearest = sh.STRtree(segments).nearest(tips)
        insertions = {}
        for tip, i in zip(tips, nearest):
            if tip.distance(segments[i]) > 20:
                continue
            key = tip.coords[0]
            q = sh.shortest_line(tip, segments[i]).coords[-1]
            if key in moves or i in insertions:
                raise ValueError("Ambiguous coastal junction")
            moves[key] = q
            if q not in segments[i].coords:
                insertions[i] = q
        if insertions:
            xy = np.insert(
                xy, np.asarray(list(insertions)) + 1, list(insertions.values()), axis=0
            )
            islands[name] = sh.Polygon(xy, p.interiors)
            shore_stats["rings"][name]["new_vertices"] = len(xy) - 1
    if len(moves) != len(tips):
        raise ValueError("Unconnected coastline tip")
    out = []
    for level, source, g in arcs:
        xy = list(g.coords)
        for k in (0, -1):
            new = moves.get(xy[k], xy[k])
            start = np.asarray(xy[k])
            if np.linalg.norm(new - start) > 0.001:
                # The nearest inland vertex can be over a kilometre away.
                # Confine the shoreline correction to the first 40 metres.
                leg = np.asarray(xy[1 if k == 0 else -2]) - start
                cut = min(0.5, 40 / np.linalg.norm(leg))
                xy.insert(1 if k == 0 else -1, tuple(start + leg * cut))
            xy[k] = new
        out.append((level, source, sh.LineString(xy)))
    shift = [float(np.linalg.norm(np.subtract(a, b))) for a, b in moves.items()]
    bounds.update(
        coastal_joins=len(moves),
        joins_over_1m=sum(v > 1 for v in shift),
        largest_join_m=round(max(shift), 4),
        refined_km=round(sum(g.length for _, _, g in out) / 1000, 3),
    )
    return out


def draw(folder):
    rivers, roads, network = map_network.refine(PACKAGE)
    arcs, bounds = map_interior.refine(PACKAGE)
    contours, levels = map_contours.refine(PACKAGE)
    islands, lakes, shores = map_shores.refine(
        PACKAGE,
        dict(
            mapped_rivers=np.array(list(rivers.values())),
            mapped_roads=np.array(list(roads.values())),
            boundaries=np.array([b for _, _, b in arcs]),
        ),
    )
    arcs = join_coast(islands, arcs, bounds, shores)
    arcs = map_interior.follow_banks(PACKAGE, arcs, lakes, bounds)
    land = sh.MultiPolygon(list(islands.values()))
    sh.prepare(land)
    if not sh.covers(land, [g for _, g in contours]).all():
        raise ValueError("Contour escapes the coast")
    target = folder / "chart.gpkg"
    with (
        ogr.Open(str(PACKAGE)) as src,
        ogr.GetDriverByName("GPKG").CreateDataSource(str(target)) as db,
    ):
        layer(db, "islands", rows(src, "islands", "name", "name", islands))
        layer(db, "lakes", rows(src, "lakes", "name", "name level_m", lakes))
        layer(
            db,
            "rivers",
            rows(
                src,
                "water_reaches",
                "reach_id",
                "river_name area_km2 season",
                rivers,
                lambda r: r["kind"] == "river",
            ),
        )
        layer(
            db, "roads", rows(src, "net_edges", "id", "name kind class modelled", roads)
        )
        layer(
            db,
            "places",
            rows(src, "places", "place_id", "name residents elevation_m place_type"),
        )
        layer(db, "crossings", rows(src, "net_crossings", "id", "kind"))
        layer(
            db,
            "contours",
            [
                (dict(id=f"line-{i:04d}", height_m=int(h)), g)
                for i, (h, g) in enumerate(contours)
            ],
        )
        layer(
            db,
            "boundaries",
            [
                (dict(id=f"arc-{i:03d}", level=int(level)), g)
                for i, (level, _, g) in enumerate(arcs)
            ],
        )
    if errors := validate_gpkg.check(
        str(target),
        abort_at_first_error=False,
        extra_checks=True,
        warning_as_error=True,
    ):
        raise ValueError(str(errors[:3]))
    report = dict(
        parent=study_catalog.RELEASE,
        description="Derived map geometry in UTM 44S. Use the reference for measurement and routing.",
        inputs={p: fingerprint(ROOT / p) for p in SOURCES},
        gpkg_sha256=fingerprint(target),
        shores=shores,
        boundaries=bounds,
        network=network,
        contours=levels,
    )
    (folder / "audit.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )


def build(folder):
    if folder.exists():
        raise FileExistsError(folder)
    study_catalog.verify(PACKAGE.parent)
    with tempfile.TemporaryDirectory() as work:
        draw(Path(work))
        shutil.copytree(work, folder)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    build(cli.parse_args().folder)
