"""Write a portable QGIS chart beside the display-only chart.gpkg."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from osgeo import gdal
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsFillSymbol,
    QgsInvertedPolygonRenderer,
    QgsProject,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsSettings,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QSettings
from qgis.PyQt.QtGui import QColor

from terrain_project import bookmark, dot, labels, line, portable_copy, rules

SEA, LAND, INK = "#cde5eb", "#fbf6e5", "#203f4b"


@contextmanager
def application(profile):
    """Keep both Qt startup preferences and the QGIS profile in scratch."""
    profile = profile.resolve()
    profile.mkdir()
    os.environ["QGIS_CUSTOM_CONFIG_PATH"] = str(profile)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    ini = QSettings.Format.IniFormat
    QSettings.setDefaultFormat(ini)
    QSettings.setPath(ini, QSettings.Scope.UserScope, str(profile))
    if not Path(QgsSettings().fileName()).resolve().is_relative_to(profile):
        raise RuntimeError("Cannot isolate QGIS startup settings")
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    app = QgsApplication([], False)
    try:
        app.initQgis()
        yield app
    finally:
        QgsProject.instance().clear()
        app.exitQgis()


def caption(layer, expression, colour, size, priority, *, distance=0.65):
    """Follow lines, joining reaches with one name. Keep lake names horizontal."""
    labels(layer, expression, colour, size, priority, along=True)
    settings = layer.labeling().settings()
    settings.dist = distance
    if layer.name() == "lakes":
        settings.placement = Qgis.LabelPlacement.Horizontal
    else:
        settings.mergeLines = True
    text = settings.format()
    font = text.font()
    font.setBold(False)
    font.setItalic(layer.name() in {"rivers", "lakes"})
    text.setFont(font)
    settings.setFormat(text)
    layer.labeling().setSettings(settings)


def build(folder):
    project = QgsProject.instance()
    project.setTitle("Solmara · Islands and highlands")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor(LAND))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        "A fictional archipelago. Generalised drawing geometry for display only. "
        "Use project bookmarks to explore the islands. Zoom for paths, crossings "
        "and 100 m contours. Toggle boundaries for administrative divisions."
    )
    project.setMetadata(meta)

    def layer(key, title, *, visible=True):
        source = f"{folder / 'chart.gpkg'}|layername={key}"
        vector = QgsVectorLayer(source, key, "ogr")
        if not vector.isValid() or vector.crs() != project.crs():
            raise ValueError(f"Invalid chart layer or CRS for {key}")
        vector.setDisplayExpression(title)
        project.addMapLayer(vector, False)
        node = project.layerTreeRoot().addLayer(vector)
        node.setItemVisibilityChecked(visible)
        node.setExpanded(False)
        return vector

    places = layer("places", "name || ' · ' || round(elevation_m) || ' m'")
    key = "residents >= 20000 OR id IN ('ST-0187','ST-0739','ST-0904')"
    rules(
        places,
        [
            (dot(INK, 2.45), key, "Principal towns and landmarks", 0),
            (
                dot("#45616a", 1.8),
                f"NOT ({key}) AND id LIKE 'ST-%'",
                "Other centres",
                250000,
            ),
            (dot("#6f7770", 1.35), "id LIKE 'LC-%'", "Localities", 95000),
        ],
    )
    labels(
        places,
        f"""CASE WHEN {key} OR (@map_scale < 250000 AND id LIKE 'ST-%')
                       OR @map_scale < 95000 THEN name END""",
        INK,
        9,
    )

    crossings = layer("crossings", "kind || ' · ' || id")
    crossings.setScaleBasedVisibility(True)
    crossings.setMinimumScale(85000)
    rules(
        crossings,
        [
            (dot("#91472d", 1.7, "square"), "kind='bridge'", "Bridge", 0),
            (dot("#72564a", 1.65, "diamond"), "kind='footbridge'", "Footbridge", 0),
            (dot("#70533a", 1.8), "kind='causeway'", "Causeway", 0),
        ],
    )

    roads = layer("roads", """coalesce(nullif(name,''), "class")""")
    rules(
        roads,
        [
            (line("#427897", 0.41, "dash"), "class='ferry'", "Ferry", 0),
            (line("#93553e", 0.61), "class='causeway'", "Causeway", 0),
            (line("#b25c3c", 0.48), "class='main road'", "Main road", 0),
            (
                line("#c8845b", 0.33),
                "class='local road' AND kind='alignment'",
                "Local road",
                0,
            ),
            (
                line("#c8845b", 0.28),
                "class='local road' AND kind!='alignment'",
                "Streets and approaches",
                160000,
            ),
            (
                line("#92644b", 0.28, "dash"),
                "class='trail' AND kind='alignment'",
                "Trail",
                0,
            ),
            (
                line("#92644b", 0.24, "dash"),
                "class='trail' AND kind!='alignment'",
                "Local paths",
                125000,
            ),
        ],
    )
    caption(
        roads,
        """CASE WHEN class='ferry' OR (@map_scale < 46000
                        AND kind NOT IN ('access_path','approach')) THEN name END""",
        "#854933",
        8,
        3,
    )

    boundaries = layer("boundaries", "'Level ' || level", visible=False)
    rules(
        boundaries,
        [
            (line("#76617e", 0.4, "dash"), "level=1", "Province", 0),
            (line("#977f96", 0.3, "dash"), "level=2", "District", 310000),
            (line("#937b91", 0.25, "dot"), "level=3", "Commune", 160000),
        ],
    )

    # Mask receiving cells beyond the waterline in a single pass. Ferries and
    # crossings remain above both water surfaces, with their geometry intact.
    lakes = layer("lakes", "name || ' · ' || round(level_m) || ' m'")
    lakes.setRenderer(
        QgsSingleSymbolRenderer(
            QgsFillSymbol.createSimple(
                {
                    "color": "#a5d6e5",
                    "outline_color": "#5597af",
                    "outline_width": "0.24",
                }
            )
        )
    )
    caption(lakes, "CASE WHEN @map_scale < 180000 THEN name END", "#1a5d7e", 10, 7)
    islands = layer("islands", "name")
    sea = QgsFillSymbol.createSimple(
        {"color": SEA, "outline_color": "#6b9b9e", "outline_width": "0.3"}
    )
    islands.setRenderer(QgsInvertedPolygonRenderer(QgsSingleSymbolRenderer(sea)))

    rivers = layer("rivers", "coalesce(river_name, id)")
    rules(
        rivers,
        [
            (
                line("#3783a9", 0.5),
                "season='perennial' AND area_km2 >= 65",
                "Main rivers",
                0,
            ),
            (
                line("#579aba", 0.32),
                "season='perennial' AND area_km2 < 65",
                "Tributaries",
                0,
            ),
            (
                line("#649ebc", 0.22, "dash"),
                "season='intermittent'",
                "Intermittent channels",
                140000,
            ),
        ],
    )
    caption(
        rivers, "CASE WHEN @map_scale < 180000 THEN river_name END", "#20648e", 8.5, 5
    )

    contours = layer("contours", "height_m || ' m'")
    rules(
        contours,
        [
            (line("#bda37c", 0.2), "height_m % 500 = 0", "Index · 500 m", 0),
            (
                line("#d7c6a9", 0.13),
                "height_m % 500 != 0",
                "Intermediate · 100 m",
                180000,
            ),
        ],
    )
    caption(
        contours,
        """CASE WHEN @map_scale < 135000 AND height_m % 500 = 0
                          THEN height_m || ' m' END""",
        "#816242",
        7.5,
        2,
        distance=0,
    )

    bounds = islands.extent()
    bounds.scale(1.09)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(bounds, project.crs())
    )
    bookmark(project, "Archipelago", bounds)
    for island in islands.getFeatures("name IN ('Pyr','Nor')"):
        extent = island.geometry().boundingBox()
        extent.scale(1.36)
        bookmark(project, island["name"], extent)
    for name, anchor, radius in [
        ("Marindi", "ST-0516", 4900),
        ("Highlands", "ST-0904", 10500),
    ]:
        (site,) = places.getFeatures(f"id='{anchor}'")
        centre = site.geometry().asPoint()
        bookmark(
            project,
            name,
            QgsRectangle.fromCenterAndSize(centre, 2 * radius, 2 * radius),
        )
    if not project.write(str(folder / "Chart.qgz")):
        raise ValueError(project.error())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder.resolve()
    with TemporaryDirectory() as work:
        stage = Path(work).resolve()
        shutil.copyfile(folder / "chart.gpkg", stage / "chart.gpkg")
        with application(stage / "profile"):
            build(stage)
        portable_copy(stage / "Chart.qgz", folder / "Chart.qgz")
