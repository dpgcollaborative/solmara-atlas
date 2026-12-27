"""Reload a proposed national QGIS package, check its sources and render a PNG."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from osgeo import gdal
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QFont
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateTransform,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsLayoutExporter,
    QgsLayoutItemScaleBar,
    QgsMapRendererSequentialJob,
    QgsMapSettings,
    QgsProject,
)


def check(directory, preview):
    path = directory / "solmara-terrain.qgz"
    with ZipFile(path) as archive:
        (filename,) = [p for p in archive.namelist() if p.endswith(".qgs")]
        xml = archive.read(filename)
    project_xml = ElementTree.fromstring(xml)
    assert not {"saveUser", "saveUserFull"} & project_xml.attrib.keys()
    assert str(directory).encode() not in xml
    assert [a.text for a in project_xml.iter("author")] == ["Solmara Atlas"]
    assert all(
        node.attrib["source"].startswith("./")
        for node in project_xml.iter("layer-tree-layer")
    )
    assert all(
        node.text.startswith("./") and ".." not in node.text
        for node in project_xml.findall("./projectlayers/maplayer/datasource")
    )

    project = QgsProject.instance()
    assert project.read(str(path)), project.error()
    assert project.filePathStorage() == Qgis.FilePathType.Relative
    assert project.crs().authid() == "EPSG:32744"
    layers = list(project.mapLayers().values())
    sources = set()
    for layer in layers:
        assert layer.isValid(), layer.name()
        if layer.name() in {"Hillshade", "Elevation (m)"}:
            assert layer.resamplingStage() == Qgis.RasterResamplingStage.Provider
            assert (
                layer.dataProvider().zoomedInResamplingMethod()
                == Qgis.RasterResamplingMethod.Cubic
            )
        if layer.name() in {"Modelled coverage", "Original coverage"}:
            assert [c.label for c in layer.renderer().classes()] == [
                "Unknown",
                "No service",
                "Voice and SMS",
                "Patchy 4G",
                "Reliable 4G",
            ]
        source, _, table = layer.source().partition("|layername=")
        assert Path(source).parent == directory
        sources.add(table.split("|")[0] or Path(source).name)
    package = directory / "solmara.gpkg"
    with closing(sqlite3.connect(package.as_uri() + "?mode=ro", uri=True)) as db:
        expected = {r[0] for r in db.execute("SELECT table_name FROM gpkg_contents")}
    expected.update(p.name for p in directory.glob("*.tif"))
    assert sources == expected, sources ^ expected

    tree = project.layerTreeRoot()
    visible = [
        layer for layer in tree.layerOrder() if tree.findLayer(layer.id()).isVisible()
    ]
    assert {
        "Elevation (m)",
        "Hillshade",
        "Settlements",
        "Streams",
        "Lakes",
        "Roads, trails and ferries",
    } <= {layer.name() for layer in visible}
    assert not any(
        "mobile" in layer.source() or "adm" in layer.source().split("|")[-1]
        for layer in visible
    )
    views = {b.name(): b.extent() for b in project.bookmarkManager().bookmarks()}
    (places,) = project.mapLayersByName("Settlements")
    transform = QgsCoordinateTransform(places.crs(), project.crs(), project)
    anchors = {
        p["place_id"]: transform.transform(p.geometry().asPoint())
        for p in places.getFeatures()
    }
    for name, origin in [("Orvan highlands", "ST-0904"), ("Pyr crossing", "ST-0739")]:
        assert views[name].contains(anchors[origin])
        assert views[name].contains(anchors["ST-0271"]), name
    themes = project.mapThemeCollection()

    def theme(name):
        return {
            project.mapLayer(i).name() for i in themes.mapThemeVisibleLayerIds(name)
        }

    assert theme("Terrain") == {layer.name() for layer in visible}
    assert "Modelled coverage" in theme("Mobile · terrain")
    assert "Original coverage" not in theme("Mobile · terrain")
    assert "Original coverage" in theme("Mobile · original")
    assert "Modelled coverage" not in theme("Mobile · original")
    assert "Rainy vehicle closures" in theme("Rainy access")
    assert "Drainage nodes" in theme("Drainage")
    order = [layer.name() for layer in tree.layerOrder()]
    for below in ["Modelled coverage", "Original coverage", "Streams", "Land cover"]:
        assert order.index("Lakes") < order.index("Coastline") < order.index(below)
    (contours,) = project.mapLayersByName("Contours · 100 m")
    assert contours in visible and contours.hasScaleBasedVisibility()
    assert contours.isInScaleRange(80000) and not contours.isInScaleRange(420000)
    (crossings,) = project.mapLayersByName("Crossings")
    assert {c.value() for c in crossings.renderer().categories()} == {
        "bridge",
        "footbridge",
        "causeway",
    }
    (roads,) = project.mapLayersByName("Roads, trails and ferries")
    ferry = [
        e
        for e in roads.getFeatures()
        if e["kind"] == "ferry" and e["ferry_id"] == "FR-02"
    ]
    assert len(ferry) == 1
    assert views["Pyr crossing"].contains(
        transform.transformBoundingBox(ferry[0].geometry().boundingBox())
    )
    (streams,) = project.mapLayersByName("Streams")
    assert streams.labelsEnabled()
    assert "river_name" in streams.labeling().settings().fieldName
    (named,) = project.mapLayersByName("Named rivers")
    assert named.featureCount() == 99
    assert "Street crossings" in theme("Rainy access")
    for rule in streams.renderer().rootRule().children()[:2]:
        expression = rule.symbol().symbolLayer(0).geometryExpression()
        assert "smooth(" in expression and "@map_scale >" in expression
    for source, title in [
        ("services", "Service points"),
        ("farm_plots", "Farm plots"),
        ("landcover.tif", "Land cover"),
    ]:
        if source in sources:
            (layer,) = project.mapLayersByName(title)
            assert layer not in visible
            if source == "landcover.tif":
                assert len(layer.renderer().classes()) >= 3
            else:
                assert len(layer.renderer().categories()) >= 3
    (closures,) = project.mapLayersByName("Rainy vehicle closures")
    assert closures.featureCount() > 0
    assert all(f["dry_road"] and not f["rainy_road"] for f in closures.getFeatures())

    settings = QgsMapSettings()
    settings.setDestinationCrs(project.crs())
    settings.setTransformContext(project.transformContext())
    settings.setBackgroundColor(project.backgroundColor())
    settings.setLayers(visible)
    settings.setOutputSize(QSize(1920, 1740))
    settings.setOutputDpi(144)

    def render(extent, layers):
        settings.setExtent(extent)
        settings.setLayers(layers)
        context = QgsExpressionContext()
        context.appendScope(QgsExpressionContextUtils.mapSettingsScope(settings))
        settings.setExpressionContext(context)
        job = QgsMapRendererSequentialJob(settings)
        job.start()
        job.waitForFinished()
        assert not job.errors(), [e.message for e in job.errors()]
        assert not job.renderedImage().isNull()
        return {p.labelText for p in job.takeLabelingResults().allLabels()}

    labels = render(project.viewSettings().defaultViewExtent(), visible)
    assert {"Navaro", "Orvan", "Pyr Village"} <= labels, labels
    assert {"Orvan", "Carrowen Harbour"} <= render(views["Orvan highlands"], visible)
    assert {"Pyr Village", "Carrowen Harbour"} <= render(views["Pyr crossing"], visible)
    sheet = project.layoutManager().layoutByName("Solmara")
    assert sheet is not None, "Missing national print layout"
    assert sheet.referenceMap().followVisibilityPresetName() == "Terrain"
    assert any(
        isinstance(item, QgsLayoutItemScaleBar) and item.linkedMap()
        for item in sheet.items()
    )
    image = QgsLayoutExporter(sheet).renderPageToImage(0, settings.outputSize())
    assert not image.isNull()
    if preview.exists():
        raise FileExistsError(preview)
    assert image.save(str(preview), "PNG")
    print(f"Verified {len(layers)} layers, {len(labels)} labels and rendered {preview}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("preview", type=Path)
    args = parser.parse_args()
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    app = QgsApplication([], False)
    app.setFont(QFont("Arial"))
    app.initQgis()
    try:
        check(args.directory.resolve(), args.preview)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
