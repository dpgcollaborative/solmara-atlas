"""Build the portable QGIS study maps beside the combined Solmara GeoPackage."""

import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile

from osgeo import gdal
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsColorRampShader,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFillSymbol,
    QgsHillshadeRenderer,
    QgsInvertedPolygonRenderer,
    QgsLayerTreeModel,
    QgsMapThemeCollection,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsReferencedRectangle,
    QgsSettings,
    QgsSingleBandPseudoColorRenderer,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QSettings
from qgis.PyQt.QtGui import QColor, QFont, QPainter

from terrain_project import bookmark, channel, dot, labels, line, portable_copy, rules

PROJECT = "Studies.qgz"
SEA = "#d5e7ea"
TEAL, AMBER, RUST, PLUM = "#00756f", "#e7a339", "#ba4935", "#59244b"
DEPTH = [
    (0, "#faf5df"),
    (0.005, "#cce6df"),
    (0.015, "#77c9c4"),
    (0.03, "#339fae"),
    (0.10, "#147fad"),
    (0.30, "#213468"),
]
EXCESS = [
    (0, "#fff5db"),
    (30, "#e5dca8"),
    (55, "#92cfbb"),
    (90, "#349fa2"),
    (140, "#275285"),
    (210, "#272959"),
]


def ramp(layer, stops):
    high = stops[-1][0]
    colours = QgsColorRampShader(0, high)
    colours.setColorRampItemList(
        [
            QgsColorRampShader.ColorRampItem(
                value, QColor(colour), str(value) + ("+" if value == high else "")
            )
            for value, colour in stops
        ]
    )
    shader = QgsRasterShader(0, high)
    shader.setRasterShaderFunction(colours)
    renderer = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader)
    renderer.setClassificationMin(0)
    renderer.setClassificationMax(high)
    layer.setRenderer(renderer)


