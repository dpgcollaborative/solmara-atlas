"""Move the climate project, verify the sources, draw all maps and print sheets."""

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
    QgsLayoutExporter,
    QgsLayoutItemLabel,
    QgsMapRendererSequentialJob,
    QgsMapSettings,
    QgsProject,
    QgsRectangle,
    QgsSettings,
)
from qgis.PyQt.QtCore import QSize

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from climate_project import application  # noqa: E402

FILES = {
    "climate.gpkg",
    "baseline_rain_mm.tif",
    "baseline_dry_mm.tif",
    "baseline_temp_c.tif",
    "coast/threshold_100m.tif",
}
THEMES = {
    "01 · Annual rainfall": ("rain", "baseline_rain_mm.tif"),
    "02 · Dry-season rain": ("dry", "baseline_dry_mm.tif"),
    "03 · Mean temperature": ("temperature", "baseline_temp_c.tif"),
    "04 · Coastal screening": ("coast", "coast/threshold_100m.tif"),
    "05 · Hospital access": ("access", "stranded_14"),
}


def points(layer):
    assert layer.featureCount() == 415
    context = QgsExpressionContext()
    context.setFields(layer.fields())
    display = QgsExpression(layer.displayExpression())
    tests = [
        QgsExpression(rule.filterExpression())
        for rule in layer.renderer().rootRule().children()
    ]
    for expr in [display, *tests]:
        assert expr.prepare(context), expr.expression()
    for feature in layer.getFeatures():
        context.setFeature(feature)
        assert display.evaluate(context) and not display.hasEvalError()
        assert sum(expr.evaluate(context) == 1 for expr in tests) == 1, (
            layer.name(),
            feature["name"],
        )


def draw(project, layers, extent):
    settings = QgsMapSettings()
    settings.setDestinationCrs(project.crs())
    settings.setTransformContext(project.transformContext())
    settings.setBackgroundColor(project.backgroundColor())
    settings.setLayers(layers)
    settings.setExtent(QgsRectangle(extent))
    settings.setOutputSize(QSize(1100, 1000))
    context = QgsExpressionContext()
    context.appendScope(QgsExpressionContextUtils.mapSettingsScope(settings))
    settings.setExpressionContext(context)
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    assert not job.errors(), [e.message for e in job.errors()]
    image = job.renderedImage()
    assert not image.isNull()
    result = job.takeLabelingResults()
    return image, {r.labelText for r in result.allLabels()} if result else set()


