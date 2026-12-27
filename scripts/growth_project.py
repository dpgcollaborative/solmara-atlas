"""Build Growth.qgz beside growth.gpkg, with one selectable year at a time."""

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
    QgsGeometryGeneratorSymbolLayer,
    QgsPointXY,
    QgsProject,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QColor

from address_build import geom
from growth_model import YEARS
from study_project import application
from terrain_project import bookmark, dot, labels, line, portable_copy, road, rules

PROJECT = "Growth.qgz"
AXES = [("Regional road", "kind='road'"), ("Regional trail", "kind='trail'")]
DATA = Path(__file__).resolve().parents[1] / "data"
DETAIL_SCALE = 35000
RADII = {
    "ST-0516": 450,
    "ST-0904": 320,
    "ST-0907": 605,
    "ST-0739": 550,
    "ST-0649": 780,
    "ST-0012": 840,
}
NATIONAL_RADII = {
    **RADII,
    "ST-0901": 420,  # Fenyr
    "LC-010304-05": 125,  # Luryr
    "ST-0187": 730,  # Nor Village
    "ST-0486": 460,  # Talmera
    "ST-0149": 380,  # Peira
    "ST-0906": 580,  # Albrena
}
COLOURS = {
    "1950–1979": ("#8d443a", "#64322c"),
    "1980–1999": ("#ce7752", "#864831"),
    "2000–2014": ("#eda84c", "#aa6b2a"),
    "2015–2026": ("#57a799", "#286761"),
}


def project_sources(editions):
    if editions == {"2026.7", "2026.7-A2", "2026.7-H1"}:
        return DATA / "addresses/addresses.gpkg", RADII
    if editions == {"2026.8", "2026.8-A3", "2026.8-H2", "2026.7-G1"}:
        return DATA / "field/addresses/addresses.gpkg", NATIONAL_RADII
    raise ValueError(f"Unrecognised growth input editions: {sorted(editions)}")


def building_periods(year):
    periods = [("Earlier site", f"built_year > {year}")] if year < YEARS[-1] else []
    for lo, hi in zip(YEARS, YEARS[1:]):
        if hi <= year:
            periods.append(
                (f"{lo + 1}–{hi}", f"built_year > {lo} AND built_year <= {hi}")
            )
    return periods


def street_types(year):
    return [
        ("Path", f"kind='path' OR (kind='lane' AND upgrade_year > {year})"),
        ("Lane", f"kind='lane' AND upgrade_year <= {year}"),
        ("Connection", "kind='link'"),
        ("Steps", "kind='steps'"),
        ("Terrace edge", "kind='terrace'"),
        ("Jetty", "kind='jetty'"),
    ]


def fill(colour, edge, width):
    return QgsFillSymbol.createSimple(
        {
            "color": colour,
            "outline_color": edge,
            "outline_width": str(width),
        }
    )


def building_symbol(label):
    if label in COLOURS:
        return fill(*COLOURS[label], 0.13)
    # A hypothetical predecessor is known only as a site. Do not draw the
    # surviving building's outline until the year of construction.
    marker = QgsGeometryGeneratorSymbolLayer.create({})
    marker.setSymbolType(Qgis.SymbolType.Marker)
    marker.setGeometryExpression("point_on_surface($geometry)")
    marker.setSubSymbol(dot("#62456f", 2.2, "diamond"))
    symbol = QgsFillSymbol()
    symbol.changeSymbolLayer(0, marker)
    return symbol


def snapshot(project, group, folder, year, national):
    def layer(key, title, display, symbol=None, optional=False):
        uri = f"{folder / 'growth.gpkg'}|layername={key}"
        item = QgsVectorLayer(uri, title, "ogr")
        if not item.isValid() or (
            not optional and not item.setSubsetString(f"first_year <= {year}")
        ):
            raise ValueError(f"Cannot load {title} for {year}")
        item.setReadOnly(True)
        item.setDisplayExpression(display)
        if national:
            item.setScaleBasedVisibility(True)
            item.setMinimumScale(DETAIL_SCALE)
        if symbol:
            item.setRenderer(QgsSingleSymbolRenderer(symbol))
        project.addMapLayer(item, False)
        node = group.addLayer(item)
        node.setItemVisibilityChecked(not optional)
        node.setExpanded(key == "structures")
        return item

    if year == YEARS[-1]:
        layer(
            "gates", "Gates", "door_id", dot("#163f55", 1.65, "square"), optional=True
        )
        layer(
            "walks",
            "Walk to network",
            "door_id || ' · ' || round(distance_m) || ' m'",
            line("#006594", 0.38, "dash"),
            optional=True,
        )

    buildings = layer(
        "structures",
        "Sites and construction",
        f"CASE WHEN built_year > {year} THEN 'Earlier site · ' || first_year "
        "ELSE id || ' · ' || built_year END",
    )
    rules(
        buildings,
        [
            (building_symbol(label), condition, label, 0)
            for label, condition in building_periods(year)
        ],
    )

    streets = layer("lanes", "Local access", "id || ' · opened ' || first_year")
    symbols = {
        "Lane": road("#fff8de", 0.62),
        "Path": line("#815531", 0.34, "dash"),
        "Connection": line("#997453", 0.25, "dot"),
        "Steps": line("#713e54", 0.68, "dot"),
        "Terrace edge": line("#829766", 0.24),
        "Jetty": line("#4a7182", 1.2),
    }
    rules(
        streets,
        [
            (symbols[label], condition, label, 0)
            for label, condition in street_types(year)
        ],
    )
    if year == YEARS[-1]:
        labels(
            streets,
            "CASE WHEN kind='jetty' OR @map_scale < 3800 THEN name END",
            "#643d27",
            8,
            7,
            along=True,
        )
    layer(
        "lots",
        "Modelled yards",
        "id || ' · ' || first_year",
        fill("#f4ead6", "#d4c6a9", 0.1),
    )


