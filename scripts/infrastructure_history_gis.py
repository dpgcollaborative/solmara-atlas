"""Add two portable QGIS files to a freshly built Solmara history directory."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from osgeo import gdal, ogr, osr
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsLayerTreeModel,
    QgsLayoutItemLabel,
    QgsLayoutItemScaleBar,
    QgsMapThemeCollection,
    QgsProject,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsRelation,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)

from climate_project import INK, LAND, SEA, application, fill, sheet
from infrastructure_history import DATA, collect, tabulate
from infrastructure_history_model import read
from infrastructure_history_network import ADDRESSES
from infrastructure_project import shapes
from reconcile_project import point
from terrain_project import bookmark, dot, labels, line, portable_copy, rules

PACKAGE, PROJECT = "History.gpkg", "History.qgz"
NATIONAL = "01 · Opening years"
CASES = "05 · Case sites"
STORM = (
    (
        "02 · First reports",
        "2025-02-14",
        "14 February",
        "Five weekly reports are missing.\nTwo sites are listed as closed.\nTwo have unknown status.",
    ),
    (
        "03 · Revised reports",
        "2025-03-10",
        "10 March",
        "Tamor’s duty log corrects the\nclosure. Three sites without\nreports were open but could\nnot transmit their forms.",
    ),
    (
        "04 · Monthly returns",
        "2025-03-31",
        "31 March",
        "Two returns arrived after the\n10 March deadline. Selvano’s\nreturn is still outstanding at\nthe end of follow-up.",
    ),
)
YEARS = (
    ("opening_year < 1980", "#3c305f", "1965 to 1979", 3.8),
    ("opening_year BETWEEN 1980 AND 1999", "#245d90", "1980 to 1999", 3.2),
    ("opening_year BETWEEN 2000 AND 2009", "#098073", "2000 to 2009", 2.8),
    ("opening_year >= 2010", "#ce5a25", "2010 to 2025", 2.5),
)
WEEKLY = (
    (
        "clinic_service = 'open' AND weekly_return = 'received'",
        "#147561",
        "Open · report received",
        4.8,
    ),
    (
        "clinic_service = 'open' AND weekly_return = 'outstanding' AND reporting_channel = 'unavailable'",
        "#265d97",
        "Open · no channel",
        4.8,
    ),
    ("clinic_service = 'closed'", "#ae3625", "Listed as closed", 4.8),
    ("clinic_service = 'unknown'", "#685c74", "Status unknown", 4.8),
)
MONTHLY = (
    ("monthly_return = 'on_time'", "#147561", "Received by 10 March", 4.8),
    ("monthly_return = 'late'", "#ae5625", "Received late", 4.8),
    ("monthly_return = 'outstanding'", "#685c74", "Still outstanding", 4.8),
)


def database(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    return closing(db)


def layers(folder):
    # Recheck the sealed inputs and the exact editions behind the four CSVs.
    expected = collect(DATA)
    for name in ("facilities", "sites", "changes", "cyclone_returns"):
        if (folder / f"{name}.csv").read_bytes() != tabulate(expected[name]):
            raise ValueError(f"Stale history input {name}.csv")
    with database(DATA / "reconciled/Services.gpkg") as db:
        districts = (
            "SELECT geom, district_code, name FROM districts ORDER BY district_code"
        )
        towns = """SELECT geom, place_id, name FROM places
                   WHERE residents >= 20000 OR place_id='ST-0739' ORDER BY place_id"""
        yield (
            "districts",
            4326,
            "MultiPolygon",
            "district_code",
            list(shapes(db, districts)),
        )
        yield "places", 4326, "Point", "place_id", list(shapes(db, towns))

    sites = {s["site_id"]: s for s in read(folder / "sites.csv")}
    changes = read(folder / "changes.csv")
    yield "changes", None, "None", "key", [(None, r) for r in changes]
    with database(DATA / "reference" / ADDRESSES) as db:
        # School and shelter share a building but have different entrances.
        doors = {s["site_id"]: s["door_id"] for s in sites.values() if s["door_id"]}
        hall = next(r for r in changes if r["key"] == "CY-001")
        doors[hall["site_id"]] = hall["door_id"]
        points = []
        for geom, row in shapes(
            db,
            "SELECT geom,site_id,id AS door_id,access_point,building_id FROM doors WHERE site_id != '' ORDER BY id",
        ):
            key = row["site_id"]
            if doors.get(key) == row["door_id"]:
                site = sites[key]
                row.update({field: site[field] for field in ("name", "place", "as_of")})
                points.append((geom, row))
        if len(points) != len(doors):
            raise ValueError("Missing G2 entrance")
        yield "case_doors", 32744, "Point", "site_id", points
        lanes = """SELECT geom,id,name FROM lanes
                   WHERE place_id IN ('ST-0516','ST-0739','ST-0271') ORDER BY id"""
        yield "lanes", 32744, "LineString", "id", list(shapes(db, lanes))
        hosts = {r["building_id"] for _, r in points}
        buildings = """SELECT geom,id,built_year FROM structures
                       WHERE id IN (SELECT building_id FROM doors WHERE site_id != '') ORDER BY id"""
        footprints = [(g, r) for g, r in shapes(db, buildings) if r["id"] in hosts]
        yield "case_buildings", 32744, "Polygon", "id", footprints

    facilities = read(folder / "facilities.csv")
    pins = {
        s["site_id"]: point(float(s["longitude"]), float(s["latitude"]))
        for s in facilities
    }
    yield (
        "facilities",
        4326,
        "Point",
        "site_id",
        [(pins[s["site_id"]], s) for s in facilities],
    )
    yield (
        "cyclone_returns",
        4326,
        "Point",
        None,
        [
            (pins[r["site_id"]], dict(r, place=sites[r["site_id"]]["place"]))
            for r in read(folder / "cyclone_returns.csv")
        ],
    )


def package(folder, path):
    with (
        gdal.ExceptionMgr(),
        ogr.ExceptionMgr(),
        osr.ExceptionMgr(),
        gdal.config_option("OGR_CURRENT_DATE", "2026-04-30T00:00:00.000Z"),
        ogr.GetDriverByName("GPKG").CreateDataSource(str(path)) as db,
    ):
        for name, epsg, shape, unique, rows in layers(folder):
            crs = None
            if epsg:
                crs = osr.SpatialReference()
                crs.ImportFromEPSG(epsg)
            layer = db.CreateLayer(
                name,
                crs,
                getattr(ogr, "wkb" + shape),
                options=[
                    f"DESCRIPTION=Fictional Solmara history on G2 and P2 · {name}"
                ],
            )
            kinds = {
                "opening_year": ogr.OFTInteger,
                "built_year": ogr.OFTInteger,
                "longitude": ogr.OFTReal,
                "latitude": ogr.OFTReal,
            }
            for k in rows[0][1]:
                field = ogr.FieldDefn(k, kinds.get(k, ogr.OFTString))
                field.SetUnique(k == unique)
                layer.CreateField(field)
            layer.StartTransaction()
            for geom, row in rows:
                feature = ogr.Feature(layer.GetLayerDefn())
                if geom:
                    feature.SetGeometry(ogr.CreateGeometryFromWkb(geom))
                for k, v in row.items():
                    if v not in (None, ""):
                        feature.SetField(k, v)
                layer.CreateFeature(feature)
            layer.CommitTransaction()


def compose(stage):
    project = QgsProject.instance()
    project.setTitle("Solmara · Infrastructure history")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor(SEA))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        "Fictional cases. Use the Solmara and Cyclone bookmarks for the four print themes. For Case sites, open Marindi, Carrowen Harbour or Pyr Village and inspect the related changes. Each change has an effective and a recording date. Superseded records stay in the table."
    )
    project.setMetadata(meta)
    root = project.layerTreeRoot()

    def vector(table, title, display, tip, subset=""):
        layer = QgsVectorLayer(f"{stage / PACKAGE}|layername={table}", title, "ogr")
        if not layer.isValid() or (subset and not layer.setSubsetString(subset)):
            raise ValueError(f"Invalid history layer {title}")
        layer.setReadOnly(True)
        layer.setDisplayExpression(display)
        layer.setMapTipTemplate(tip)
        project.addMapLayer(layer, False)
        root.addLayer(layer)
        return layer

    changes = vector(
        "changes",
        "Changes · all versions",
        "effective || ' · recorded ' || recorded || ' · ' || key || coalesce(' replaces ' || replaces,'') || ' · ' || summary",
        "[% summary %]<br>Effective [% effective %] · recorded [% recorded %]",
    )
    doors = vector(
        "case_doors",
        "Case sites · January 2026 doors",
        "name",
        "<b>[% name %]</b><br>[% site_id %] · [% access_point %] · [% door_id %]<br>See related changes for dated records.",
    )
    doors.setRenderer(QgsSingleSymbolRenderer(dot("#833253", 3.9)))
    labels(doors, "if(access_point = 'shelter','Carrowen shelter hall',name)", INK, 9)
    relation = QgsRelation()
    relation.setId("site_changes")
    relation.setName("Dated changes · all versions")
    relation.setReferencedLayer(doors.id())
    relation.setReferencingLayer(changes.id())
    relation.addFieldPair("site_id", "site_id")
    project.relationManager().addRelation(relation)
    hall = vector(
        "case_doors",
        "Shelter opened · 11 February 2025",
        "name",
        "Carrowen shelter hall · [% door_id %]<br>Opened 11 February 2025 · duration unknown",
        "access_point = 'shelter'",
    )
    hall.setRenderer(QgsSingleSymbolRenderer(dot("#833253", 3.9)))
    labels(hall, "'Carrowen · hall opened 11 Feb'", INK, 9)
    hosts = vector(
        "case_buildings",
        "Current host buildings",
        "id",
        "[% id %] · built [% built_year %]",
    )
    hosts.setRenderer(QgsSingleSymbolRenderer(fill("#e8d2ba", "#a08468")))
    lanes = vector(
        "lanes", "Current lanes", "coalesce(name,id)", "[% coalesce(name,id) %]"
    )
    lanes.setRenderer(QgsSingleSymbolRenderer(line("#bdafa0", 0.31)))
    lanes.setScaleBasedVisibility(True)
    lanes.setMinimumScale(40000)
    sites = vector(
        "facilities",
        "Opening year · January 2026 inventory",
        "name || ' · ' || opening_year",
        "<b>[% name %]</b> · [% site_id %]<br>Opened [% opening_year %]<br>January 2026 · [% position %]",
    )
    labels(
        sites,
        "CASE WHEN @map_scale < 80000 THEN name || ' · ' || opening_year END",
        INK,
        8,
    )
    storm = []
    for title, day, _, _ in STORM:
        layer = vector(
            "cyclone_returns",
            title + " · " + day,
            "place || ' · ' || recorded",
            "<b>[% place %]</b> · [% site_id %] · known by [% recorded %]<br>On 14 February 2025 · [% clinic_service %] · channel [% reporting_channel %]<br>Weekly report · [% weekly_return %]<br>February return · [% monthly_return %]",
            f"recorded = '{day}'",
        )
        labels(layer, "place", INK, 10)
        storm.append(layer)
    places = vector("places", "Selected settlements", "name", "[% name %]")
    places.setRenderer(QgsSingleSymbolRenderer(dot(INK, 1.5)))
    labels(places, "name", INK, 8)
    districts = vector("districts", "Current districts", "name", "[% name %]")
    districts.setRenderer(QgsSingleSymbolRenderer(fill(LAND, "#8a948f")))
    transform = QgsCoordinateTransform(districts.crs(), project.crs(), project)
    country = transform.transformBoundingBox(districts.extent())
    country.scale(1.12)
    coast = transform.transformBoundingBox(storm[0].extent())
    coast.scale(1.21)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(country, project.crs())
    )
    bookmark(project, "Solmara", country)
    bookmark(project, "Cyclone", coast)
    for place in ("Marindi", "Pyr Village", "Carrowen Harbour"):
        bounds = QgsRectangle()
        for f in doors.getFeatures():
            if f["place"] == place:
                bounds.combineExtentWith(f.geometry().asPoint())
                if f["site_id"] == "MK-001":
                    bookmark(
                        project,
                        "Marindi Market",
                        QgsRectangle.fromCenterAndSize(
                            f.geometry().asPoint(), 130, 110
                        ),
                    )
        bookmark(
            project, place, bounds.buffered(335 if place == "Carrowen Harbour" else 225)
        )

    model = QgsLayerTreeModel(root)

    def theme(title, active):
        for node in root.findLayers():
            node.setItemVisibilityChecked(
                node.layer() == districts or node.layer() in active
            )
            node.setExpanded(node.layer() == active[0])
        project.mapThemeCollection().insert(
            title, QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        )

    def page(title, active, extent, legend, intro, heading, note):
        rules(
            active[0],
            [(dot(color, size), test, text, 0) for test, color, text, size in legend],
        )
        theme(title, active)
        sheet(
            project,
            extent,
            title,
            intro,
            heading,
            [(color, text, size) for _, color, text, size in legend]
            + (
                [("#833253", "Shelter opened 11 Feb", 3.9)]
                if hall in active
                else [(INK, "Selected settlement", 1.5)]
            ),
            note,
            legend[0][1],
        )
        for item in project.layoutManager().layoutByName(title).items():
            if isinstance(item, QgsLayoutItemLabel):
                item.setText(item.text().replace("CLIMATE", "HISTORY"))
                item.adjustSizeToText()
            elif isinstance(item, QgsLayoutItemScaleBar) and extent == coast:
                item.setUnitsPerSegment(3)

    theme(CASES, [doors, hosts, lanes])
    for layer, (title, _, cutoff, note) in zip(storm, STORM, strict=True):
        monthly = title == STORM[-1][0]
        page(
            title,
            [layer, hall],
            coast,
            MONTHLY if monthly else WEEKLY,
            f"Carrowen · six sample clinics\nEvidence by {cutoff} 2025.\nClinic points show current\nregister locations. Their doors\nare unknown.",
            "February returns" if monthly else "Care on 14 February 2025",
            note,
        )
    page(
        NATIONAL,
        [sites, places],
        country,
        YEARS,
        "When did the 261 permanent\nhealth sites listed on 1 January\n2026 first open? Past closures\nare missing from this view.",
        "Year the facility opened",
        "Locations are current. Fifteen\nsites have mapped entrances.\nThe other marks are illustrative.\nBuildings may be newer than\nthe facilities they host.",
    )
    if not project.write(str(stage / PROJECT)):
        raise ValueError(project.error())


def build(folder):
    folder = folder.resolve(strict=True)
    dest = folder / "gis"
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        stage = Path(work).resolve()
        package(folder, stage / PACKAGE)
        with application(stage / "profile"):
            compose(stage)
        portable_copy(stage / PROJECT, stage / "portable.qgz")
        dest.mkdir()
        for src, target in ((PACKAGE, PACKAGE), ("portable.qgz", PROJECT)):
            with (
                (stage / src).open("rb") as source,
                (dest / target).open("xb") as output,
            ):
                shutil.copyfileobj(source, output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    try:
        build(cli.parse_args().folder)
    except (OSError, ValueError) as error:
        cli.error(str(error))