def build(folder):
    project = QgsProject.instance()
    project.setTitle("Solmara · Simulated service and storm scenarios")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor(SEA))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        "Fictional scenarios, no field observations. Use Map Themes to switch study. "
        "For 30-minute surface water, zoom to the Marindi or Orvan project bookmark. "
        "Hospital capacity uses residential origins and excludes ferries. "
        "Suspended links compares mixed journeys from place centres."
    )
    project.setMetadata(meta)
    root = project.layerTreeRoot()

    def add(group, layer):
        if not layer.isValid():
            raise ValueError(f"Invalid source for {layer.name()}")
        project.addMapLayer(layer, False)
        node = group.addLayer(layer)
        node.setExpanded(layer.name() in {"Cyclone crossings", "Cyclone excess · mm"})
        return layer

    def vector(group, key, title, display, symbol=None, subset=None):
        source = f"{folder / 'solmara.gpkg'}|layername={key}"
        layer = add(group, QgsVectorLayer(source, title, "ogr"))
        if subset and not layer.setSubsetString(subset):
            raise ValueError(f"Cannot filter {title}")
        layer.setDisplayExpression(display)
        if symbol:
            layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        return layer

    def grid(group, path, title):
        return add(group, QgsRasterLayer(str(folder.parent / path), title, "gdal"))

    def centres(group, title, expression, classes):
        layer = vector(
            group, "current_places", title, "name || '  ·  ' || (" + expression + ")"
        )
        labels(
            layer,
            """CASE WHEN residents >= 20000 OR id IN ('ST-0904','ST-0739')
                     OR (@map_scale < 240000 AND id LIKE 'ST-%')
                     OR @map_scale < 100000 THEN name END""",
            size=8,
        )
        rules(
            layer,
            [
                (dot(colour, size, shape), condition, label, 0)
                for condition, colour, size, shape, label in classes
            ],
        )
        return layer

    runoff = root.addGroup("Storm · cyclone scenario")
    crossing = vector(
        runoff,
        "storm_crossings",
        "Cyclone crossings",
        "crossing_id || '  ·  stage ' || round(stage_m, 2) || ' m  ·  bank ' || round(bank_m, 2) || ' m'",
        subset="scenario = 'cyclone'",
    )
    rules(
        crossing,
        [
            (dot(colour, size, shape), f"flag = '{flag}'", label, 0)
            for flag, colour, size, shape, label in [
                ("all", PLUM, 3.2, "diamond", "All stages above bank"),
                ("central", RUST, 2.8, "square", "Central and upper above bank"),
                ("upper", AMBER, 2.3, "circle", "Only upper above bank"),
                ("none", "#597580", 1.65, "circle", "None above bank"),
            ]
        ],
    )
    rain = vector(
        runoff,
        "current_places",
        "Rain at place centres · mm",
        "name || '  ·  rain ' || rain_mm || ' mm  ·  excess ' || excess_mm || ' mm'",
    )
    rules(
        rain,
        [
            (
                dot("#224354", 1.8),
                "residents >= 20000 OR id IN ('ST-0904','ST-0739')",
                "Main labels",
                0,
            ),
            (
                dot("#224354", 1.3),
                "residents < 20000 AND id NOT IN ('ST-0904','ST-0739')",
                "Other places",
                120000,
            ),
        ],
    )
    labels(rain, "name || '  ·  rain ' || round(rain_mm) || ' mm'", size=8)

    water = root.addGroup("EPANET · peak day and grid outage")
    centres(
        water,
        "Pressure below 15 m",
        """CASE WHEN peak_low IS NULL THEN 'Outside the piped model'
           ELSE 'Daily minima  ·  peak ' || round(peak_m, 2) || ' m'
             || '  ·  outage ' || round(outage_m, 2) || ' m' END""",
        [
            ("peak_low=1 AND outage_low=1", PLUM, 3.2, "diamond", "Both runs"),
            ("peak_low=1 AND outage_low=0", RUST, 2.8, "circle", "Peak demand only"),
            ("peak_low=0 AND outage_low=1", AMBER, 2.8, "square", "Outage run only"),
            ("peak_low=0 AND outage_low=0", TEAL, 2.4, "circle", "Neither run"),
            ("peak_low IS NULL", "#a3a29b", 1.55, "circle", "Outside piped model"),
        ],
    )
    tanks = vector(
        water,
        "water_tanks",
        "Storage tanks",
        "id || '  ·  ' || site_type || '  ·  ' || round(capacity_m3, 1) || ' m³  ·  stand ' || round(stand_m, 1) || ' m'",
        dot("#214d76", 2.8, "triangle"),
    )
    tanks.setScaleBasedVisibility(True)
    tanks.setMinimumScale(270000)
    vector(
        water,
        "utility_links",
        "Water corridors",
        "id || '  ·  ' || round(length_m) || ' m'",
        line("#5198b9", 0.45),
        "water=1",
    )

    radio = root.addGroup("ITU-R P.1812 · baseline LTE")
    centres(
        radio,
        "LTE at place centres",
        """'Outdoor LTE  ·  ' || assessment
        || '  ·  100 m spacing ' || round(rsrp_100m_dbm, 1) || ' dBm'
        || '  ·  50 m spacing ' || round(rsrp_50m_dbm, 1) || ' dBm'""",
        [
            ("assessment='stronger'", TEAL, 2.8, "circle", "At least −105 dBm"),
            ("assessment='marginal'", AMBER, 2.6, "circle", "−115 to below −105 dBm"),
            ("assessment='below'", RUST, 2.2, "circle", "Below −115 dBm"),
            (
                "assessment='uncertain'",
                "#655288",
                2.9,
                "diamond",
                "Uncertain sampling or excluded path",
            ),
        ],
    )
    masts = vector(
        radio,
        "masts",
        "Mast service",
        "name || '  ·  ' || service || '  ·  ' || height_m || ' m'",
    )
    rules(
        masts,
        [
            (dot("#183c59", 3.5, "triangle"), "service <> 'voice-only'", "LTE site", 0),
            (
                dot("#837b70", 3.2, "triangle"),
                "service = 'voice-only'",
                "Voice only",
                0,
            ),
        ],
    )

    care = root.addGroup("AccessMod · rainy drive from homes")
    hospitals = vector(
        care,
        "care_sites",
        "Named hospitals",
        "name || '  ·  ' || served || ' of ' || capacity || ' resident equivalents'",
        dot("#233863", 4.3, "square"),
        "scenario='rainy_drive' AND layout='named'",
    )
    labels(hospitals, "CASE WHEN @map_scale < 200000 THEN name END", size=8)
    centres(
        care,
        "Residents served · %",
        """CASE WHEN capacity_pct IS NULL THEN 'No estimate'
           ELSE round(capacity_pct, 1) || '%  ·  ' || served || ' of ' || residents
           || ' served  ·  ' || unmet || ' within 60 min beyond capacity' END""",
        [
            ("capacity_pct >= 90", TEAL, 2.6, "circle", "90 to 100%"),
            (
                "capacity_pct >= 50 AND capacity_pct < 90",
                "#69ab91",
                2.5,
                "circle",
                "50 to under 90%",
            ),
            (
                "capacity_pct > 0 AND capacity_pct < 50",
                AMBER,
                2.5,
                "circle",
                "Over 0 to under 50%",
            ),
            ("capacity_pct=0", RUST, 2.25, "circle", "None served"),
            ("capacity_pct IS NULL", "#807673", 2.3, "diamond", "No estimate"),
        ],
    )
    links = root.addGroup("Mixed journeys · rainy season from centres")
    vector(
        links,
        "storm_crossings",
        "Inspection pauses",
        "crossing_id",
        dot("#172e48", 3.8, "square"),
        """scenario='cyclone' AND flag='all' AND crossing_id IN
              (SELECT crossing_id FROM storm_crossings WHERE scenario='drained' AND flag='all')""",
    )
    vector(
        links,
        "services",
        "Hospital destinations",
        "name",
        dot("#233863", 4.1, "triangle"),
        "kind IN ('district-hospital','referral-hospital')",
    )
    centres(
        links,
        "Hospital journeys · min",
        """coalesce(round(hospital_min, 2) || ' min', 'No route') || '  →  '
           || coalesce(round(stress_min, 2) || ' min', 'No route')""",
        [
            (
                "hospital_min IS NOT NULL AND stress_min IS NULL",
                PLUM,
                3.1,
                "diamond",
                "Route lost",
            ),
            ("stress_min > hospital_min", RUST, 2.7, "circle", "Longer journey"),
            ("stress_min = hospital_min", "#5a918b", 1.95, "circle", "No change"),
            ("hospital_min IS NULL", "#807673", 2.0, "square", "No initial route"),
        ],
    )
    vector(
        links,
        "net_edges",
        "Suspended ferries",
        "name",
        line(PLUM, 0.6, "dash"),
        "class='ferry'",
    )

    context = root.addGroup("Geography")
    roads = vector(context, "net_edges", "Land routes", 'coalesce(name, "class")')
    rules(
        roads,
        [
            (
                line("#946848", 0.34),
                "class IN ('main road', 'causeway')",
                "Main roads and causeways",
                0,
            ),
            (line("#a37c60", 0.21), "class='local road'", "Local roads", 0),
            (line("#936259", 0.21, "dash"), "class='trail'", "Paths", 0),
        ],
    )
    roads.setOpacity(0.7)
    streams = vector(
        context, "water_reaches", "Rivers", "coalesce(river_name, reach_id)"
    )
    rules(
        streams,
        [
            (
                channel("#164f76", 0.38),
                "kind='river' AND area_km2 >= 65",
                "Main channels",
                0,
            ),
            (
                channel("#276e90", 0.24),
                "kind='river' AND area_km2 < 65",
                "Tributaries",
                0,
            ),
        ],
    )
    labels(
        streams,
        "CASE WHEN @map_scale < 150000 THEN river_name END",
        "#205c7c",
        8,
        4,
        along=True,
    )
    vector(
        context,
        "lakes",
        "Lakes",
        "name",
        QgsFillSymbol.createSimple({"color": "#85c4d2", "outline_style": "no"}),
    )
    coast = vector(context, "islands", "Coastline", "name")
    sea = QgsFillSymbol.createSimple(
        {"color": SEA, "outline_color": "#739d9e", "outline_width": "0.21"}
    )
    coast.setRenderer(QgsInvertedPolygonRenderer(QgsSingleSymbolRenderer(sea)))
    transform = QgsCoordinateTransform(coast.crs(), project.crs(), project)
    bounds = transform.transformBoundingBox(coast.extent())
    bounds.scale(1.08)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(bounds, project.crs())
    )
    bookmark(project, "Archipelago", bounds)

    surface = root.addGroup("Surface water · severe pulse at 30 min")
    for site in ("Marindi", "Orvan"):
        layer = grid(
            surface,
            f"studies/runoff/{site.lower()}_severe_depth.tif",
            f"{site} · depth in m",
        )
        ramp(layer, DEPTH)
        bookmark(project, site, layer.extent())
    land = root.addGroup("Island relief")
    shade = grid(land, "national/elevation_100m.tif", "Hillshade")
    light = QgsHillshadeRenderer(shade.dataProvider(), 1, 315, 42)
    light.setZFactor(1.6 / 110000)
    light.setOpacity(0.45)
    shade.setRenderer(light)
    shade.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    # Interpolate elevations before shading to avoid a checkerboard of
    # artificial ridges at the edge of the finer surface water tiles.
    shade.setResamplingStage(Qgis.RasterResamplingStage.Provider)
    shade.dataProvider().setZoomedInResamplingMethod(Qgis.RasterResamplingMethod.Cubic)
    shade.dataProvider().setZoomedOutResamplingMethod(
        Qgis.RasterResamplingMethod.Average
    )
    excess = grid(land, "studies/runoff/cyclone_excess_mm.tif", "Cyclone excess · mm")
    ramp(excess, EXCESS)
    vector(
        land,
        "islands",
        "Land",
        "name",
        QgsFillSymbol.createSimple({"color": "#faf3dd", "outline_style": "no"}),
    )

    model = QgsLayerTreeModel(root)
    collection = project.mapThemeCollection()
    # Record the default national map last to preserve its initial visibility.
    for name, group, extra in [
        ("02 · 30-minute surface water", surface, [rain, crossing, roads, streams]),
        ("03 · EPANET water pressure", water, []),
        ("04 · ITU outdoor LTE", radio, []),
        ("05 · AccessMod and capacity", care, [roads]),
        ("06 · Suspended links", links, [roads]),
        ("01 · Cyclone runoff", runoff, [excess, streams]),
    ]:
        active = {n.layer() for n in group.findLayers()} | set(extra)
        for node in root.findLayers():
            node.setItemVisibilityChecked(
                node.layer() in active
                or node.name() in {"Hillshade", "Coastline", "Land", "Lakes"}
            )
        collection.insert(
            name, QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        )
    if not project.write(str(folder / PROJECT)):
        raise ValueError(project.error())


