"""Build the portable Field.qgz project and detail layers from a staged field edition."""

import argparse
from collections import defaultdict
from contextlib import closing
import csv
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile

from osgeo import gdal, ogr, osr
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsLayerTreeModel,
    QgsMapThemeCollection,
    QgsProject,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QColor
from shapely import Point
from shapely.ops import substring

from address_build import geom, package, put
from address_project import fill
from study_project import application
from terrain_project import bookmark, dot, labels, line, portable_copy, road, rules

A3 = "addresses/addresses.gpkg"
NET = "market/market.gpkg"
PAD = "terraces/terraces.gpkg"
MARKS = "landmarks/landmarks.gpkg"
JOINS = "walks/market_joins.gpkg"
PROJECT = "Field.qgz"
TEAL, RUST, PLUM, INK = "#00766c", "#b74724", "#673464", "#243d46"


def read_rows(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def details(source, stage):
    """Reuse the actual A3 features, including any bends before first contact."""
    with closing(sqlite3.connect(stage / A3)) as db:
        mark_rows = {}
        for table, kind, key, label, fields in (
            (
                "landmarks",
                "landmarks",
                "landmark_id",
                "name",
                "elevation_m sea_m lake_m river_m farm_m",
            ),
            ("directions", "doors", "door_id", "label", "landmark_id"),
        ):
            features = []
            for row in read_rows(
                source
                / "landmarks"
                / (
                    "landmark_changes.csv"
                    if table == "landmarks"
                    else "direction_changes.csv"
                )
            ):
                shape, place, current = db.execute(
                    f"SELECT geom, place_id, {label} FROM {kind} WHERE id=?",
                    (row[key],),
                ).fetchone()
                if current != row[label] or place != row["place_id"]:
                    raise ValueError(f"Stale direction for {row[key]}")
                features.append(
                    (
                        geom(shape),
                        row[key],
                        place,
                        row[key],
                        current,
                        row["previous"],
                        *(row[k] for k in fields.split()),
                    )
                )
            mark_rows[table] = features
        schema = {
            "landmarks": (
                "Point",
                "id place_id landmark_id name previous elevation_m:r sea_m:r lake_m:r river_m:r farm_m:r",
            ),
            "directions": ("Point", "id place_id door_id label previous landmark_id"),
        }
        with closing(package(stage / MARKS, schema, {})) as out, out:
            for table, features in mark_rows.items():
                put(out, table, features)

        fields = "id place_id walk_id door_id site_id edge_id fraction:r plan_m:r effective_m:r removed_m:r rainy_saved_s:r residents:i"
        paths = {"joins": [], "approaches": [], "suffixes": []}
        for row in read_rows(source / "walks/market_joins.csv"):
            key = row["walk_id"]
            shape = db.execute(
                "SELECT geom FROM walks WHERE id=? AND door_id=?", (key, row["door_id"])
            ).fetchone()
            path = geom(shape[0])
            location = Point(float(row["easting"]), float(row["northing"]))
            distance = path.project(location)
            if (
                path.distance(location) > 1e-5
                or abs(distance - float(row["effective_m"])) > 0.0001
            ):
                raise ValueError(f"Route and first contact differ at {key}")
            values = [key, *(row[k.partition(":")[0]] for k in fields.split()[1:])]
            paths["joins"].append((path.interpolate(distance), *values))
            paths["approaches"].append((substring(path, 0, distance), *values))
            if path.length - distance > 0.001:
                paths["suffixes"].append(
                    (substring(path, distance, path.length), *values)
                )
        # A junction can serve several walks. Label once and retain each
        # separate record, including its own resident count, for Identify.
        groups = defaultdict(list)
        for index, (point, *_) in enumerate(paths["joins"]):
            groups[(round(point.x, 3), round(point.y, 3))].append(index)
        for indices in groups.values():
            saved = {round(float(paths["joins"][i][-2]), 1) for i in indices}
            residents = sum(int(paths["joins"][i][-1]) for i in indices)
            label = (
                f"{next(iter(saved)):g} s saved in rain"
                if len(saved) == 1 and saved != {0}
                else ""
            )
            if len(indices) > 1:
                label = f"{len(indices)} walks · {residents} residents\n" + label
            for i in indices:
                paths["joins"][i] += (label if i == indices[0] else None,)
        schema = {
            name: ("Point", fields + " caption")
            if name == "joins"
            else ("LineString", fields)
            for name in paths
        }
        with closing(package(stage / JOINS, schema, {})) as out, out:
            for table, features in paths.items():
                put(out, table, features)


def extent(layer, condition, width, height):
    centre = next(layer.getFeatures(condition)).geometry().centroid().asPoint()
    x, y = centre.x(), centre.y()
    return QgsRectangle(x - width / 2, y - height / 2, x + width / 2, y + height / 2)


def build(stage):
    project = QgsProject.instance()
    project.setTitle("Solmara · From door to street")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor("#f5f0e2"))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        "Match each map theme to its numbered bookmark. Identify a contact for modelled rainy hospital seconds saved, a terrace for proposed levels, or a door for its previous wording. Fictional sites. Neither a survey nor an accessibility assessment."
    )
    project.setMetadata(meta)
    root = project.layerTreeRoot()
    market = root.addGroup("01 · Market Square")
    hill = root.addGroup("02 · Alvindi · 24 steps")
    inland = root.addGroup("03 · Ulmor · Drying racks")
    base = root.addGroup("Lots and public ways")
    base.setExpanded(False)

    def add(group, source, table, title, display, symbol, scale=0, subset=""):
        layer = QgsVectorLayer(f"{stage / source}|layername={table}", title, "ogr")
        if not layer.isValid() or (subset and not layer.setSubsetString(subset)):
            raise ValueError(f"Cannot load {title}")
        layer.setReadOnly(True)
        layer.setDisplayExpression(display)
        if symbol:
            layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        if scale:
            layer.setScaleBasedVisibility(True)
            layer.setMinimumScale(scale)
        project.addMapLayer(layer, False)
        group.addLayer(layer).setExpanded(not symbol)
        return layer

    doors = add(
        market,
        A3,
        "doors",
        "Market entrances",
        "label",
        dot(PLUM, 4.2, "diamond"),
        12000,
        "site_id IN ('MK-001','AT-002')",
    )
    labels(doors, "if(site_id='MK-001','Market Hall','ATM')", PLUM, 12, 10)
    contacts = add(
        market, JOINS, "joins", "First public contacts", "walk_id", dot(TEAL, 3.8)
    )
    labels(contacts, "caption", TEAL, 9, 7)
    approaches = add(
        market,
        JOINS,
        "approaches",
        "Door to first contact",
        "walk_id",
        line(TEAL, 0.9),
        15000,
    )
    add(
        market,
        JOINS,
        "suffixes",
        "Remaining A3 plan",
        "walk_id",
        line(RUST, 0.94, "dash"),
        15000,
    )
    add(
        market,
        A3,
        "structures",
        "Market Hall",
        "id",
        fill("#efba67", "#8a5a31", 0.4),
        15000,
        "id='B-0516-10948'",
    )
    ring = add(
        market,
        NET,
        "net_edges",
        "Market Square",
        "name",
        road("#fff7c6", 2.4),
        20000,
        "name='Market Square'",
    )
    labels(ring, "if(length_m>70,name,NULL)", "#764719", 10, 6, along=True)

    with closing(sqlite3.connect(stage / PAD)) as db:
        keys = (
            "("
            + ",".join(
                k
                for (k,) in db.execute(
                    "SELECT quote(door_id) FROM terraces ORDER BY door_id"
                )
            )
            + ")"
        )
    for table, key, title in (("doors", "id", "Door"), ("gates", "door_id", "Gate")):
        ends = add(
            hill,
            A3,
            table,
            title,
            key,
            dot(PLUM, 3.8, "diamond"),
            3500,
            f"{key} IN {keys}",
        )
        # A cross-layer get_feature call in a label can block a headless renderer
        # waiting on the main thread. The 26 immutable IDs fit in a local lookup.
        height = "pad_m" if table == "doors" else "gate_m"
        with closing(sqlite3.connect(stage / PAD)) as db:
            pairs = ",".join(
                f"{door},{z}"
                for door, z in db.execute(
                    f"SELECT quote(door_id),{height} FROM terraces ORDER BY door_id"
                )
            )
        level = f'map_get(map({pairs}),"{key}")'
        labels(ends, f"concat('{title} · ',round({level},2),' m')", PLUM, 10, 9)
    steps = add(
        hill, PAD, "approaches", "Door to gate", "walk_id", line(PLUM, 1.3), 7000
    )
    labels(steps, "concat(steps,' steps')", PLUM, 12, 10, along=True)
    add(
        hill,
        PAD,
        "retaining",
        "Retaining walls",
        "building_id",
        line("#75462b", 0.55),
        3500,
    )
    pads = add(
        hill,
        PAD,
        "terraces",
        "Proposed pads",
        "building_id",
        fill("0,0,0,0", INK, 0.34),
        8000,
    )
    surface = add(hill, PAD, "surface", "Cut and fill", "building_id", None, 3500)
    rules(
        surface,
        [
            (fill(c, c, 0.05), f, title, 0)
            for c, f, title in (
                ("#bd5534", "ground_m-finish_m > 1", "Cut over 1 m"),
                ("#efad75", "ground_m-finish_m BETWEEN 0.1 AND 1", "Cut 0.1 to 1 m"),
                ("#f5e8c7", "abs(ground_m-finish_m)<0.1", "Within 10 cm"),
                ("#83c8ba", "finish_m-ground_m BETWEEN 0.1 AND 1", "Fill 0.1 to 1 m"),
                ("#257b79", "finish_m-ground_m > 1", "Fill over 1 m"),
            )
        ],
    )

    marks = add(
        inland,
        MARKS,
        "landmarks",
        "Renamed landmarks",
        "name",
        dot(PLUM, 4.8, "diamond"),
    )
    labels(marks, "name", PLUM, 12, 10)
    directions = add(
        inland,
        MARKS,
        "directions",
        "Revised directions",
        "label",
        dot(RUST, 2.7),
        15000,
    )
    labels(directions, "if(@map_scale<2200,label,NULL)", INK, 9, 6)
    add(base, A3, "structures", "Roofs", "id", fill("#d7c9b2", "#988a79", 0.14), 15000)
    add(base, A3, "lanes", "Lanes", "name", line("#a1957d", 0.4, "dash"), 8000)
    streets = add(
        base,
        NET,
        "net_edges",
        "Public network",
        "name",
        line("#adb7af", 1.24),
        0,
        "kind <> 'approach'",
    )
    labels(streets, "if(name!='Market Square',name,NULL)", "#486668", 9, 4, along=True)
    add(base, A3, "lots", "Lots", "id", fill("#fffaf0", "#dcd6c4", 0.14), 7000)

    model = QgsLayerTreeModel(root)
    market_bounds = approaches.extent()
    market_bounds.grow(30)
    home = "building_id='B-040303-01-04743'"
    terrace_bounds = next(pads.getFeatures(home)).geometry().boundingBox()
    terrace_bounds.combineExtentWith(
        next(steps.getFeatures(home)).geometry().boundingBox()
    )
    terrace_bounds.grow(7)
    for group, bounds in (
        (inland, extent(marks, "landmark_id='K-010101-03-00002'", 480, 330)),
        (hill, terrace_bounds),
        (market, market_bounds),
    ):
        bookmark(project, group.name(), bounds)
        for node in root.findLayers():
            node.setItemVisibilityChecked(node.parent() in (group, base))
        project.mapThemeCollection().insert(
            group.name(), QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        )
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(bounds, project.crs())
    )
    if not project.write(str(stage / PROJECT)):
        raise ValueError(project.error())


def main(source):
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    gdal.UseExceptions()
    ogr.UseExceptions()
    osr.UseExceptions()
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
        stage = Path(directory) / "field"
        for path in (A3, NET, PAD, MARKS, JOINS):
            (stage / path).parent.mkdir(exist_ok=True, parents=True)
            if path in (A3, NET, PAD):
                shutil.copyfile(source / path, stage / path)
        details(source, stage)
        app = application(Path(directory) / "profile")
        try:
            build(stage)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        for path in (MARKS, JOINS):
            shutil.copyfile(stage / path, source / path)
        portable_copy(stage / PROJECT, source / PROJECT)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    main(cli.parse_args().field.resolve())
