"""Build a standalone QGIS project alongside an exported Solmara terrain package."""

import argparse
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from osgeo import gdal
from qgis.PyQt.QtCore import QPointF
from qgis.PyQt.QtGui import QColor, QFont, QPainter, QPolygonF
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsBookmark,
    QgsCategorizedSymbolRenderer,
    QgsLayoutItemLabel,
    QgsLayoutItemMap,
    QgsLayoutItemPolyline,
    QgsLayoutItemScaleBar,
    QgsLayoutItemShape,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsPrintLayout,
    QgsRendererCategory,
    QgsColorRampShader,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFillSymbol,
    QgsGeometryGeneratorSymbolLayer,
    QgsHillshadeRenderer,
    QgsLayerTreeModel,
    QgsMapThemeCollection,
    QgsInvertedPolygonRenderer,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPalettedRasterRenderer,
    QgsPalLayerSettings,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsRuleBasedRenderer,
    QgsSingleBandPseudoColorRenderer,
    QgsSingleSymbolRenderer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)

from build_qgis import SITE_STYLES, portable_copy

SEA = "#b5d8db"
INK = "#13343a"
PAPER = "#fff9e8"
PROJECT = "solmara-terrain.qgz"


def dot(colour, size, shape="circle"):
    return QgsMarkerSymbol.createSimple(
        {
            "name": shape,
            "color": colour,
            "size": str(size),
            "outline_color": PAPER,
            "outline_width": "0.28",
        }
    )


def line(colour, width, style="solid"):
    return QgsLineSymbol.createSimple(
        {
            "line_color": colour,
            "line_width": str(width),
            "line_style": style,
            "capstyle": "round",
            "joinstyle": "round",
        }
    )


def channel(colour, width):
    # Simplify at 0.0015 degrees (about 165 m) before rounding bends at national scale.
    # Detailed views keep crossings on their stored reaches.
    generator = QgsGeometryGeneratorSymbolLayer.create({})
    generator.setSymbolType(Qgis.SymbolType.Line)
    generator.setGeometryExpression(
        "if(@map_scale > 300000, smooth(simplify($geometry, 0.0015), 2, 0.24), $geometry)"
    )
    generator.setSubSymbol(line(colour, width))
    symbol = QgsLineSymbol()
    symbol.changeSymbolLayer(0, generator)
    return symbol


def trail():
    # A pale casing keeps the path legible against dark coverage cells.
    symbol = line("255,249,232,180", 0.62)
    symbol.appendSymbolLayer(line("#783933", 0.32, "dash").takeSymbolLayer(0))
    return symbol


def road(colour, width):
    symbol = line("#87573e", width + 0.21)
    symbol.appendSymbolLayer(line(colour, width).takeSymbolLayer(0))
    return symbol


def rules(layer, rows):
    root = QgsRuleBasedRenderer.Rule(None)
    for symbol, expression, title, scale in rows:
        root.appendChild(QgsRuleBasedRenderer.Rule(symbol, 0, scale, expression, title))
    layer.setRenderer(QgsRuleBasedRenderer(root))


def labels(layer, expression, colour=INK, size=9, priority=8, *, along=False):
    text = QgsTextFormat()
    font = QFont("Arial")
    font.setBold(True)
    text.setFont(font)
    text.setSize(size)
    text.setColor(QColor(colour))
    buffer = QgsTextBufferSettings()
    buffer.setEnabled(True)
    buffer.setSize(0.55)
    buffer.setColor(QColor(PAPER))
    buffer.setOpacity(0.88)
    text.setBuffer(buffer)
    settings = QgsPalLayerSettings()
    settings.fieldName = expression
    settings.isExpression = True
    settings.placement = (
        Qgis.LabelPlacement.Curved
        if along
        else Qgis.LabelPlacement.OrderedPositionsAroundPoint
    )
    settings.dist = 1.65
    settings.priority = priority
    settings.setFormat(text)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)


def palette(layer, values):
    layer.setRenderer(
        QgsPalettedRasterRenderer(
            layer.dataProvider(),
            1,
            [
                QgsPalettedRasterRenderer.Class(i, QColor(colour), title)
                for i, colour, title in values
            ],
        )
    )
    layer.renderer().setOpacity(0.84)