def application(profile):
    """Start this standalone QGIS command with a disposable profile."""
    profile = profile.resolve()
    profile.mkdir()
    os.environ["QGIS_CUSTOM_CONFIG_PATH"] = str(profile)
    if sys.platform == "darwin":
        # Qt reads macOS preferences before QGIS activates its profile.
        # Keep the stock style's Open Sans fallback in a temporary INI too.
        ini = QSettings.Format.IniFormat
        QSettings.setDefaultFormat(ini)
        QSettings.setPath(ini, QSettings.Scope.UserScope, str(profile))
        startup = QgsSettings()
        if not Path(startup.fileName()).resolve().is_relative_to(profile):
            raise RuntimeError("Cannot isolate QGIS startup settings")
        startup.setValue("fonts/fontFamilyReplacements", ["Open Sans:Arial"])
        startup.sync()
    app = QgsApplication([], False)
    app.setFont(QFont("Arial"))
    app.initQgis()
    return app


def main(folder):
    # Mirror the delivered paths in a disposable tree. Keep GDAL sidecars,
    # SQLite journals and QGIS backup files away from both source editions.
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work) / "current"
        for name in (
            "solmara.gpkg",
            "../national/elevation_100m.tif",
            "../studies/runoff/cyclone_excess_mm.tif",
            "../studies/runoff/marindi_severe_depth.tif",
            "../studies/runoff/orvan_severe_depth.tif",
        ):
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / name, stage / name)
        app = application(Path(work) / "profile")
        try:
            build(stage)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        portable_copy(stage / PROJECT, folder / PROJECT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    main(parser.parse_args().folder.resolve())
