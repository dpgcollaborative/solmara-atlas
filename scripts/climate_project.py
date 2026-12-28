"""Build Climate.qgz alongside the portable Solmara climate sources."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from osgeo import gdal
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFillSymbol,
    QgsInvertedPolygonRenderer,
    QgsLayerTreeModel,
    QgsLayoutItemLabel,
    QgsLayoutItemMap,
    QgsLayoutItemScaleBar,
    QgsLayoutItemShape,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsMapThemeCollection,
    QgsPrintLayout,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsSingleSymbolRenderer,
    QgsTextFormat,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QColor, QFont

from study_project import application as study_application, ramp
from terrain_project import bookmark, dot, labels, palette, portable_copy, rules

PROJECT = "Climate.qgz"
RAIN, DRY, TEMP, COAST = (
    "baseline_rain_mm.tif",
    "baseline_dry_mm.tif",
    "baseline_temp_c.tif",
    "coast/threshold_100m.tif",
)
SEA, LAND, INK, SOFT = "#c9e2e8", "#f7f2e3", "#173845", "#466371"
RAIN_STOPS = [
    (600, "#e8b063"),
    (1000, "#fae2ad"),
    (1500, "#bedfc4"),
    (2000, "#65c0ae"),
    (2500, "#268d9b"),
    (3000, "#2b5a85"),
    (3800, "#2b2049"),
]
DRY_STOPS = [
    (50, "#aa4928"),
    (150, "#e69048"),
    (250, "#f5d591"),
    (350, "#f3edc1"),
    (450, "#9acdb6"),
    (550, "#338f85"),
    (700, "#154f62"),
]
TEMP_STOPS = [
    (7, "#373873"),
    (12, "#536fa4"),
    (16, "#89b9c9"),
    (20, "#ece4ba"),
    (23, "#f8bd73"),
    (25, "#e77b46"),
    (28, "#a53540"),
]
LEVELS = [
    (1, "#6b244d", "+25 cm"),
    (2, "#b33555", "+50 cm"),
    (3, "#dd653a", "+1 m"),
    (4, "#ecad4d", "+2 m"),
    (5, "#f1d88b", "+3 m"),
]
ACCESS = [
    ("stranded_14 = 0", "#91a49d", 1.3, "No additional loss"),
    ("stranded_14 > 0 AND stranded_14 < 500", "#e69539", 2.5, "1 to 499"),
    ("stranded_14 >= 500 AND stranded_14 < 2000", "#dd5636", 3.5, "500 to 1,999"),
    ("stranded_14 >= 2000", "#862448", 4.8, "2,000 or more"),
]
PRINCIPAL = "residents >= 20000 OR place_id IN ('ST-0187','ST-0739','ST-0904')"


@contextmanager
def application(profile):
    # Use the study profile to resolve QGIS's default font on macOS.
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    app = study_application(profile)
    try:
        yield app
    finally:
        QgsProject.instance().clear()
        app.exitQgis()


def fill(colour, edge=None):
    options = {"color": colour, "outline_width": "0.21"}
    if edge:
        options["outline_color"] = edge
    else:
        options["outline_style"] = "no"
    return QgsFillSymbol.createSimple(options)


def sheet(project, extent, name, subtitle, heading, entries, note, accent):
    """Keep title and key outside the map, including when labels move at print DPI."""
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(name)
    layout.pageCollection().pages()[0].setPageSize(QgsLayoutSize(320, 226))
    frame = QgsLayoutItemMap(layout)
    layout.addLayoutItem(frame)
    frame.attemptMove(QgsLayoutPoint(82, 0))
    frame.attemptResize(QgsLayoutSize(238, 226))
    frame.setBackgroundColor(QColor(SEA))
    frame.setFollowVisibilityPresetName(name)
    frame.setFollowVisibilityPreset(True)
    frame.zoomToExtent(extent)
    layout.setReferenceMap(frame)

    def style(size, colour=INK, bold=False):
        fmt = QgsTextFormat()
        font = QFont("Arial")
        font.setBold(bold)
        fmt.setFont(font)
        fmt.setSize(size)
        fmt.setColor(QColor(colour))
        return fmt

    def caption(x, y, text, size=10, colour=INK, bold=False):
        label = QgsLayoutItemLabel(layout)
        layout.addLayoutItem(label)
        label.setMargin(0)
        label.setTextFormat(style(size, colour, bold))
        label.setText(text)
        label.adjustSizeToText()
        label.attemptMove(QgsLayoutPoint(x, y))

    def swatch(x, y, w, h, colour, circle=False):
        shape = QgsLayoutItemShape(layout)
        layout.addLayoutItem(shape)
        kind = QgsLayoutItemShape.Shape
        shape.setShapeType(kind.Ellipse if circle else kind.Rectangle)
        shape.setSymbol(fill(colour))
        shape.attemptResize(QgsLayoutSize(w, h))
        shape.attemptMove(QgsLayoutPoint(x, y))

    number, title = name.split(" · ")
    swatch(9, 12, 9, 1.3, accent)
    caption(9, 17, f"SOLMARA   /   CLIMATE     {number}", 10, accent, True)
    caption(9, 28, title, 19, INK, True)
    caption(9, 43, subtitle, 11, SOFT)
    caption(9, 76, heading, 10, INK, True)
    for i, (colour, text, size) in enumerate(entries):
        y = 87 + i * 8
        if size:
            swatch(13 - size / 2, y + 2.3 - size / 2, size, size, colour, True)
        else:
            swatch(9, y, 8, 5, colour)
        caption(20, y, text, 10)
    swatch(9, 151, 63, 0.3, "#b7cacc")
    caption(9, 157, note, 10, SOFT)
    scale = QgsLayoutItemScaleBar(layout)
    layout.addLayoutItem(scale)
    scale.setLinkedMap(frame)
    scale.setStyle("Line Ticks Down")
    scale.setUnits(Qgis.DistanceUnit.Kilometers)
    scale.setUnitLabel(" km")
    scale.setNumberOfSegments(2)
    scale.setNumberOfSegmentsLeft(0)
    scale.setUnitsPerSegment(10)
    scale.setTextFormat(style(8))
    scale.setHeight(1.7)
    scale.attemptMove(QgsLayoutPoint(7, 188))
    caption(9, 210, "FICTIONAL GEOGRAPHY", 8, SOFT, True)
    if not project.layoutManager().addLayout(layout):
        raise ValueError(f"Cannot create climate layout {name}")


def compose(folder):
    project = QgsProject.instance()
    project.setTitle("Solmara · Climate and service access")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor(SEA))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        "Fictional 1995–2014 climate and undated stress tests. Switch map themes "
        "or open the corresponding print layout. Coastal counts represent residents "
        "at occupied buildings. Hospital journeys start at place centres."
    )
    project.setMetadata(meta)
    root = project.layerTreeRoot()

    def add(layer):
        if not layer.isValid() or layer.crs().authid() != "EPSG:4326":
            raise ValueError(f"Invalid source or CRS for {layer.name()}")
        project.addMapLayer(layer, False)
        node = root.addLayer(layer)
        node.setExpanded(False)
        return layer

    def vector(table, title, display):
        layer = add(
            QgsVectorLayer(f"{folder / 'climate.gpkg'}|layername={table}", title, "ogr")
        )
        layer.setReadOnly(True)
        layer.setDisplayExpression(display)
        return layer

    def grid(path, title, stops):
        layer = add(QgsRasterLayer(str(folder / path), title, "gdal"))
        ramp(layer, stops)
        layer.renderer().setClassificationMin(stops[0][0])
        layer.setResamplingStage(Qgis.RasterResamplingStage.Provider)
        layer.dataProvider().setZoomedInResamplingMethod(
            Qgis.RasterResamplingMethod.Bilinear
        )
        return layer

    places = vector(
        "places",
        "Places · 1995–2014",
        "name || ' · ' || round(rain_mm) || ' mm/year · ' || round(dry_mm) || ' mm May–Oct · ' || round(temp_c,1) || ' °C'",
    )
    rules(
        places,
        [
            (dot(INK, 2.4), PRINCIPAL, "Main towns and landmarks", 0),
            (dot(SOFT, 1.6), f"NOT ({PRINCIPAL})", "Other places", 230000),
        ],
    )
    labels(
        places, f"CASE WHEN {PRINCIPAL} OR @map_scale < 150000 THEN name END", INK, 9
    )
    screened = vector(
        "places",
        "Residents screened · +1 m",
        "name || ' · ' || coast_1m || ' screened at +1 m'",
    )
    rules(
        screened,
        [
            (dot("#113e69", 3.6), "coast_1m > 0", "Occupied buildings reached", 0),
            (
                dot("#879c98", 1.2),
                "coast_1m = 0",
                "No occupied buildings reached",
                150000,
            ),
        ],
    )
    labels(
        screened,
        "CASE WHEN coast_1m > 0 THEN name || ' · ' || format_number(coast_1m,0) WHEN @map_scale < 95000 THEN name END",
        INK,
        8,
    )
    access = vector(
        "places",
        "Newly without a hospital route · +14%",
        "name || ' · ' || stranded_14 || ' newly without a hospital route'",
    )
    rules(
        access,
        [
            (dot(colour, size), expr, caption, 0)
            for expr, colour, size, caption in ACCESS
        ],
    )
    labels(
        access,
        f"""CASE WHEN stranded_14 > 0 AND
                   (@map_scale < 250000 OR stranded_14 = maximum(stranded_14, group_by:=district_code))
                 THEN name || ' · ' || format_number(stranded_14,0)
                 WHEN {PRINCIPAL} OR @map_scale < 95000 THEN name END""",
        INK,
        8,
    )
    for layer, distance in ((screened, 2.4), (access, 3.0)):
        settings = layer.labeling().settings()
        settings.dist = distance
        layer.labeling().setSettings(settings)
    services = vector(
        "service_sites",
        "Service sites · +1 m",
        "name || ' · ' || placement || ' · ' || edge_classes",
    )
    rules(
        services,
        [
            (dot("#88263b", 3.2), "screened_1m = 1", "On connected low ground", 0),
            (dot("#354654", 2.2), "screened_1m = 0", "Other mapped sites", 0),
        ],
    )
    homes = vector(
        "home_grid",
        "Residents at home · 100 m",
        "residents || ' residents · ' || households || ' households'",
    )
    rules(
        homes,
        [
            (
                fill("#b14133", "#faf3df"),
                "threshold_code BETWEEN 1 AND 3",
                "Reached at +1 m",
                0,
            ),
            (
                fill("#abb885", "#faf3df"),
                "threshold_code NOT BETWEEN 1 AND 3",
                "Other occupied cells",
                0,
            ),
        ],
    )
    for local in (homes, services):
        local.setScaleBasedVisibility(True)
        local.setMinimumScale(97000)
    shore = vector("islands", "Coastline", "name")
    shore.setRenderer(
        QgsInvertedPolygonRenderer(QgsSingleSymbolRenderer(fill(SEA, "#65939d")))
    )
    rain = grid(RAIN, "Annual rainfall · mm", RAIN_STOPS)
    dry = grid(DRY, "May to October rainfall · mm", DRY_STOPS)
    temp = grid(TEMP, "Mean temperature · °C", TEMP_STOPS)
    coast = add(
        QgsRasterLayer(
            str(folder / COAST), "First ocean connection · 100 m cells", "gdal"
        )
    )
    palette(
        coast,
        [
            (0, LAND, "Unreached through +3 m"),
            *LEVELS,
            (252, "#86bbc4", "Channel"),
            (253, "#73b3c5", "Lake"),
            (254, SEA, "Ocean"),
        ],
    )
    coast.renderer().setOpacity(1)
    islands = vector("islands", "Land", "name")
    islands.setRenderer(QgsSingleSymbolRenderer(fill(LAND)))

    transform = QgsCoordinateTransform(places.crs(), project.crs(), project)
    extent = transform.transformBoundingBox(islands.extent())
    extent.scale(1.13)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(extent, project.crs())
    )
    bookmark(project, "Archipelago", extent)
    rows = list(places.getFeatures())
    for field, theme in (("coast_1m", "Coast"), ("stranded_14", "Hospital routes")):
        top = max(rows, key=lambda f: f[field])
        point = transform.transform(top.geometry().asPoint())
        bookmark(
            project,
            theme + " · " + top["name"],
            QgsRectangle.fromCenterAndSize(point, 24000, 21000),
        )

    model = QgsLayerTreeModel(root)

    def theme(title, layers, *key):
        for node in root.findLayers():
            node.setItemVisibilityChecked(node.layer() in [*layers, shore, islands])
            node.setExpanded(node.layer() == layers[-1])
        state = QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        project.mapThemeCollection().insert(title, state)
        sheet(project, extent, title, *key)

    lost = sum(r["stranded_14"] for r in rows)
    reached = sum(r["coast_1m"] for r in rows)
    lookup = {r["place_id"]: r for r in rows}
    orvan, marindi = lookup["ST-0904"], lookup["ST-0516"]
    theme(
        "05 · Hospital access",
        [access],
        f"In this test, 14% more rain\nleaves {lost:,} more residents\nwithout a hospital route.\nDaily rain rises from 130 mm\nto 148.2 mm.",
        "Newly without a route",
        [(colour, label, size) for _, colour, size, label in ACCESS],
        "Both ferries pause in each case.\nCrossings close for inspection\nwhere every channel test exceeds\nthe bank under both soil models.",
        "#862448",
    )
    theme(
        "04 · Coastal screening",
        [screened, services, homes, coast],
        f"At +1 m the screen reaches\noccupied buildings housing\n{reached:,} residents.",
        "First connected water level",
        [(colour, label, None) for _, colour, label in LEVELS]
        + [("#113e69", "Residents at +1 m", 3.6)],
        "Levels above model sea level.\nThe 100 m grid tests connections\nto the ocean. It omits tides, surge\nand local defences.",
        "#94324c",
    )
    theme(
        "03 · Mean temperature",
        [places, temp],
        "Average air temperature\nacross the archipelago\nfrom 1995 to 2014.",
        "Degrees Celsius",
        [(colour, str(value) + " °C", None) for value, colour in TEMP_STOPS],
        f"The mean in upland Orvan is\n{orvan['temp_c']:.1f} °C, compared with {marindi['temp_c']:.1f} °C\nin Marindi.",
        "#a53b38",
    )
    theme(
        "02 · Dry-season rain",
        [places, dry],
        "Average rainfall from May\nthrough October during the\n1995–2014 baseline.",
        "Millimetres in six months",
        [(colour, f"{value:,} mm", None) for value, colour in DRY_STOPS],
        f"These six months bring Orvan\n{orvan['dry_mm']:,.0f} mm of rain and Marindi\n{marindi['dry_mm']:,.0f} mm on average.",
        "#965129",
    )
    # Record the opening theme last so its legend stays expanded.
    theme(
        "01 · Annual rainfall",
        [places, rain],
        "Mean annual precipitation\nacross the archipelago\nfrom 1995 to 2014.",
        "Millimetres per year",
        [(colour, f"{value:,} mm", None) for value, colour in RAIN_STOPS],
        f"Orvan receives {orvan['rain_mm']:,.0f} mm a year\non average, compared with\n{marindi['rain_mm']:,.0f} mm in Marindi.",
        "#146e76",
    )
    if not project.write(str(folder / PROJECT)):
        raise ValueError(project.error())


def build(folder: Path):
    folder = folder.resolve()
    if (folder / PROJECT).exists():
        raise FileExistsError(folder / PROJECT)
    # QGIS may write raster sidecars and database journals. Stage copies only.
    with TemporaryDirectory() as work:
        stage = Path(work).resolve()
        for name in ("climate.gpkg", RAIN, DRY, TEMP, COAST):
            (stage / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(folder / name, stage / name)
        with application(stage / "profile"):
            compose(stage)
        portable_copy(stage / PROJECT, folder / PROJECT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder)
