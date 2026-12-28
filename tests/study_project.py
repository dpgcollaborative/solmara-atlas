"""Reopen the offline studies in a different folder and draw every theme."""

import argparse
from pathlib import Path
import shutil
import sys
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile

from osgeo import gdal
from qgis.core import (
    QgsExpression,
    QgsExpressionContext,
    QgsMapRendererSequentialJob,
    QgsMapSettings,
    QgsProject,
    QgsRectangle,
    QgsSettings,
)
from qgis.PyQt.QtCore import QSize

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from study_project import application  # noqa: E402

FILES = (
    "current/Studies.qgz",
    "current/solmara.gpkg",
    "national/elevation_100m.tif",
    "studies/runoff/cyclone_excess_mm.tif",
    "studies/runoff/marindi_severe_depth.tif",
    "studies/runoff/orvan_severe_depth.tif",
)
MAPS = [
    ("01 · Cyclone runoff", "Archipelago", "Cyclone excess · mm", "runoff"),
    ("02 · 30-minute surface water", "Marindi", "Marindi · depth in m", "marindi"),
    ("02 · 30-minute surface water", "Orvan", "Orvan · depth in m", "orvan"),
    ("03 · EPANET water pressure", "Archipelago", "Pressure below 15 m", "water"),
    ("04 · ITU outdoor LTE", "Archipelago", "LTE at place centres", "radio"),
    ("05 · AccessMod and capacity", "Archipelago", "Residents served · %", "care"),
    ("06 · Suspended links", "Archipelago", "Hospital journeys · min", "journeys"),
]


def check_depth(layer):
    # Distinguish shallow water near the mean depth of the 30-minute pulse.
    stops = layer.renderer().shader().rasterShaderFunction().colorRampItemList()
    assert [stop.value for stop in stops] == [0, 0.005, 0.015, 0.03, 0.10, 0.30]
    assert len({stop.color.name() for stop in stops}) == len(stops)


def check_points(layer):
    # NULL values have distinct meanings in each study. Every centre should
    # match one legend symbol, including an unpiped place or a missing route.
    context = QgsExpressionContext()
    context.setFields(layer.fields())
    title = QgsExpression(layer.displayExpression())
    rules = [
        QgsExpression(rule.filterExpression())
        for rule in layer.renderer().rootRule().children()
    ]
    for expr in [title, *rules]:
        assert expr.prepare(context), expr.expression()
    places = "|layername=current_places" in layer.source()
    assert layer.featureCount() == (415 if places else 171)
    for feature in layer.getFeatures():
        context.setFeature(feature)
        text = title.evaluate(context)
        assert text and not title.hasEvalError(), title.evalErrorString()
        hits = [rule.evaluate(context) for rule in rules]
        assert hits.count(1) == 1, (layer.name(), feature["id"], hits)
        if layer.name() == "Hospital journeys · min":
            before, after = feature["hospital_min"], feature["stress_min"]
            if before and after:
                assert hits[1] == (after > before)
        if layer.name() == "LTE at place centres":
            assert feature["assessment"] in text and "dBm" in text
        if layer.name() == "Pressure below 15 m":
            assert ("peak" in text) == (feature["peak_low"] in (0, 1))


def render(project, layers, extent, views):
    settings = QgsMapSettings()
    settings.setDestinationCrs(project.crs())
    settings.setTransformContext(project.transformContext())
    settings.setBackgroundColor(project.backgroundColor())
    settings.setLayers(layers)
    settings.setExtent(QgsRectangle(extent))
    settings.setOutputSize(QSize(1680, 1440) if views else QSize(840, 720))
    settings.setOutputDpi(118 if views else 84)
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    assert not job.errors(), [e.message for e in job.errors()]
    image = job.renderedImage()
    assert not image.isNull()
    return image


