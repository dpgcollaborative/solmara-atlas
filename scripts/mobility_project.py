"""Portable QGIS project for six G2 walking scenarios. Run with a package folder."""

import argparse
import os
from pathlib import Path
import shutil
import tempfile

from osgeo import gdal
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QPainter
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsHillshadeRenderer,
    QgsLayerTreeModel,
    QgsMapThemeCollection,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)

from address_project import fill
from study_project import application, ramp
from terrain_project import bookmark, dot, labels, line, portable_copy, rules

PROJECT = "Mobility.qgz"
PHASES = {1: "01 · Baseline", 2: "02 · Proposed"}
# The subject is the intervention. A service may be outside the local DEM.
SITES = {
    "ST-0904": ("Orvan", "Garden steps", 13),
    "LC-040305-05": ("Tamva", "Trail slide", 46),
    "ST-0905": ("Arnyr", "Visiting clinic", 48),
    "ST-0739": ("Pyr Village", "Jetty", 38),
    "ST-0516": ("Marindi", "South market door", 70),
    "ST-0649": ("Navaro", "Welfare office", 68),
}
INK, TEAL, RUST, CREAM = "#193845", "#08705f", "#a33119", "#fff9e9"


def casing(colour, width, border=CREAM, style="solid"):
    symbol = line(border, width + 0.65)
    symbol.appendSymbolLayer(line(colour, width, style).takeSymbolLayer(0))
    return symbol


def scaled(colour, width):
    symbol = line(colour, width)
    symbol.setOutputUnit(Qgis.RenderUnit.MapUnits)
    symbol.symbolLayer(0).setPenCapStyle(Qt.PenCapStyle.FlatCap)
    return symbol


def routes(layer):
    # Each edge belongs to one legend class. Hazards on the renewed deck
    # remain visible even after selecting the proposed works.
    rules(
        layer,
        [
            (
                casing("#94deeb", 1.25, TEAL, "dash"),
                "phase=2 AND barrier=1",
                "Renewed jetty · flood exposure remains",
                0,
            ),
            (
                casing(TEAL, 1.3),
                "phase=2 AND barrier=0 AND kind!='landing'",
                "Proposed work",
                0,
            ),
            (casing("#469e84", 1.25), "phase=2 AND kind='landing'", "Level turn", 0),
            (
                casing("#215699", 1.05, CREAM, "dash"),
                "phase!=2 AND barrier=1",
                "Flood exposure",
                0,
            ),
            (
                casing("#9c331d", 1.35, CREAM, "dash"),
                "barrier=2",
                "Landslide exposure",
                0,
            ),
            (casing(RUST, 1.28), "kind='threshold'", "Raised threshold", 0),
            (scaled("#e4a241", 1.14), "kind='stairs'", "Stair flight", 0),
            (
                line("#955580", 0.52, "dot"),
                "kind='gate' AND steps<0",
                "Gate · steps unknown",
                3500,
            ),
            (
                line("#5b746b", 0.45, "dash"),
                "kind='gate' AND steps>=0",
                "Door to gate",
                3500,
            ),
            (line("#8b9082", 0.33), "kind='approach'", "Shared approach", 6000),
            (
                casing("#687d86", 0.75),
                "kind IN ('main road','local road','bridge')",
                "Regional road or bridge",
                0,
            ),
            (
                casing("#38586a", 0.64),
                "kind IN ('trail','path','lane','link')",
                "Lanes and paths",
                0,
            ),
        ],
    )
    labels(
        layer,
        """CASE
        WHEN kind='stairs' THEN concat(steps,' risers · ',round(abs(to_m-from_m),2),' m')
        WHEN kind='ramp' THEN concat('Ramp · ',round(abs(grade_pct),1),'%')
        WHEN kind='landing' AND length_m>3 THEN 'Level turn'
        WHEN kind='jetty' THEN concat('Deck ',width_m,' m wide · flood exposure')
        WHEN kind='slide' THEN 'Slide'
        WHEN kind='retained' THEN 'Retained path'
        END""",
        INK,
        10,
        9,
        along=True,
    )
    style = layer.labeling().settings()
    style.placement = Qgis.LabelPlacement.Line
    style.mergeLines = True
    style.distUnits = Qgis.RenderUnit.MapUnits
    style.dist = 0.90
    layer.labeling().setSettings(style)


def entrance_labels(layer, colour):
    # A two-metre threshold is too short to carry the explanation. Position
    # it beside the public end of the link instead of obscuring the door.
    labels(
        layer,
        """CASE
        WHEN kind='entry' THEN concat('Entry · ',width_m,' m wide')
        WHEN kind='threshold' THEN concat(round(abs(to_m-from_m)*1000),' mm lip · ',width_m,' m wide')
        WHEN kind='pinch' THEN concat(width_m,' m wide · flood exposure')
        END""",
        colour,
        10,
        9,
    )
    style = layer.labeling().settings()
    style.geometryGeneratorEnabled = True
    style.geometryGeneratorType = Qgis.GeometryType.Point
    style.geometryGenerator = "end_point($geometry)"
    style.dist = 4
    layer.labeling().setSettings(style)