def verify(folder, views):
    file = folder / "Climate.qgz"
    with ZipFile(file) as package:
        xml = package.read("Climate.qgs")
        root = ElementTree.fromstring(xml)
        assert not {"saveUser", "saveUserFull"} & root.attrib.keys()
        assert b"/Users/" not in xml and b"/Volumes/" not in xml
        assert {
            p.text.split("|")[0]
            for p in root.findall("./projectlayers/maplayer/datasource")
        } == {"./" + name for name in FILES}
    project = QgsProject.instance()
    assert project.read(str(file)), project.error()
    assert project.crs().authid() == "EPSG:32744"
    for layer in project.mapLayers().values():
        assert layer.isValid() and layer.crs().authid() == "EPSG:4326"
        name, _, table = layer.source().partition("|layername=")
        assert Path(name).resolve().relative_to(folder).as_posix() in FILES
        if table:
            assert layer.readOnly()
            if table == "places":
                points(layer)
            elif table == "service_sites":
                assert layer.featureCount() == 70 and layer.hasScaleBasedVisibility()
            elif table == "home_grid":
                assert layer.featureCount() == 25604
                assert layer.hasScaleBasedVisibility()
                assert (
                    sum(
                        f["residents"]
                        for f in layer.getFeatures()
                        if 1 <= f["threshold_code"] <= 3
                    )
                    == 35083
                )
            else:
                assert table == "islands" and layer.featureCount() == 3
        elif name.endswith("threshold_100m.tif"):
            assert {c.value for c in layer.renderer().classes()} == {
                0,
                1,
                2,
                3,
                4,
                5,
                252,
                253,
                254,
            }
        else:
            stops = layer.renderer().shader().rasterShaderFunction().colorRampItemList()
            assert len(stops) >= 5 and len({s.color.name() for s in stops}) == len(
                stops
            )
            assert [s.value for s in stops] == sorted(s.value for s in stops)
    themes = project.mapThemeCollection()
    assert any(
        "home_grid" in layer.source()
        for layer in themes.mapThemeVisibleLayers("04 · Coastal screening")
    )
    assert set(themes.mapThemes()) == set(THEMES)
    initial = {
        node.layer()
        for node in project.layerTreeRoot().findLayers()
        if node.isVisible()
    }
    assert initial == set(themes.mapThemeVisibleLayers(next(iter(THEMES))))
    extents = {b.name(): b.extent() for b in project.bookmarkManager().bookmarks()}
    assert extents["Archipelago"] == project.viewSettings().defaultViewExtent()
    if views:
        views.mkdir(parents=True, exist_ok=True)
    images = []
    for theme, (key, source) in THEMES.items():
        layers = themes.mapThemeVisibleLayers(theme)
        (subject,) = [
            layer
            for layer in layers
            if layer.source().endswith(source)
            or (
                key == "access"
                and "places" in layer.source()
                and source in layer.displayExpression()
            )
        ]
        assert sum(layer.source().endswith(".tif") for layer in layers) == int(
            key != "access"
        )
        image, labels = draw(project, layers, extents["Archipelago"])
        assert labels and any("Navaro" in label for label in labels), (key, labels)
        if key == "coast":
            close = next(v for k, v in extents.items() if k.startswith("Coast · "))
            detail, _ = draw(project, layers, close)
            simple, _ = draw(
                project, [v for v in layers if "home_grid" not in v.source()], close
            )
            assert (
                sum(
                    detail.pixel(x, y) != simple.pixel(x, y)
                    for x in range(0, 1100, 4)
                    for y in range(0, 1000, 4)
                )
                > 150
            )
            if views:
                assert detail.save(str(views / "homes.png"))
        if key == "access":
            # Show the largest affected place in each district. A single national
            # threshold would hide the isolated loss outside the north-east.
            affected = [r for r in subject.getFeatures() if r["stranded_14"]]
            for district in {r["district_code"] for r in affected}:
                largest = max(
                    (r for r in affected if r["district_code"] == district),
                    key=lambda r: r["stranded_14"],
                )
                assert any(
                    label.startswith(largest["name"] + " ·") for label in labels
                ), largest["name"]
        without, _ = draw(
            project,
            [layer for layer in layers if layer != subject],
            extents["Archipelago"],
        )
        changed = sum(
            image.pixel(x, y) != without.pixel(x, y)
            for x in range(0, image.width(), 4)
            for y in range(0, image.height(), 4)
        )
        assert changed > (150 if key == "access" else 1200), (key, changed)
        assert image not in images
        images.append(image)
        layout = project.layoutManager().layoutByName(theme)
        assert layout and layout.referenceMap().followVisibilityPresetName() == theme
        captions = [
            item for item in layout.items() if isinstance(item, QgsLayoutItemLabel)
        ]
        assert all(item.sceneBoundingRect().right() < 82 for item in captions)
        if key in {"rain", "dry", "temperature"}:
            for place in ("Marindi", "Orvan"):
                assert any(place in item.text() for item in captions)
        page = QgsLayoutExporter(layout).renderPageToImage(0, dpi=150 if views else 75)
        assert not page.isNull()
        colours = {
            page.pixel(x, y)
            for x in range(page.width() // 3, page.width(), 4)
            for y in range(0, page.height(), 4)
        }
        assert len(colours) > 80, (key, len(colours))
        if views:
            assert page.save(str(views / f"{key}.png"))
    print("5 relocated climate themes and 5 printable maps with isolated local sources")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--views", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        profile = Path(work).resolve() / "profile"
        moved = profile.parent / "Climate moved"
        for name in sorted(FILES | {"Climate.qgz"}):
            (moved / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.folder / name, moved / name)
        with application(profile) as app:
            assert Path(QgsSettings().fileName()).resolve().is_relative_to(profile)
            assert Path(app.qgisSettingsDirPath()).resolve().is_relative_to(profile)
            verify(moved, args.views)
