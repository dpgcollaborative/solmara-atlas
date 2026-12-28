"""Build Solmara Maps in QGIS from the companion Maps.gpkg and rasters."""

import argparse
import json
from pathlib import Path
import tempfile

from osgeo import gdal
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsDateTimeRange,
    QgsFillSymbol,
    QgsHillshadeRenderer,
    QgsInvertedPolygonRenderer,
    QgsLayerTreeModel,
    QgsMapThemeCollection,
    QgsProject,
    QgsProperty,
    QgsRasterLayer,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsSingleSymbolRenderer,
    QgsSymbolLayer,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsBilinearRasterResampler,
)
from qgis.PyQt.QtCore import QDateTime, Qt
from qgis.PyQt.QtGui import QColor

from maps_qgis_data import fingerprint, overview
from study_project import application, ramp
from terrain_project import (
    bookmark,
    dot,
    labels,
    line,
    palette,
    portable_copy,
    road,
    rules,
)

PROJECT = "Solmara Maps.qgz"
OCEAN = "#a9dbe7"
TEAL = "#006c63"
RAIN = ["#f5e3ad", "#cbe4c1", "#79ccc2", "#3294aa", "#165d87", "#293765"]
HEAT = ["#275585", "#629cbf", "#b7d4df", "#f5f2d9", "#f6c587", "#e58352", "#a03439"]
ACCESS = ["#9b3949", "#d87247", "#f6b95e", "#f4e3a1", "#65b7a3", "#04696c"]
AGE = ["#fff1c1", "#c9e6a3", "#71c9ac", "#289e9b", "#126586", "#20365e"]


def fill(colour, border=None, width=0.12):
    options = {"color": colour, "outline_style": "no"}
    if border:
        options.update(
            outline_style="solid", outline_color=border, outline_width=str(width)
        )
    return QgsFillSymbol.createSimple(options)


def coloured(border):
    symbol = fill("#d1b796", border, 0.08)
    symbol.symbolLayer(0).setDataDefinedProperty(
        QgsSymbolLayer.Property.FillColor, QgsProperty.fromField("colour")
    )
    return symbol


def classify(layer, field, cuts, colours, *, area=False, when="TRUE"):
    styles = []
    for lo, hi, colour in zip([None, *cuts], [*cuts, None], colours, strict=True):
        expr = when
        if lo is not None:
            expr += f' AND "{field}" >= {lo}'
        if hi is not None:
            expr += f' AND "{field}" < {hi}'
        title = (
            f"Below {hi}"
            if lo is None
            else f"{lo} and above"
            if hi is None
            else f"{lo} to < {hi}"
        )
        symbol = fill(colour, "#fff9e9", 0.28) if area else dot(colour, 3.1)
        styles.append((symbol, expr, title, 0))
    rules(layer, styles)


def calendar(project):
    def date(year):
        return QDateTime.fromString(f"{year}-01-01T00:00:00", Qt.DateFormat.ISODate)

    settings = project.timeSettings()
    settings.setTemporalRange(QgsDateTimeRange(date(1981), date(2025), True, False))
    settings.setTimeStepUnit(Qgis.TemporalUnit.Months)
    settings.setTimeStep(1)
    settings.setFramesPerSecond(2)


def extent(x, y, w):
    return QgsRectangle(x - w / 2, y - w * 0.37, x + w / 2, y + w * 0.37)


