"""Build Addresses.qgz, or only Housing.qgz when housing.gpkg is present."""

import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from osgeo import gdal
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsFillSymbol,
    QgsProject,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsRelation,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
    QgsVectorLayerJoinInfo,
)
from qgis.PyQt.QtGui import QColor

from study_project import application
from terrain_project import bookmark, dot, labels, line, portable_copy, road, rules

PROJECT = "Addresses.qgz"
HOUSING = "Housing.qgz"
BASE = "../current/solmara.gpkg"


def fill(colour, edge, width=0.16):
    return QgsFillSymbol.createSimple(
        {
            "color": colour,
            "outline_color": edge,
            "outline_width": str(width),
        }
    )


def build(folder, housing=False):
    project = QgsProject.instance()
    project.setTitle(
        "Solmara · Homes and shelter"
        if housing
        else "Solmara · From street to dwelling"
    )
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor("#c5e0e6"))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    description = (
        "Fictional addresses. Use project bookmarks for pilots. Identify a door "
        "to explore units, reports and aliases. Occupancy includes history. "
        "An address does not establish residence or tenure."
    )
    if housing:
        description += (
            " Roof materials are illustrative. Enable Shelter exercise and select "
            "one phase to compare temporary layouts. Neither phase changes occupancy."
        )
    meta.setAbstract(description)
    project.setMetadata(meta)
    root = project.layerTreeRoot()
    tables = {}
    group = root.addGroup("Find a door · optional overlays")
    if housing:
        exercise = root.addGroup("Shelter exercise")
    addresses = root.addGroup("Addresses")
    context = root.addGroup("National context")
    register = root.addGroup("Register · includes history")
    register.setExpanded(False)

    def add(key, title, display, symbol=None, scale=0, *, subset="", visible=True):
        if group == context:
            source = BASE
        elif key in {
            "homes",
            "waymarks",
            "shelter_sites",
            "shelter_paths",
            "shelter_pads",
            "directions",
        }:
            source = "housing.gpkg"
        else:
            source = "addresses.gpkg"
        layer = QgsVectorLayer(
            f"{(folder / source).resolve()}|layername={key}", title, "ogr"
        )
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
        node = group.addLayer(layer)
        node.setItemVisibilityChecked(visible)
        node.setExpanded(key == ("homes" if housing else "structures"))
        if not subset:
            tables[key] = layer
        return layer

    for title, condition, colour in (
        (
            "Case histories",
            "id IN (SELECT context_door_id FROM address_cases)",
            "#bd3544",
        ),
        ("Number unknown", "number_state='unknown'", "#dc9226"),
        ("Number inapplicable", "number_state='inapplicable'", "#825291"),
    ):
        add(
            "doors",
            title,
            "label",
            dot(colour, 3.2, "diamond"),
            25000,
            subset=condition,
            visible=False,
        )
    add(
        "walks",
        "Walk to network",
        "door_id || ' · ' || round(distance_m) || ' m'",
        line("#008686", 0.42, "dash"),
        3500,
        visible=False,
    )

    if housing:
        # A single switch hides the entire scenario. The two pad layouts can
        # never be active together, even when edited from the layer tree.
        group = exercise.addGroup("Phase")
        for field, title, shelters in (
            (
                "initial",
                "Initial shelter",
                [
                    ("tent", "Canvas tent", "#f7deaa", "#93632a"),
                    ("tarp", "Tarpaulin", "#78a5ba", "#305974"),
                ],
            ),
            (
                "recovery",
                "Recovery",
                [
                    ("core", "Timber frame", "#b4bdb4", "#654531"),
                ],
            ),
        ):
            kinds = shelters + [
                ("water", "Water point", "#38a9a0", "#184f50"),
                ("wash", "Latrines", "#cb7653", "#71372c"),
            ]
            allowed = ",".join(f"'{kind}'" for kind, *_ in kinds)
            pads = add(
                "shelter_pads",
                title,
                f"{field} || ' · ' || id",
                scale=16000,
                subset=f"{field} IN ({allowed})",
            )
            rules(
                pads,
                [
                    (fill(colour, edge), f"{field}='{kind}'", label, 0)
                    for kind, label, colour, edge in kinds
                ],
            )
            group.findLayer(pads.id()).setExpanded(True)
        group.setIsMutuallyExclusive(True, 0)
        group = exercise
        add("shelter_paths", "Access paths", "id", line("#725024", 0.48, "dash"), 16000)
        sites = add(
            "shelter_sites",
            "Exercise sites",
            "place_id || ' · ' || id",
            fill("#f8ecd0", "#956031", 0.32),
            40000,
        )
        exercise.setItemVisibilityChecked(False)

    changes = None
    if housing:
        # Some inland landmarks have revised names. Keep the original label
        # available on the door and join corrections only where supplied.
        uri = (folder / "housing.gpkg").resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            revised = db.execute(
                "SELECT 1 FROM gpkg_contents WHERE table_name='directions'"
            ).fetchone()
        if revised:
            group = register
            changes = add("directions", "Revised directions", "label")

    group = addresses
    places = add("localities", "Settlements", "name || ' · ' || postcode")
    rules(
        places,
        [
            (dot("#22434c", 2.2), "residents >= 20000", "Cities", 0),
            (dot("#336869", 1.4), "residents < 20000", "Towns and villages", 340000),
        ],
    )
    places.setScaleBasedVisibility(True)
    places.setMaximumScale(13000)
    labels(places, "name", size=9)
    marks = add(
        "waymarks" if housing else "landmarks",
        "Landmarks",
        "name",
        dot("#197457", 3, "triangle"),
        18000,
    )
    labels(marks, "name", "#125341", 9, 10)
    doors = add("doors", "Entrances", "label || ' · ' || id", scale=6500)
    direction = "label"
    if changes is not None:
        join = QgsVectorLayerJoinInfo()
        join.setJoinLayer(changes)
        join.setJoinFieldName("door_id")
        join.setTargetFieldName("id")
        join.setPrefix("revised_")
        join.setJoinFieldNamesSubset(["label"])
        join.setUsingMemoryCache(True)
        if not doors.addJoin(join):
            raise ValueError("Cannot join revised directions")
        direction = "coalesce(revised_label,label)"
        doors.setDisplayExpression(f"{direction} || ' · ' || id")
    rules(
        doors,
        [
            (dot("#b52d36", 3, "diamond"), "site_id='MK-001'", "Market entrance", 0),
            (dot("#19344b", 1.45), "coalesce(site_id,'') <> 'MK-001'", "Door", 0),
        ],
    )
    labels(
        doors,
        f"""CASE WHEN access_point='atm' THEN 'ATM'
        WHEN site_id='MK-001' OR basis='premises' THEN label
        WHEN @map_scale < 1200 AND access_point='main' THEN coalesce(number,{direction})
        END""",
        size=8,
        priority=6,
    )
    add("gates", "Gates", "door_id", dot("#b65820", 1.55, "square"), 2000)
    if housing:
        homes = add(
            "homes",
            "Roof materials",
            "kind || ' · ' || roof || ' · ' || id",
            scale=24000,
        )
        rules(
            homes,
            [
                (fill(colour, edge), f"roof='{roof}'", roof.title(), 0)
                for roof, colour, edge in [
                    ("metal", "#92acb2", "#495e65"),
                    ("concrete", "#d0c8b7", "#746f60"),
                    ("tile", "#c47556", "#833d2e"),
                    ("thatch", "#c6a05a", "#805627"),
                ]
            ],
        )
    buildings = add(
        "structures",
        "Buildings",
        "id || ' · ' || \"use\"",
        scale=24000,
        visible=not housing,
    )
    rules(
        buildings,
        [
            (fill(colour, edge), f"\"use\" = '{kind}'", title, 0)
            for kind, title, colour, edge in [
                ("housing", "Housing", "#dfc3a2", "#976f54"),
                ("mixed", "Shop and home", "#e89f65", "#9d5832"),
                ("market", "Market", "#d76753", "#8c3d36"),
                ("service", "Service", "#6db1ad", "#266c68"),
                ("office", "Office", "#a4accf", "#596484"),
                ("store", "Store", "#b9ad9d", "#766456"),
                ("workshop", "Workshop", "#bb9278", "#715541"),
                ("farm-base", "Farm", "#adbc79", "#68713b"),
            ]
        ],
    )
    lanes = add(
        "lanes",
        "Local access and terraces",
        "coalesce(nullif(name,''),kind)",
        scale=20000,
    )
    rules(
        lanes,
        [
            (road("#fff9e8", 0.76), "kind='lane'", "Lane", 0),
            (line("#826444", 0.32, "dash"), "kind='path'", "Path", 0),
            (line("#ad6838", 0.74, "dot"), "kind='steps'", "Steps", 0),
            (line("#8b9b74", 0.24), "kind='terrace'", "Terrace edge", 0),
            (line("#8f502c", 1.25), "kind='jetty'", "Jetty", 0),
            (line("#b49c76", 0.26), "kind='link'", "Link", 6000),
        ],
    )
    labels(
        lanes,
        """CASE WHEN kind='jetty' OR @map_scale<2500
        OR (kind='lane' AND @map_scale<5500) THEN name END""",
        "#704c33",
        8,
        7,
        along=True,
    )
    add(
        "lots",
        "Lots",
        "neighbourhood || ' · ' || id",
        fill("#f7f0dd", "#cfc3a9", 0.12),
        9500,
    )

    group = context
    roads = add("net_edges", "Roads, trails and ferries", "coalesce(name,id)")
    rules(
        roads,
        [
            (road("#f1cd83", 1.1), "class IN ('main road','causeway')", "Main road", 0),
            (road("#fff7db", 0.84), "class='local road'", "Local road", 150000),
            (line("#987046", 0.36, "dash"), "class='trail'", "Trail", 50000),
            (line("#246388", 0.48, "dash"), "class='ferry'", "Ferry", 0),
        ],
    )
    add(
        "water_reaches",
        "Streams",
        "coalesce(river_name,reach_id)",
        line("#62aac0", 0.48),
        110000,
    )
    add("lakes", "Lakes", "name", fill("#b5dce7", "#62aac0"))
    add(
        "parcels",
        "Cropland",
        "id",
        fill("#dfdfb9", "#bdc79c"),
        38000,
        subset="land_use='cropland'",
    )
    add("islands", "Land", "name", fill("#e9ebd8", "#87acac"))

    group = register
    for key, title, display in [
        ("address_units", "Units", "coalesce(label,id)"),
        ("premises", "Premises", "name"),
        ("occupancy", "Households over time", "household_id"),
        ("address_aliases", "Aliases", "label"),
        ("address_cases", "Case histories", "title"),
        ("edition", "Edition", "version"),
    ]:
        add(key, title, display)
    relations = [
        ("place_lots", "localities", "lots", "place_id"),
        ("lot_buildings", "lots", "structures", "parcel_id"),
        ("building_doors", "structures", "doors", "building_id"),
        ("door_gates", "doors", "gates", "door_id"),
        ("door_walks", "doors", "walks", "door_id"),
        ("door_aliases", "doors", "address_aliases", "door_id"),
        ("door_reports", "doors", "address_cases", "context_door_id"),
        ("door_units", "doors", "address_units", "door_id"),
        ("unit_premises", "address_units", "premises", "unit_id"),
        ("unit_occupancy", "address_units", "occupancy", "unit_id"),
    ]
    if housing:
        relations.append(("building_home", "structures", "homes", "id"))
    for key, parent, child, field in relations:
        relation = QgsRelation()
        relation.setId(key)
        relation.setName(tables[child].name())
        relation.setReferencedLayer(tables[parent].id())
        relation.setReferencingLayer(tables[child].id())
        relation.addFieldPair(field, "id")
        if not relation.isValid():
            raise ValueError(key)
        project.relationManager().addRelation(relation)

    views = [
        ("Marindi", 170, doors, "site_id='MK-001'"),
        (
            "Orchard Lane",
            80,
            doors,
            "place_id='ST-0516' AND label='6 Orchard Lane' AND basis='premises'",
        ),
        ("Navaro", 260, places, "id='ST-0649'"),
        ("Orvan", 235, places, "id='ST-0904'"),
        ("Pyr Village", 420, places, "id='ST-0739'"),
        ("Pyr Landing", 68, lanes, "place_id='ST-0739' AND kind='jetty'"),
    ]
    if housing:
        views.extend(
            [
                ("Pine Drive", 80, doors, "id='D-0649-198873'"),
                ("Twin Pepper House", 72, doors, "id='D-0904-100273'"),
                ("Navaro shelter exercise", 65, sites, "place_id='ST-0649'"),
                ("Orvan shelter exercise", 44, sites, "place_id='ST-0904'"),
            ]
        )
    for name, radius, layer, query in views:
        (feature,) = layer.getFeatures(query)
        centre = feature.geometry().centroid().asPoint()
        bounds = QgsRectangle.fromCenterAndSize(centre, 2.8 * radius, 2 * radius)
        bookmark(project, name, bounds)
        if name == "Marindi":
            project.viewSettings().setDefaultViewExtent(
                QgsReferencedRectangle(bounds, project.crs())
            )
    if not project.write(str(folder / (HOUSING if housing else PROJECT))):
        raise ValueError(project.error())


def main(folder):
    # QGIS may write journals, sidecars and backups. Only open disposable copies.
    housing = (folder / "housing.gpkg").is_file()
    output = HOUSING if housing else PROJECT
    with TemporaryDirectory() as work:
        stage = Path(work) / "addresses"
        sources = ["addresses.gpkg", BASE]
        if housing:
            sources.append("housing.gpkg")
        for name in sources:
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / name, stage / name)
        app = application(Path(work) / "profile")
        try:
            build(stage, housing)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        portable_copy(stage / output, folder / output)


if __name__ == "__main__":
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    main(parser.parse_args().folder.resolve())