def check(data, views):
    file = data / FILES[0]
    with ZipFile(file) as archive:
        xml = archive.read(next(n for n in archive.namelist() if n.endswith(".qgs")))
        doc = ElementTree.fromstring(xml)
        assert not {"saveUser", "saveUserFull"} & doc.attrib.keys()
        assert b"/Users/" not in xml and b"/Volumes/" not in xml
        for path in doc.findall("./projectlayers/maplayer/datasource"):
            assert path.text.startswith(
                ("./solmara.gpkg|", "../national/", "../studies/")
            )
    project = QgsProject.instance()
    assert project.read(str(file)), project.error()
    assert project.crs().authid() == "EPSG:32744"
    sources = set()
    for layer in project.mapLayers().values():
        assert layer.isValid(), layer.name()
        path, _, spec = layer.source().partition("|layername=")
        sources.add(str(Path(path).resolve().relative_to(data)))
        if path.endswith("_severe_depth.tif"):
            check_depth(layer)
        table = spec.split("|")[0]
        if table == "current_places" or layer.name() == "Cyclone crossings":
            check_points(layer)
        if table == "care_sites":
            assert layer.featureCount() == 5
            assert all(
                f["scenario"] == "rainy_drive" and f["layout"] == "named"
                for f in layer.getFeatures()
            )
        if table == "storm_crossings":
            assert layer.featureCount() == (
                7 if layer.name() == "Inspection pauses" else 171
            )
            assert all(f["scenario"] == "cyclone" for f in layer.getFeatures())
        if table == "water_tanks":
            assert layer.featureCount() == 98
        if table == "masts":
            assert layer.featureCount() == 29
    assert sources == set(FILES[1:])
    themes = project.mapThemeCollection()
    visible = {
        node.layer()
        for node in project.layerTreeRoot().findLayers()
        if node.isVisible()
    }
    assert visible == set(themes.mapThemeVisibleLayers(MAPS[0][0]))
    extents = {b.name(): b.extent() for b in project.bookmarkManager().bookmarks()}
    if views:
        views.mkdir(exist_ok=True, parents=True)
    results = []
    for theme, bookmark, target, key in MAPS:
        layers = themes.mapThemeVisibleLayers(theme)
        names = {layer.name() for layer in layers}
        assert target in names, (theme, names)
        if key == "care":
            assert "Named hospitals" in names
            assert "Suspended ferries" not in names
        if key == "runoff":
            assert "Cyclone crossings" in names
        if key == "water":
            assert {"Storage tanks", "Water corridors"} <= names
        if key == "radio":
            assert "Mast service" in names
        if key == "journeys":
            assert {"Inspection pauses", "Suspended ferries"} <= names
        extent = extents[bookmark]
        image = render(project, layers, extent, views)
        # Re-render without the subject. Nonempty maps can still hide a whole
        # analysis under the base relief or use the wrong local raster.
        context = render(
            project,
            [layer for layer in layers if layer.name() != target],
            extent,
            views,
        )
        changed = sum(
            image.pixel(x, y) != context.pixel(x, y)
            for x in range(0, image.width(), 4)
            for y in range(0, image.height(), 4)
        )
        assert changed > (900 if key in {"runoff", "marindi", "orvan"} else 200), (
            key,
            changed,
        )
        assert image not in results, key
        results.append(image)
        if views:
            assert image.save(str(views / (key + ".png")))
    print(
        f"{len(themes.mapThemes())} themes, {len(results)} distinct maps after relocation"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--views", type=Path)
    args = parser.parse_args()
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    with tempfile.TemporaryDirectory() as work:
        profile = Path(work).resolve() / "profile"
        app = application(profile)
        try:
            assert Path(app.qgisSettingsDirPath()).resolve().is_relative_to(profile)
            assert Path(QgsSettings().fileName()).resolve().is_relative_to(profile)
            data = Path(work).resolve() / "Moved data"
            for name in FILES:
                source = (
                    args.folder / name.removeprefix("current/")
                    if name.startswith("current/")
                    else args.folder.parent / name
                )
                dest = data / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest)
            check(data, args.views)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