def relief(group, add, folder, key, name):
    path = str(folder / "terrain" / f"{key}.tif")
    shade = add(group, QgsRasterLayer(path, name + " · shade", "gdal"))
    light = QgsHillshadeRenderer(shade.dataProvider(), 1, 315, 42)
    light.setZFactor(3)
    light.setOpacity(0.32)
    shade.setRenderer(light)
    shade.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    tint = add(group, QgsRasterLayer(path, name + " · elevation in metres", "gdal"))
    with gdal.ExceptionMgr(), gdal.Open(path) as src:
        lo, hi = src.GetRasterBand(1).ComputeRasterMinMax(False)
    ramp(tint, [(lo, "#cadfd5"), ((lo + hi) / 2, "#f4eed6"), (hi, "#d4ba91")])
    for layer in (shade, tint):
        layer.setResamplingStage(Qgis.RasterResamplingStage.Provider)
        layer.dataProvider().setZoomedInResamplingMethod(
            Qgis.RasterResamplingMethod.Cubic
        )
        layer.dataProvider().enableProviderResampling(True)


def build(folder):
    project = QgsProject.instance()
    project.setTitle("Solmara · Walking to services")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    project.setBackgroundColor(QColor("#e0ebee"))
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        "Fictional G2 access studies. Select a project bookmark and compare Baseline with Proposed in Map Themes. Both include unchanged links. Grades follow link direction. A numbered stair rises towards the upper landing. Relief shows local 2 m simulations with separate elevation scales. Plain backgrounds have no local surface. Hazard colours show assumed exposure."
    )
    project.setMetadata(meta)
    root = project.layerTreeRoot()

    def add(group, layer):
        if not layer.isValid() or layer.crs() != project.crs():
            raise ValueError(f"Missing or misprojected layer {layer.name()}")
        project.addMapLayer(layer, False)
        group.addLayer(layer).setExpanded(False)
        return layer

    def vector(group, table, title, display, symbol=None, limit=0, subset=None):
        layer = add(
            group,
            QgsVectorLayer(
                f"{folder / 'mobility.gpkg'}|layername={table}", title, "ogr"
            ),
        )
        if subset and not layer.setSubsetString(subset):
            raise ValueError(f"Invalid phase {subset}")
        layer.setReadOnly(True)
        layer.setDisplayExpression(display)
        if symbol:
            layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        if limit:
            layer.setScaleBasedVisibility(True)
            layer.setMinimumScale(limit)
        return layer

    places = root.addGroup("Destinations and doorways")
    targets = vector(
        places, "destinations", "Destinations", "label", dot("#982d4c", 4.4, "diamond")
    )
    labels(targets, "label", INK, 11, 10)
    doors = vector(
        places, "doors", "Doors", "concat(id,' · ',label)", dot(INK, 2.1), 4500
    )
    labels(doors, "CASE WHEN @map_scale < 700 THEN label END", INK, 8, 2)
    detail = root.addGroup("Stair detail · metres")
    vector(
        detail,
        "step_edges",
        "Riser edges",
        "concat('Step ',step_no,' · ',round(top_m,2),' m')",
        scaled("#533615", 0.055),
        700,
    )
    pads = vector(
        detail,
        "landings",
        "Landings",
        "concat(side,' · ',round(elevation_m,2),' m')",
        fill("#fff4d2", "#855223", 0.34),
        700,
    )
    labels(pads, "concat(round(elevation_m,2),' m')", INK, 9, 7)
    settings = pads.labeling().settings()
    settings.placement = Qgis.LabelPlacement.Horizontal
    pads.labeling().setSettings(settings)
    group = root.addGroup("Walking links · choose one phase")
    layers = {}
    for phase, title in PHASES.items():
        colour = TEAL if phase == 2 else RUST
        gates = vector(
            group,
            "links",
            title + " · entries",
            "source_id",
            line(colour, 0.5),
            3000,
            f"phase={phase} AND kind IN ('entry','pinch','threshold')",
        )
        entrance_labels(gates, colour)
        layer = vector(
            group,
            "links",
            title,
            "concat(kind,' · ',source_id,' · ',round(length_m,2),' m')",
            subset=f"phase IN (0,{phase})",
        )
        routes(layer)
        layers[phase] = (layer, gates)
    terrain = root.addGroup("Local terrain · 2 m simulation")
    terrain.setExpanded(False)
    for key, (name, subject, radius) in SITES.items():
        relief(terrain, add, folder, key, name)
        bounds = QgsRectangle()
        for feature in layers[2][0].getFeatures(f"place_id='{key}' AND phase=2"):
            bounds.combineExtentWith(feature.geometry().boundingBox())
        if bounds.isNull():
            raise ValueError(f"Missing proposed work at {name}")
        centre = bounds.center()
        view = QgsRectangle(
            centre.x() - radius,
            centre.y() - radius * 0.68,
            centre.x() + radius,
            centre.y() + radius * 0.68,
        )
        bookmark(project, f"{name} · {subject}", view)
        if key == "ST-0904":
            project.viewSettings().setDefaultViewExtent(
                QgsReferencedRectangle(view, project.crs())
            )
    model = QgsLayerTreeModel(root)
    for phase in (2, 1):
        for i, pair in layers.items():
            for layer in pair:
                root.findLayer(layer.id()).setItemVisibilityChecked(i == phase)
        project.mapThemeCollection().insert(
            PHASES[phase],
            QgsMapThemeCollection.createThemeFromCurrentState(root, model),
        )
    if not project.write(str(folder / PROJECT)):
        raise ValueError(project.error())


def main(source):
    if (source / PROJECT).exists() or (source / PROJECT).is_symlink():
        raise FileExistsError(source / PROJECT)
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
        folder = Path(directory) / "pilot"
        (folder / "terrain").mkdir(parents=True)
        for path in ["mobility.gpkg", *(f"terrain/{key}.tif" for key in SITES)]:
            shutil.copyfile(source / path, folder / path)
        app = application(Path(directory) / "profile")
        try:
            build(folder)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        portable_copy(folder / PROJECT, source / PROJECT)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    main(cli.parse_args().folder.resolve())