def tint(layer):
    ramp = QgsColorRampShader(0, 3000)
    ramp.setColorRampItemList(
        [
            QgsColorRampShader.ColorRampItem(value, QColor(colour), f"{value} m")
            for value, colour in (
                (0, "#eae8bd"),
                (80, "#c8d8a5"),
                (260, "#94bc89"),
                (550, "#76a483"),
                (900, "#adc492"),
                (1300, "#dcc897"),
                (1700, "#d4a976"),
                (2100, "#b98c71"),
                (2500, "#d4b8a1"),
                (3000, "#fff8e4"),
            )
        ]
    )
    shader = QgsRasterShader(0, 3000)
    shader.setRasterShaderFunction(ramp)
    renderer = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader)
    renderer.setClassificationMin(0)
    renderer.setClassificationMax(3000)
    layer.setRenderer(renderer)


def bookmark(project, name, bounds):
    view = QgsBookmark()
    view.setGroup("Solmara")
    view.setName(name)
    view.setExtent(QgsReferencedRectangle(bounds, project.crs()))
    if not project.bookmarkManager().addBookmark(view)[1]:
        raise ValueError(f"Cannot save {name}")


def themes(project):
    root = project.layerTreeRoot()
    model = QgsLayerTreeModel(root)
    collection = project.mapThemeCollection()
    nodes = root.findLayers()
    base = {n.name() for n in nodes if n.isVisible()}
    for name, additions, hidden in (
        ("Mobile · terrain", {"Illustrative masts", "Modelled coverage"}, {"Summits"}),
        ("Mobile · original", {"Original coverage"}, {"Summits"}),
        (
            "Rainy access",
            {"Rainy vehicle closures", "Crossings", "Street crossings"},
            set(),
        ),
        ("Drainage", {"Drainage nodes"}, {"Roads, trails and ferries"}),
        ("Terrain", set(), set()),
    ):
        active = (base | additions) - hidden
        for node in nodes:
            node.setItemVisibilityChecked(node.name() in active)
        collection.insert(
            name, QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        )


def sheet(project, extent, elevation, version="2026.5"):
    """National sheet. Keep the key over open water southwest of the islands."""
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName("Solmara")
    page = QgsLayoutSize(320, 290)
    layout.pageCollection().pages()[0].setPageSize(page)
    frame = QgsLayoutItemMap(layout)
    layout.addLayoutItem(frame)
    frame.attemptResize(page)
    frame.setBackgroundColor(QColor(SEA))
    frame.setFollowVisibilityPresetName("Terrain")
    frame.setFollowVisibilityPreset(True)
    frame.zoomToExtent(extent)
    layout.setReferenceMap(frame)

    def style(size, bold=False):
        fmt = QgsTextFormat()
        font = QFont("Arial")
        font.setBold(bold)
        fmt.setFont(font)
        fmt.setSize(size)
        fmt.setColor(QColor(INK))
        return fmt

    def caption(x, y, text, size, bold=False):
        label = QgsLayoutItemLabel(layout)
        layout.addLayoutItem(label)
        label.setMargin(0)
        label.setTextFormat(style(size, bold))
        label.setText(text)
        label.adjustSizeToText()
        label.attemptMove(QgsLayoutPoint(x, y))

    caption(18, 185, f"FICTIONAL ARCHIPELAGO    /    {version}", 9, True)
    caption(17, 190, "Solmara", 34, True)
    caption(18, 206, "Relief, drainage and access", 14)
    caption(18, 221, "Elevation above sea level (m)", 9, True)
    ramp = elevation.renderer().shader().rasterShaderFunction()
    for i, stop in enumerate(ramp.colorRampItemList()):
        x = 18 + i * 10
        block = QgsLayoutItemShape(layout)
        layout.addLayoutItem(block)
        block.setShapeType(QgsLayoutItemShape.Shape.Rectangle)
        block.setSymbol(
            QgsFillSymbol.createSimple(
                {"color": stop.color.name(), "outline_style": "no"}
            )
        )
        block.attemptResize(QgsLayoutSize(10, 4))
        block.attemptMove(QgsLayoutPoint(x, 227))
        caption(x, 232, str(int(stop.value)), 8)

    for x, name, symbol in (
        (18, "Main road", road("#ffd991", 0.5)),
        (48, "Footpath", trail()),
        (76, "Ferry", line("#247389", 0.36, "dash")),
        (99, "River", line("#257994", 0.38)),
    ):
        stroke = QgsLayoutItemPolyline(
            QPolygonF([QPointF(x, 246), QPointF(x + 9, 246)]), layout
        )
        stroke.setSymbol(symbol)
        layout.addLayoutItem(stroke)
        caption(x + 11, 243.5, name, 9)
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
    scale.setHeight(1.6)
    scale.attemptMove(QgsLayoutPoint(16, 258))
    if not project.layoutManager().addLayout(layout):
        raise ValueError("Cannot create national sheet")