def build(folder):
    stored = json.loads((folder / "atlas.json").read_text())
    if stored["source_sha256"] != fingerprint():
        raise ValueError("Maps tiles have changed. Rebuild the GeoPackage first.")
    if (folder / PROJECT).exists():
        raise FileExistsError(folder / PROJECT)
    bundle, atlas, _ = overview()
    project = QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor(OCEAN))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    project.setTitle("Solmara Maps")
    metadata = project.metadata()
    metadata.setAuthor("Solmara Atlas")
    metadata.setAbstract(
        "Start with the Solmara bookmark. Compare Maps and Register at Old Olive Road. Climate history uses monthly estimates from 1981 to 2024. Editions G2, P2, A4, H3 and C3."
    )
    project.setMetadata(metadata)
    calendar(project)
    root = project.layerTreeRoot()
    groups = {}

    def add(section, layer):
        if not layer.isValid() or layer.crs() != project.crs():
            raise ValueError("Cannot open " + layer.name())
        if section not in groups:
            group = root.addGroup(section)
            group.setExpanded(False)
            groups[section] = group
        project.addMapLayer(layer, False)
        groups[section].addLayer(layer).setExpanded(False)
        return layer

    def vector(
        section,
        table,
        title,
        symbol=None,
        *,
        near=0,
        far=0,
        subset=None,
        display="name",
    ):
        layer = add(
            section,
            QgsVectorLayer(f"{folder / 'Maps.gpkg'}|layername={table}", title, "ogr"),
        )
        layer.setReadOnly(True)
        if subset and not layer.setSubsetString(subset):
            raise ValueError(title)
        if display in layer.fields().names():
            layer.setDisplayExpression('"' + display + '"')
        if near or far:
            layer.setScaleBasedVisibility(True)
            if near:
                layer.setMinimumScale(near)
            if far:
                layer.setMaximumScale(far)
        if symbol is not None:
            layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        return layer

    def raster(section, key, title):
        return add(section, QgsRasterLayer(str(folder / (key + ".tif")), title, "gdal"))

    # Layer ordering is shared across themes, including at the street threshold.
    names = "Places"
    cities = vector(
        names,
        "settlements",
        "Towns and cities",
        dot("#195452", 1.8),
        subset="residents >= 10000",
        far=9000,
    )
    labels(cities, '"name"', size=10, priority=10)
    villages = vector(
        names,
        "settlements",
        "Villages and small towns",
        dot("#426964", 1.25),
        subset="residents < 10000",
        near=155000,
        far=9000,
    )
    labels(villages, '"name"', size=8, priority=5)
    vector(
        names, "settlements", "All settlements · population and access", dot(TEAL, 1.4)
    )
    peaks = vector(names, "summits", "Peaks", dot("#68553c", 2, "triangle"))
    labels(peaks, "to_string(\"elevation_m\") || ' m'", size=8)
    directory = "Services"
    site = vector(directory, "services", "Sites · service directory", display="name")
    classes = [
        (
            "Health",
            "#aa4743",
            "hospitals healthCentres nursingStations health-outreach",
        ),
        (
            "Public offices",
            "#714e8b",
            "civilOffices outreach civil-registration-outreach permit-office welfareOffices welfare-outreach idCentres id-outreach post-office",
        ),
        ("Cash points", "#06796c", "bankBranches moneyAgents atms"),
        (
            "Schools",
            "#2e6c97",
            "primarySchools secondarySchools primarySchools|secondarySchools technical-college university",
        ),
        ("Markets", "#c16a27", "markets"),
    ]
    styles = []
    for title, colour, keys in classes:
        values = ",".join("'" + k + "'" for k in keys.split())
        styles.append((dot(colour, 2.5), f"service IN ({values})", title, 0))
    rules(site, styles + [(dot("#59797a", 2), "ELSE", "Other sites", 0)])
    labels(site, "if(@map_scale < 16000 AND position <> 'centre', name, NULL)", size=8)
    hospitals = vector(
        directory,
        "services",
        "Hospitals",
        dot("#9c393f", 3.6, "square"),
        subset="service = 'hospitals'",
    )
    labels(hospitals, 'if(@map_scale < 70000, "name", NULL)', size=8)
    local_sites = vector(
        directory,
        "services",
        "Local landmarks",
        dot("#bc582d", 2.6),
        near=11000,
        subset="position <> 'centre' AND service IN ('markets','hospitals','healthCentres','civilOffices','ferry-terminal','primarySchools','secondarySchools')",
    )
    labels(local_sites, '"name"', size=9, priority=10)
    climate = "Climate · C3"
    climate_layers = []
    for title, field, cuts, colours in (
        ("Monthly rainfall · mm", "rain_mm", [20, 50, 100, 200, 350], RAIN),
        (
            "Temperature change · °C",
            "delta_temp_c",
            [-2, -0.5, -0.05, 0.05, 0.5, 2],
            HEAT,
        ),
    ):
        levels = []
        for table, near, far in (
            ("district_history", 0, 240000),
            ("commune_history", 240000, 65000),
            ("climate_history", 65000, 0),
        ):
            area = table != "climate_history"
            suffix = " · " + table.split("_")[0] + "s" if area else ""
            layer = vector(
                climate,
                table,
                title + suffix,
                near=near,
                far=far,
                display="name" if area else "place_name",
            )
            props = layer.temporalProperties()
            props.setMode(Qgis.VectorTemporalMode.FeatureDateTimeInstantFromField)
            props.setStartField("month_start")
            props.setIsActive(True)
            # Without a time window draw one month, never 528 superimposed maps.
            classify(
                layer,
                field,
                cuts,
                colours,
                area=area,
                when="(@map_start_time IS NOT NULL OR month_start = to_date('2024-01-01'))",
            )
            if area:
                labels(layer, 'concat("name",\' · \',round("' + field + '",1))', size=8)
                style = layer.labeling().settings()
                style.placement = Qgis.LabelPlacement.Horizontal
                layer.setLabeling(QgsVectorLayerSimpleLabeling(style))
            else:
                labels(
                    layer,
                    'concat("place_name",\' · \',round("' + field + '",1))',
                    size=9,
                )
            levels.append(layer)
        climate_layers.append(levels)
    annual = vector(
        climate,
        "climate_annual",
        "Annual rainfall · 2024 · mm",
        subset="year=2024",
        display="place_name",
    )
    classify(annual, "rain_mm", [1000, 1300, 1600, 2000, 2600], RAIN)
    normal = vector(
        climate,
        "climate_normals",
        "Annual rainfall · 1991–2020 · mm",
        subset="month=0",
        display="place_name",
    )
    classify(normal, "rain_mm", [1000, 1300, 1600, 2000, 2600], RAIN)
    future = vector(
        climate,
        "climate_projection",
        "Warming · SSP2-4.5 · 2040–2059 · °C",
        subset="scenario='ssp245_2040'",
        display="place_name",
    )
    classify(future, "delta_temp_c", [0.5, 1, 1.5, 2, 2.5, 3], HEAT)
    coast = vector(
        climate,
        "climate_coast",
        "Residents exposed · +1 m",
        subset="level_cm=100",
        display="place_name",
    )
    classify(
        coast,
        "residents",
        [1, 100, 500, 2000, 5000],
        ["#dce9df", "#f3da9e", "#ecae6d", "#dc724d", "#ac3e42", "#6b2543"],
    )
    storm_filter = "increase_pct=14 AND policy='combined'"
    storm = vector(
        climate,
        "climate_storm",
        "Hospital route · +14% rain",
        subset=storm_filter,
        display="place_name",
    )
    rules(
        storm,
        [
            (dot("#006965", 2.3), "minutes <= 60", "Within 60 minutes", 0),
            (dot("#dd9044", 2.5), "minutes > 60", "Over 60 minutes", 0),
            (dot("#972f4d", 3.1), "reachable = 0", "No route", 0),
        ],
    )
    crossings = vector(
        climate,
        "storm_crossings",
        "Paused crossings · +14% rain",
        dot("#412e58", 2.8, "cross"),
        subset=storm_filter + " AND paused=1",
        display="crossing_id",
    )

    street = "Street design · Maps"
    register = "Register · A4 and H3"
    ground = "Landscape"
    cart = "Roads and water"
    terrain = "Relief"
    layouts = []
    for name, group, title in (
        ("proposed", street, "Proposed"),
        ("registered", register, "Registered"),
    ):
        doors = vector(
            group,
            name + "_doors",
            title + " entrances",
            dot(TEAL, 1.3),
            near=2300,
            display="address",
        )
        labels(
            doors,
            "if(@map_scale < 1300,regexp_substr(\"address\",'^\\\\d+'),NULL)",
            size=7,
        )
        buildings = vector(
            group,
            name + "_buildings",
            title + " buildings",
            coloured("#937d66"),
            near=35000,
            display="address",
        )
        lanes = vector(
            group,
            "streets",
            title + " streets",
            near=52000,
            subset="layout = 'registered'" if name == "registered" else None,
        )
        rules(
            lanes,
            [
                (
                    road("#fffefa", 1.25),
                    "kind IN ('lane','road','link','jetty','infill')",
                    "Streets",
                    0,
                ),
                (line("#a88a67", 0.24, "dash"), "ELSE", "Footways", 0),
            ],
        )
        labels(
            lanes, 'if(@map_scale < 6500, "name", NULL)', size=8, priority=5, along=True
        )
        style = lanes.labeling().settings()
        style.dist = 0
        spacing = style.thinningSettings()
        spacing.setAllowDuplicateRemoval(True)
        spacing.setMinimumDistanceToDuplicate(65)
        spacing.setMinimumDistanceToDuplicateUnit(Qgis.RenderUnit.Millimeters)
        style.setThinningSettings(spacing)
        line_settings = style.lineSettings()
        line_settings.setMergeLines(True)
        style.setLineSettings(line_settings)
        lanes.setLabeling(QgsVectorLayerSimpleLabeling(style))
        layouts.append([doors, buildings, lanes])
    trees = vector(street, "trees", "Street trees", near=9000)
    tree = dot("#64975f", 3)
    tree.setSizeUnit(Qgis.RenderUnit.MapUnits)
    tree.setDataDefinedSize(QgsProperty.fromExpression('2*"radius_m"'))
    tree.symbolLayer(0).setStrokeStyle(Qt.PenStyle.NoPen)
    tree.setOpacity(0.8)
    trees.setRenderer(QgsSingleSymbolRenderer(tree))
    parks = vector(street, "parks", "Parks", fill("#add197"), near=45000)
    gardens = vector(street, "gardens", "Gardens", fill("#c1d99b"), near=11000)
    plots = []
    for table, title, symbol in (
        ("field_channels", "Irrigation channels", line("#488d9f", 0.5)),
        ("field_ponds", "Farm ponds", fill("#7ab9c6")),
        ("field_edges", "Terrace walls and channels", line("#948761", 0.25)),
        ("field_beds", "Terraces and irrigated fields", coloured("#f4e3be")),
        ("farm_plots", "Farm plots · Marindi", coloured("#fffcda")),
        ("meadows", "Field patterns", coloured("#fff4d8")),
    ):
        plots.append(
            vector(
                ground,
                table,
                title,
                symbol,
                near=110000 if table in ("farm_plots", "meadows") else 18000,
            )
        )
    canopy_symbol = dot("#438755", 22)
    canopy_symbol.setSizeUnit(Qgis.RenderUnit.MapUnits)
    canopy_symbol.symbolLayer(0).setStrokeStyle(Qt.PenStyle.NoPen)
    canopy_symbol.setOpacity(0.22)
    wood = vector(ground, "canopy", "Forest canopy", canopy_symbol, near=80000)
    roads = vector(cart, "roads", "Regional roads and ferries")
    rules(
        roads,
        [
            (
                road("#ffcd81", 0.65),
                "type IN ('main road','causeway')",
                "Main roads",
                0,
            ),
            (line("#4694ad", 0.48, "dash"), "type='ferry'", "Ferries", 0),
            (road("#fffdf1", 0.4), "type='local road'", "Local roads", 180000),
            (line("#996b42", 0.27, "dash"), "type='trail'", "Trails", 74000),
        ],
    )
    labels(roads, 'if(@map_scale < 45000,"name", NULL)', size=8, along=True)
    lakes = vector(cart, "lakes", "Lakes", fill("#98d3e2"))
    rivers = vector(cart, "rivers", "Rivers and streams")
    rules(
        rivers,
        [
            (line("#5baec2", 0.41), "area >= 70", "Rivers", 0),
            (line("#61b1c4", 0.22), "area < 70", "Streams", 180000),
        ],
    )
    labels(
        rivers,
        'if(@map_scale < 65000, "name",NULL)',
        colour="#277587",
        size=8,
        priority=3,
        along=True,
    )
    analysis = "Population and hospital access · P2"
    regions = []
    for title, field, breaks, colours in (
        ("Age 65+ · %", "older_pct", [5.5, 6, 6.5, 7, 7.5], AGE),
        ("Hospital in 60 min · dry · %", "dry_pct", [10, 30, 50, 70, 90], ACCESS),
        ("Hospital in 60 min · rain · %", "rain_pct", [10, 30, 50, 70, 90], ACCESS),
        ("Rain and 15 min delay · %", "delay_pct", [10, 30, 50, 70, 90], ACCESS),
    ):
        levels = []
        for table, near, far in (
            ("districts", 0, 240000),
            ("communes", 240000, 65000),
            ("settlements", 65000, 0),
        ):
            layer = vector(analysis, table, title + " · " + table, near=near, far=far)
            classify(layer, field, breaks, colours, area=table != "settlements")
            levels.append(layer)
        regions.append(levels)
    boundaries = vector(cart, "boundaries", "Administrative boundaries")
    rules(
        boundaries,
        [
            (line("#8d8077", 0.3, "dash"), "level<=2", "Districts and provinces", 0),
            (line("#aaa08d", 0.2, "dot"), "level=3", "Communes", 180000),
        ],
    )
    contours = vector(
        terrain, "contours", "Contours · m", line("#ab9164", 0.14), near=220000
    )
    labels(contours, 'to_string("height")', colour="#765f48", size=7, along=True)
    ocean = vector(terrain, "islands", "Coastline")
    ocean.setRenderer(
        QgsInvertedPolygonRenderer(
            QgsSingleSymbolRenderer(fill(OCEAN, "#669a94", 0.23))
        )
    )
    connection = raster(climate, "Coast", "First coastal connection · cm")
    palette(
        connection,
        [
            (i + 1, c, str(v))
            for i, (v, c) in enumerate(
                zip(
                    [25, 50, 100, 200, 300],
                    ["#76274f", "#a53c55", "#dc7552", "#eda966", "#ffe9a7"],
                    strict=True,
                )
            )
        ],
    )
    runoff = raster(climate, "Runoff", "Runoff · 130 mm storm · mm")
    ramp(
        runoff,
        [
            (0, "#ffecbc"),
            (45, "#c3dbc0"),
            (65, "#64b7b2"),
            (90, "#287699"),
            (130, "#263253"),
        ],
    )
    coverage = raster(terrain, "Land cover", "Land cover")
    palette(
        coverage,
        [
            (1, "#b0d9e5", "Lake"),
            (2, "#eee0cf", "Settlement"),
            (3, "#efe2ac", "Cropland"),
            (4, "#c3da99", "Open vegetation"),
            (5, "#73a870", "Woodland"),
            (6, "#ad9989", "Rock"),
        ],
    )
    shade = raster(terrain, "Elevation", "Hillshade")
    shader = QgsHillshadeRenderer(shade.dataProvider(), 1, 315, 42)
    shader.setOpacity(0.25)
    shade.setRenderer(shader)
    elevation = raster(terrain, "Elevation", "Elevation · m")
    ramp(
        elevation,
        [
            (0, "#fff9d9"),
            (90, "#e1f1b9"),
            (350, "#acd699"),
            (720, "#6eaa70"),
            (1100, "#568d61"),
            (1570, "#95a88a"),
            (1950, "#bfad8e"),
            (2450, "#fff2d5"),
        ],
    )
    land = vector(terrain, "islands", "Land", fill("#f6f1df"))
    for image in (shade, elevation):
        image.resampleFilter().setZoomedInResampler(QgsBilinearRasterResampler())
    context = [cities, villages, land, ocean, lakes, rivers]
    physical = context + [shade, elevation, roads]
    landscape = physical + plots + [wood]
    maps = landscape + layouts[0] + [parks, gardens, trees, local_sites]
    simple = context + [boundaries]
    themes = [
        ("01 · Maps", maps),
        ("02 · Register", physical + layouts[1] + [local_sites]),
        ("03 · Terrain", physical + [boundaries, peaks, contours]),
        ("04 · Age 65+", context + regions[0]),
        ("05 · Hospital access in rain", context + regions[2] + [hospitals]),
        ("06 · Hospital access in dry weather", context + regions[1] + [hospitals]),
        ("07 · Services", landscape + layouts[1] + [site]),
        (
            "08 · Rainfall history",
            [land, ocean, lakes, shade, elevation] + layouts[1] + climate_layers[0],
        ),
        (
            "09 · Temperature history",
            [land, ocean, lakes, shade, elevation] + layouts[1] + climate_layers[1],
        ),
        ("10 · Climate normals", simple + [normal]),
        ("11 · Projected warming", simple + [future]),
        ("12 · Coastal exposure", simple + [connection, coast]),
        ("13 · Cyclone access", simple + [crossings, storm, hospitals]),
        ("14 · Runoff", context + [runoff]),
        ("15 · Land cover", context + [coverage]),
        ("16 · Annual rainfall", simple + [annual]),
        ("17 · Hospital access with delay", context + regions[3] + [hospitals]),
    ]
    model = QgsLayerTreeModel(root)
    for name, layers in reversed(themes):
        ids = {v.id() for v in layers}
        for node in root.findLayers():
            node.setItemVisibilityChecked(node.layerId() in ids)
        project.mapThemeCollection().insert(
            name, QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        )
    bounds = ocean.extent()
    bounds.scale(1.08)
    bookmark(project, "Solmara", bounds)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(bounds, project.crs())
    )
    for name, x, y, width in (
        ("Navaro · Old Olive Road", 408251, 8881754, 550),
        ("Navaro · Port centre", 407796, 8881308, 3100),
        ("Orvan · Terraces", 384350, 8835570, 760),
        ("Pyr Island", 402330, 8802045, 9300),
        ("Fenyr", 358242, 8880755, 1250),
    ):
        bookmark(project, name, extent(x, y, width))
    by_id = {p["id"]: p["name"] for p in atlas["places"]}
    for village in bundle["villages"].values():
        for stop in village.get("stops", []):
            bookmark(
                project,
                by_id[village["id"]] + " · " + stop["title"],
                extent(*stop["xy"], stop["span"] * 2.5),
            )
    if not project.write(str(folder / PROJECT)):
        raise ValueError(project.error())
    project.clear()


def save(folder):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        app = application(work / "profile")
        try:
            build(folder)
            portable_copy(folder / PROJECT, work / "portable.qgz")
            (folder / PROJECT).write_bytes((work / "portable.qgz").read_bytes())
        finally:
            QgsProject.instance().clear()
            app.exitQgis()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    gdal.UseExceptions()
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    save(parser.parse_args().folder.resolve())