def regional_context(project, folder, national):
    """Keep the same undated reference beneath every local snapshot."""
    layer = QgsVectorLayer(
        f"{folder / 'growth.gpkg'}|layername=axes",
        "Regional alignments · undated",
        "ogr",
    )
    if not layer.isValid():
        raise ValueError("Cannot load regional alignments")
    layer.setReadOnly(True)
    layer.setDisplayExpression("coalesce(nullif(name,''), edge_id)")
    if national:
        # Adjacent settlements can clip the same alignment at different
        # points. Solid, uncased strokes avoid doubled rims and offset dashes.
        symbols = [line("#ce9349", 0.93), line("#758971", 0.47)]
        layer.setScaleBasedVisibility(True)
        layer.setMinimumScale(130000)
    else:
        symbols = [road("#f6c578", 1.15), line("#81927d", 0.47, "dash")]
    rules(
        layer,
        [
            (symbol, condition, label, 0)
            for symbol, (label, condition) in zip(symbols, AXES, strict=True)
        ],
    )
    project.addMapLayer(layer, False)
    project.layerTreeRoot().addLayer(layer)


def locator(project, folder):
    """Keep 2026 centres available for navigation independently of the year."""
    layer = QgsVectorLayer(
        f"{folder / 'growth.gpkg'}|layername=localities",
        "Settlement locator · 2026",
        "ogr",
    )
    if not layer.isValid() or layer.featureCount() != 415:
        raise ValueError("Expected 415 settlement centres")
    layer.setReadOnly(True)
    layer.setDisplayExpression("name || ' · ' || district || ' · ' || id")
    layer.setScaleBasedVisibility(True)
    layer.setMaximumScale(DETAIL_SCALE)
    keys = ", ".join(f"'{key}'" for key in NATIONAL_RADII)
    rules(
        layer,
        [
            (dot("#953e28", 3.2), f"id IN ({keys})", "Bookmarked", 0),
            (dot("#306464", 1.7), f"id NOT IN ({keys})", "Other settlements", 0),
        ],
    )
    labels(layer, f"CASE WHEN @map_scale < 180000 OR id IN ({keys}) THEN name END")
    project.addMapLayer(layer, False)
    project.layerTreeRoot().addLayer(layer)


def district_map(project, folder):
    layer = QgsVectorLayer(
        f"{folder / 'growth.gpkg'}|layername=districts", "Districts · 2026", "ogr"
    )
    if not layer.isValid() or layer.featureCount() != 12:
        raise ValueError("Missing field district boundaries")
    layer.setReadOnly(True)
    layer.setDisplayExpression("name")
    layer.setRenderer(QgsSingleSymbolRenderer(fill("#e6ebdf", "#93aaa2", 0.17)))
    project.addMapLayer(layer, False)
    project.layerTreeRoot().addLayer(layer)
    project.setBackgroundColor(QColor("#b7d6d1"))
    extent = layer.extent()
    extent.scale(1.11)
    bookmark(project, "Solmara", extent)


def build(folder):
    uri = (folder / "growth.gpkg").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        editions = {row[0] for row in db.execute("SELECT edition FROM inputs")}
    register, radii = project_sources(editions)
    national = "2026.8" in editions
    project = QgsProject.instance()
    project.setTitle("Solmara · Simulated settlement growth")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    project.setBackgroundColor(QColor("#e6ebdf"))
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    description = (
        "Select a settlement year and a project bookmark. The five dates are "
        "simulations. Diamonds indicate possible earlier sites. Building colours "
        "show construction periods. Yard extents are illustrative. Dashed paths "
        "can become lanes. Regional roads and trails provide undated reference "
        "alignments across all years. Gates and walks are optional in 2026."
    )
    if national:
        description += (
            " Open the Solmara bookmark for the 2026 settlement locator. "
            "Zoom closer than 1:35,000 for the selected year. Small settlements "
            "can have no modelled sites in early years."
        )
    meta.setAbstract(description)
    project.setMetadata(meta)
    selector = project.layerTreeRoot().addGroup("Settlement year")
    for year in reversed(YEARS):
        group = selector.addGroup(str(year))
        snapshot(project, group, folder, year, national)
        group.setExpanded(year == YEARS[-1])
    selector.setIsMutuallyExclusive(True, 0)
    if national:
        locator(project, folder)
    regional_context(project, folder, national)
    if national:
        district_map(project, folder)
    # Copy only the named view extents. No layer references the register.
    with closing(sqlite3.connect(register.as_uri() + "?mode=ro", uri=True)) as db:
        for key, radius in radii.items():
            name, blob = db.execute(
                "select name,geom from localities where id=?", (key,)
            ).fetchone()
            centre = geom(blob)
            bounds = QgsRectangle.fromCenterAndSize(
                QgsPointXY(centre.x, centre.y), 2.8 * radius, 2 * radius
            )
            bookmark(project, name, bounds)
            if key == "ST-0516":
                project.viewSettings().setDefaultViewExtent(
                    QgsReferencedRectangle(bounds, project.crs())
                )
    if not project.write(str(folder / PROJECT)):
        raise ValueError(project.error())


def main(folder):
    # Keep provider journals, backups and settings away from delivered files.
    with TemporaryDirectory() as work:
        stage = Path(work).resolve()
        shutil.copyfile(folder / "growth.gpkg", stage / "growth.gpkg")
        app = application(stage / "profile")
        try:
            build(stage)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        portable_copy(stage / PROJECT, folder / PROJECT)


if __name__ == "__main__":
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    main(parser.parse_args().folder.resolve())