def build(
    directory, *, package="solmara.gpkg", elevation_key="elevation", customise=None
):
    catalog = json.loads((directory / "catalog.json").read_text(encoding="utf-8"))
    project = QgsProject.instance()
    project.setTitle("Solmara · Terrain and connections")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor(SEA))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    metadata = project.metadata()
    # QGIS initializes the author separately from the project save-user fields.
    metadata.setAuthor("Solmara Atlas")
    metadata.setAbstract(
        "Fictional national geography. Heights are metres above model sea level. "
        "Drainage, transport and radio coverage are illustrative. "
        "The 99 named rivers follow the stream network, including lake connections."
    )
    project.setMetadata(metadata)
    root = project.layerTreeRoot()

    def add(group, key, title, symbol=None, *, visible=True):
        if key in catalog["layers"]:
            source = f"{directory / package}|layername={key}"
            layer = QgsVectorLayer(source, title, "ogr")
            if symbol:
                layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        else:
            layer = QgsRasterLayer(str(directory / f"{key}.tif"), title, "gdal")
        if not layer.isValid():
            raise ValueError(f"Invalid source for {title}")
        project.addMapLayer(layer, False)
        node = group.addLayer(layer)
        node.setItemVisibilityChecked(visible)
        node.setExpanded(False)
        return layer

    points = root.addGroup("Places and peaks")
    services = add(points, "services", "Service points", visible=False)
    services.setRenderer(
        QgsCategorizedSymbolRenderer(
            "category",
            [
                QgsRendererCategory(key, dot(colour, 3.2, shape), key.title())
                for key, (colour, shape) in SITE_STYLES.items()
            ],
        )
    )
    labels(services, 'CASE WHEN @map_scale < 18000 THEN "name" END', size=8)
    places = add(points, "places", "Settlements")
    places.setDisplayExpression('"name"')
    rules(
        places,
        [
            (dot(INK, 2.8), '"residents" >= 50000', "Cities and major towns", 0),
            (
                dot(INK, 1.9),
                "residents < 50000 AND place_id LIKE 'ST-%'",
                "Other commune seats",
                0,
            ),
            (
                dot("#48685c", 1.2),
                "place_id LIKE 'LC-%'",
                "Villages and hamlets",
                130000,
            ),
        ],
    )
    labels(
        places,
        """CASE WHEN "residents" >= 15000 OR "place_id" IN ('ST-0904','ST-0739')
                     OR (@map_scale < 240000 AND "place_id" LIKE 'ST-%')
                     OR @map_scale < 100000 THEN "name" END""",
    )
    peaks = add(points, "summits", "Summits", dot("#683933", 2.4, "triangle"))
    labels(peaks, """round("elevation_m") || ' m' """, "#663e30", 8, 6)

    network = root.addGroup("Transport")
    crossings = add(network, "crossings", "Crossings", visible=False)
    crossings.setRenderer(
        QgsCategorizedSymbolRenderer(
            "kind",
            [
                QgsRendererCategory("bridge", dot("#613e2d", 1.5, "square"), "Bridge"),
                QgsRendererCategory(
                    "footbridge", dot("#853c50", 2.4, "diamond"), "Footbridge"
                ),
                QgsRendererCategory(
                    "causeway", dot("#b36c22", 2.2, "hexagon"), "Causeway"
                ),
            ],
        )
    )
    street = add(network, "street_crossings", "Street crossings", visible=False)
    street.setRenderer(crossings.renderer().clone())
    closures = add(
        network,
        "transport_edges",
        "Rainy vehicle closures",
        line("#ba2c3f", 0.8, "dash"),
        visible=False,
    )
    if not closures.setSubsetString("dry_road = 1 AND rainy_road = 0"):
        raise ValueError("Invalid wet-season road permissions")
    roads = add(network, "transport_edges", "Roads, trails and ferries")
    rules(
        roads,
        [
            (line("#247389", 0.36, "dash"), "class = 'ferry'", "Ferry", 0),
            (trail(), "class = 'trail'", "Footpath", 0),
            (road(PAPER, 0.28), "class = 'local road'", "Local road", 0),
            (road("#ffd991", 0.5), "class = 'main road'", "Main road", 0),
            (road("#faaf71", 0.46), "class = 'causeway'", "Causeway", 0),
        ],
    )

    water = root.addGroup("Lakes and drainage")
    add(
        water,
        "lakes",
        "Lakes",
        QgsFillSymbol.createSimple(
            {"color": "#72baca", "outline_color": "#317f95", "outline_width": "0.19"}
        ),
    )
    coast = add(water, "islands", "Coastline")
    # Use the detailed shoreline to trim the outer edges of the 400 m cells.
    ocean = QgsFillSymbol.createSimple(
        {"color": SEA, "outline_color": "#54888a", "outline_width": "0.23"}
    )
    coast.setRenderer(QgsInvertedPolygonRenderer(QgsSingleSymbolRenderer(ocean)))
    streams = add(water, "water_reaches", "Streams")
    rules(
        streams,
        [
            (
                channel("#257994", 0.38),
                "kind = 'river' AND area_km2 >= 65",
                "Main channels",
                0,
            ),
            (
                channel("#3489a1", 0.23),
                "kind = 'river' AND area_km2 < 65 AND season = 'perennial'",
                "Tributaries",
                0,
            ),
            (
                line("#478d9e", 0.18, "dash"),
                "season = 'intermittent'",
                "Intermittent",
                240000,
            ),
            (
                line("#35749d", 0.18, "dot"),
                "kind = 'lake_link'",
                "Lake connections",
                80000,
            ),
        ],
    )
    labels(
        streams,
        """CASE WHEN @map_scale < 220000 AND "kind" = 'river'
           THEN "river_name" END""",
        "#175e7c",
        8,
        4,
        along=True,
    )
    add(
        water,
        "rivers",
        "Named rivers",
        line("#854785", 0.39, "dash"),
        visible=False,
    )

    boundaries = root.addGroup("Administrative boundaries")
    for level, title in enumerate(("Country", "Provinces", "Districts", "Communes")):
        boundary = add(
            boundaries,
            f"adm{level}",
            title,
            QgsFillSymbol.createSimple(
                {
                    "style": "no",
                    "outline_color": "#60476c",
                    "outline_width": str(0.5 - 0.1 * level),
                }
            ),
            visible=False,
        )
        boundary.setDisplayExpression(f'"adm{level}_name"')
    boundaries.setExpanded(False)

    graph = root.addGroup("Network nodes")
    for key, title, colour in [
        ("transport_nodes", "Transport nodes", "#893f24"),
        ("water_nodes", "Drainage nodes", "#116588"),
        ("basin_outlets", "Basin outlets", "#174968"),
    ]:
        add(graph, key, title, dot(colour, 1.5), visible=False)
    graph.setExpanded(False)

    radio = root.addGroup("Mobile service")
    add(
        radio,
        "masts",
        "Illustrative masts",
        dot("#5b356f", 2.4, "triangle"),
        visible=False,
    )
    add(
        radio,
        "communities",
        "Scenario communities",
        dot("#3a564f", 2.2, "diamond"),
        visible=False,
    )
    for key, title in (
        ("mobile", "Modelled coverage"),
        ("mobile_atlas", "Original coverage"),
    ):
        palette(
            add(radio, key, title, visible=False),
            [
                (0, "#d0d1d1", "Unknown"),
                (1, "#92384d", "No service"),
                (2, "#f2ae60", "Voice and SMS"),
                (3, "#a9d8bd", "Patchy 4G"),
                (4, "#177774", "Reliable 4G"),
            ],
        )
    radio.setExpanded(False)

    flow = root.addGroup("Drainage grids")
    add(flow, "outlet", "Receiving sea cell", visible=False)
    add(flow, "contributing_area", "Upstream area (km²)", visible=False)
    palette(
        add(flow, "flow_direction", "Flow direction", visible=False),
        [
            (1, "#f3ca52", "East"),
            (2, "#f79a47", "South-east"),
            (3, "#bc525d", "South"),
            (4, "#904d87", "South-west"),
            (5, "#665ca5", "West"),
            (6, "#417eae", "North-west"),
            (7, "#2d9d9d", "North"),
            (8, "#a1c86b", "North-east"),
        ],
    )
    flow.setExpanded(False)

    land = root.addGroup("Land use and cover")
    farms = add(land, "farm_plots", "Farm plots", visible=False)
    if not farms.setSubsetString('"display" = 1'):
        raise ValueError("Cannot filter unsuitable plots")
    palette_path = (
        Path(__file__).resolve().parents[1] / "data/country/land-palette.json"
    )
    colours = json.loads(palette_path.read_text(encoding="utf-8"))["farmland"]
    farms.setRenderer(
        QgsCategorizedSymbolRenderer(
            "tone",
            [
                QgsRendererCategory(
                    i,
                    QgsFillSymbol.createSimple(
                        {
                            "color": colour,
                            "outline_color": "#fff8d8",
                            "outline_width": "0.12",
                        }
                    ),
                    f"Cropland {i + 1}",
                )
                for i, colour in enumerate(colours)
            ],
        )
    )
    palette(
        add(land, "landcover", "Land cover", visible=False),
        [
            (1, "#72baca", "Lake"),
            (2, "#c4785a", "Settlement"),
            (3, "#e5cb77", "Cropland"),
            (4, "#b2cb8d", "Open vegetation"),
            (5, "#4e886b", "Woodland"),
            (6, "#a6907f", "Bare rock"),
        ],
    )
    land.setExpanded(False)

    terrain = root.addGroup("Relief")
    contours = add(terrain, "contours", "Contours · 100 m")
    rules(
        contours,
        [
            (line("#705033", 0.2), "height_m % 500 = 0", "Index contours", 0),
            (line("#856645", 0.11), "height_m % 500 != 0", "Intermediate contours", 0),
        ],
    )
    contours.setScaleBasedVisibility(True)
    contours.setMinimumScale(140000)
    contours.setOpacity(0.46)
    shade = add(terrain, elevation_key, "Hillshade")
    light = QgsHillshadeRenderer(shade.dataProvider(), 1, 315, 42)
    # The source pixels are in degrees near 10° S. Apply a 1.6× relief
    # exaggeration for shading only. Heights and contours remain unscaled.
    light.setZFactor(1.6 / 110000)
    light.setOpacity(0.48)
    shade.setRenderer(light)
    shade.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    elevation = add(terrain, elevation_key, "Elevation (m)")
    tint(elevation)
    for layer in (shade, elevation):
        # Interpolate source heights before calculating gradients. Interpolation
        # after shading leaves a checkerboard of 400 m cell edges at large scales.
        layer.setResamplingStage(Qgis.RasterResamplingStage.Provider)
        layer.dataProvider().setZoomedInResamplingMethod(
            Qgis.RasterResamplingMethod.Cubic
        )
        layer.dataProvider().setZoomedOutResamplingMethod(
            Qgis.RasterResamplingMethod.Average
        )

    transform = QgsCoordinateTransform(places.crs(), project.crs(), project)
    bounds = transform.transformBoundingBox(coast.extent())
    bounds.scale(1.09)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(bounds, project.crs())
    )
    bookmark(project, "Archipelago", bounds)
    positions = {
        f["place_id"]: transform.transform(f.geometry().asPoint())
        for f in places.getFeatures()
    }
    for origin, name in (("ST-0904", "Orvan highlands"), ("ST-0739", "Pyr crossing")):
        route = QgsRectangle(positions[origin], positions["ST-0271"])
        if origin == "ST-0739":
            for edge in roads.getFeatures():
                if edge["kind"] == "ferry" and edge["ferry_id"] == "FR-02":
                    route.combineExtentWith(
                        transform.transformBoundingBox(edge.geometry().boundingBox())
                    )
        bookmark(project, name, route.buffered(3500))
    themes(project)
    sheet(project, bounds, elevation, catalog.get("release", "2026.5"))
    if customise:
        customise(project, add, catalog)

    if not project.write(str(directory / PROJECT)):
        raise ValueError(project.error())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory.resolve()
    if (folder / PROJECT).exists():
        raise FileExistsError(folder / PROJECT)
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    # Keep SQLite handles, auxiliary raster files and the draft project off
    # the delivery. All sources remain beside the project when relocated.
    with TemporaryDirectory() as work:
        scratch = Path(work)
        for file in [
            folder / "catalog.json",
            folder / "solmara.gpkg",
            *folder.glob("*.tif"),
        ]:
            shutil.copyfile(file, scratch / file.name)
        app = QgsApplication([], False)
        app.setFont(QFont("Arial"))
        app.initQgis()
        try:
            build(scratch)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        portable_copy(scratch / PROJECT, folder / PROJECT)
