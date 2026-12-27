"""Reopen the chart after relocation and render its five project bookmarks."""

import argparse
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

from qgis.core import (
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsMapRendererSequentialJob,
    QgsMapSettings,
    QgsProject,
    QgsRectangle,
    QgsSettings,
)
from qgis.PyQt.QtCore import QSettings, QSize

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from map_project import application  # noqa: E402

LAYERS = [
    "places",
    "crossings",
    "roads",
    "boundaries",
    "lakes",
    "islands",
    "rivers",
    "contours",
]
VIEWS = {
    "Archipelago": "Navaro",
    "Pyr": "Pyr Village",
    "Nor": "Nor Village",
    "Marindi": "Marindi",
    "Highlands": "Orvan",
}


def check_styles(layer):
    root = layer.renderer().rootRule()
    if not root:
        return
    context = QgsExpressionContext()
    context.setFields(layer.fields())
    filters = [QgsExpression(rule.filterExpression()) for rule in root.children()]
    for expr in filters:
        assert expr.prepare(context), expr.expression()
    for feature in layer.getFeatures():
        context.setFeature(feature)
        matches = sum(expr.evaluate(context) == 1 for expr in filters)
        assert matches == 1, (layer.name(), feature.id(), matches)


def render(project, layers, extent):
    settings = QgsMapSettings()
    settings.setDestinationCrs(project.crs())
    settings.setTransformContext(project.transformContext())
    settings.setBackgroundColor(project.backgroundColor())
    settings.setLayers(layers)
    settings.setExtent(QgsRectangle(extent))
    settings.setOutputSize(QSize(1440, 1200))
    settings.setOutputDpi(110)
    context = QgsExpressionContext()
    context.appendScope(QgsExpressionContextUtils.projectScope(project))
    context.appendScope(QgsExpressionContextUtils.mapSettingsScope(settings))
    settings.setExpressionContext(context)
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    assert not job.errors(), [e.message for e in job.errors()]
    image = job.renderedImage()
    assert not image.isNull()
    labels = job.takeLabelingResults()
    return image, {label.labelText for label in labels.allLabels()}, settings


def check_outlet(rivers, image, settings, reach, water):
    # The 400 m model step can finish well inside a lake or out at sea.
    # Inspect the actual drawing just before that stored receiving cell.
    (feature,) = rivers.getFeatures(f"id='{reach}'")
    line = feature.geometry()
    pos = line.interpolate(line.length() - 100).asPoint()
    px = settings.mapToPixel().transform(pos)
    assert image.pixelColor(round(px.x()), round(px.y())) == water, reach


def verify(folder, views):
    file = folder / "Chart.qgz"
    with ZipFile(file) as archive:
        xml = archive.read(next(n for n in archive.namelist() if n.endswith(".qgs")))
        root = ElementTree.fromstring(xml)
        assert not {"saveUser", "saveUserFull"} & root.attrib.keys()
        assert b"/Users/" not in xml and b"/Volumes/" not in xml
        assert {
            n.text for n in root.findall("./projectlayers/maplayer/datasource")
        } == {f"./chart.gpkg|layername={key}" for key in LAYERS}
    project = QgsProject.instance()
    assert project.read(str(file)), project.error()
    assert project.crs().authid() == "EPSG:32744"
    nodes = project.layerTreeRoot().findLayers()
    assert [node.name() for node in nodes] == LAYERS
    for node in nodes:
        layer = node.layer()
        assert layer.isValid() and layer.featureCount() > 0
        assert layer.crs() == project.crs()
        assert Path(layer.source().split("|")[0]).resolve() == folder / "chart.gpkg"
        assert node.isVisible() == (node.name() != "boundaries")
        if layer.renderer().type() == "RuleRenderer":
            check_styles(layer)
    layers = [node.layer() for node in nodes if node.isVisible()]
    places, crossings, roads, lakes, islands, rivers, contours = layers
    assert places.featureCount() == 415
    assert islands.featureCount() == 3 and lakes.featureCount() == 2
    assert crossings.isInScaleRange(25000) and not crossings.isInScaleRange(450000)
    assert all(layer.labelsEnabled() for layer in (places, rivers, contours))
    extents = {b.name(): b.extent() for b in project.bookmarkManager().bookmarks()}
    assert extents.keys() == VIEWS.keys()
    assert extents["Archipelago"].contains(islands.extent())
    if views:
        views.mkdir(parents=True, exist_ok=True)
    images = []
    for key, target in VIEWS.items():
        bounds = extents[key]
        image, labels, settings = render(project, layers, bounds)
        if views:
            assert image.save(str(views / (key.lower() + ".png")))
        assert target in labels, (key, labels)
        assert not any(text.startswith(("LC-", "ST-")) for text in labels), labels
        assert image not in images, key
        images.append(image)
        if key == "Marindi":
            assert {"Lake Indara", "Marindi River", "Island Road"} <= labels, labels
            lake = lakes.renderer().symbol().color()
            check_outlet(rivers, image, settings, "WR-58916-58546", lake)
        if key == "Highlands":
            sea = islands.renderer().embeddedRenderer().symbol().color()
            check_outlet(rivers, image, settings, "WR-77549-77550", sea)
            assert any(text.endswith(" m") for text in labels), labels
            context, _, _ = render(
                project, [g for g in layers if g != contours], bounds
            )
            changed = sum(
                image.pixel(x, y) != context.pixel(x, y)
                for x in range(0, image.width(), 4)
                for y in range(0, image.height(), 4)
            )
            assert changed > 500, changed
    print("8 relative layers and 5 distinct labelled views after relocation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--views", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        profile = Path(work).resolve() / "profile"
        moved = profile.parent / "Chart moved"
        moved.mkdir()
        for name in ("chart.gpkg", "Chart.qgz"):
            shutil.copyfile(args.folder / name, moved / name)
        with application(profile) as app:
            assert QSettings.defaultFormat() == QSettings.Format.IniFormat
            assert Path(app.qgisSettingsDirPath()).resolve().is_relative_to(profile)
            assert Path(QgsSettings().fileName()).resolve().is_relative_to(profile)
            verify(moved, args.views)
