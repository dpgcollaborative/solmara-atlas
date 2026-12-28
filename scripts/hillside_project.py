"""Add the S1 split levels to an unsealed copy of the field project."""

import argparse
import os
from pathlib import Path
import shutil
import tempfile

from osgeo import gdal
from qgis.PyQt.QtCore import Qt
from qgis.core import (
    Qgis,
    QgsHashedLineSymbolLayer,
    QgsMapThemeCollection,
    QgsProject,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)

from address_project import fill
from field_project import A3, INK, JOINS, MARKS, NET, PAD, PROJECT
from study_project import application
from terrain_project import bookmark, labels, line, portable_copy

THEME = "02 · Alvindi · 24 steps"
ONVERA = "02 · Onvera · Split levels"


def stair_symbol():
    """Follow actual tread vertices in metres, including the longer landing."""

    def stroke(colour, width):
        symbol = line(colour, width)
        symbol.setOutputUnit(Qgis.RenderUnit.MapUnits)
        symbol.symbolLayer(0).setPenCapStyle(Qt.PenCapStyle.FlatCap)
        return symbol

    symbol = stroke("#fff9eb", 1)
    symbol.appendSymbolLayer(stroke(INK, 0.84).takeSymbolLayer(0))
    treads = QgsHashedLineSymbolLayer()
    treads.setPlacements(Qgis.MarkerLinePlacement.InnerVertices)
    treads.setHashLengthUnit(Qgis.RenderUnit.MapUnits)
    treads.setHashLength(0.65)
    treads.setSubSymbol(stroke("#fff9eb", 0.07))
    symbol.appendSymbolLayer(treads)
    return symbol


def add_levels(stage):
    project = QgsProject.instance()
    if not project.read(str(stage / PROJECT)):
        raise ValueError(project.error())
    group = project.layerTreeRoot().findGroup(THEME)
    themes = project.mapThemeCollection()
    if (
        not group
        or THEME not in themes.mapThemes()
        or project.mapLayersByName("Split platforms")
    ):
        raise ValueError("Expected the original Field.qgz hillside theme")
    state = themes.mapThemeState(THEME)
    # Keep doors, gates and the public approach above the internal detail.
    index = next(
        i for i, node in enumerate(group.children()) if node.name() == "Retaining walls"
    )

    def add(table, name, symbol, count, subset=""):
        layer = QgsVectorLayer(f"{stage / PAD}|layername={table}", name, "ogr")
        if (
            not layer.isValid()
            or (subset and not layer.setSubsetString(subset))
            or layer.featureCount() != count
        ):
            raise ValueError(f"Expected {count} S1 features in {table}")
        layer.setReadOnly(True)
        layer.setDisplayExpression("building_id")
        layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        layer.setScaleBasedVisibility(True)
        layer.setMinimumScale(1500)
        project.addMapLayer(layer, False)
        node = group.insertLayer(index, layer)
        node.setExpanded(False)
        node.setItemVisibilityChecked(False)
        record = QgsMapThemeCollection.MapThemeLayerRecord(layer)
        record.isVisible = True
        state.addLayerRecord(record)
        return layer

    # Leave cut and fill colours visible on both sides of the break.
    platforms = add(
        "platforms",
        "Split platforms",
        fill("0,0,0,0", INK, 0.25),
        26,
        "building_id IN (SELECT building_id FROM breaks)",
    )
    labels(platforms, "concat(title(role),' · ',round(level_m,2),' m')", INK, 9, 6)
    settings = platforms.labeling().settings()
    settings.placement = Qgis.LabelPlacement.Horizontal
    platforms.labeling().setSettings(settings)
    seam = line("#fff9eb", 1.1)
    seam.appendSymbolLayer(line(INK, 0.52, "dash").takeSymbolLayer(0))
    add("breaks", "Level breaks", seam, 13)
    stairs = add("connections", "Internal stairs", stair_symbol(), 13)
    labels(stairs, "concat(risers,' internal risers')", INK, 9, 8, along=True)
    settings = stairs.labeling().settings()
    settings.distUnits = Qgis.RenderUnit.MapUnits
    settings.dist = 0.9
    stairs.labeling().setSettings(settings)
    themes.update(THEME, state)

    pads = project.mapLayersByName("Proposed pads")[0]
    bounds = (
        next(pads.getFeatures("building_id='B-0115-103252'")).geometry().boundingBox()
    )
    bounds.grow(6)
    bookmark(project, ONVERA, bounds)
    if not project.write():
        raise ValueError(project.error())


def main(source):
    if (source / "SHA256SUMS").exists() or (source / PROJECT).is_symlink():
        raise ValueError("Use an unsealed staging copy of Field.qgz")
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
        stage = Path(directory) / "field"
        for path in (PROJECT, A3, NET, PAD, MARKS, JOINS):
            (stage / path).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(source / path, stage / path)
        app = application(Path(directory) / "profile")
        try:
            add_levels(stage)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        # Replace the staging entry atomically, even when it started as a hard link.
        with tempfile.TemporaryDirectory(dir=source) as output:
            result = Path(output) / PROJECT
            portable_copy(stage / PROJECT, result)
            result.replace(source / PROJECT)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    main(cli.parse_args().field.resolve())
