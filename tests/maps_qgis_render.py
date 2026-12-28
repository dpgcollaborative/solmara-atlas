"""Open the delivered folder in a clean QGIS profile and exercise saved map themes."""

import argparse
from pathlib import Path
import sys
import tempfile

from osgeo import gdal
from qgis.core import (
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsDateTimeRange,
    QgsFeatureRequest,
    QgsMapSettings,
    QgsMapRendererSequentialJob,
    QgsProject,
    QgsRectangle,
    QgsVectorLayerTemporalContext,
)
from qgis.PyQt.QtCore import QSize, QDateTime, Qt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from study_project import application  # noqa: E402


def month(y, m):
    start = QDateTime.fromString(f"{y}-{m:02d}-01T00:00:00", Qt.DateFormat.ISODate)
    return QgsDateTimeRange(start, start.addMonths(1), True, False)


def check(folder, shots):
    project = QgsProject.instance()
    if not project.read(str(folder / "Solmara Maps.qgz")):
        raise RuntimeError(project.error())
    assert project.crs().authid() == "EPSG:32744"
    for layer in project.mapLayers().values():
        assert layer.isValid() and layer.crs() == project.crs(), layer.name()
        assert Path(layer.source().split("|")[0]).resolve().is_relative_to(folder), (
            layer.source()
        )
        if hasattr(layer, "featureCount"):
            assert layer.featureCount() > 0, layer.name()
    directory = project.mapLayersByName("Sites · service directory")[0]
    filters = {
        r.label(): r.filterExpression()
        for r in directory.renderer().rootRule().children()
    }
    assert "'outreach'" in filters["Public offices"]
    assert "collection-point" not in filters["Markets"]
    assert (
        project.mapLayersByName("Proposed streets")[0]
        .labeling()
        .settings()
        .thinningSettings()
        .allowDuplicateRemoval()
    )
    themes = project.mapThemeCollection()
    nodes = project.layerTreeRoot().findLayers()

    def layers(name):
        selected = set(themes.mapThemeVisibleLayerIds(name))
        assert selected, name
        return [n.layer() for n in nodes if n.layerId() in selected]

    assert not set(layers("01 · Maps")) & set(
        project.mapLayersByName("Registered buildings")
    )
    assert not set(layers("02 · Register")) & set(
        project.mapLayersByName("Proposed buildings")
    )
    dates = [month(1981, 1), month(2024, 12)]
    for name in ("Monthly rainfall · mm", "Temperature change · °C"):
        layer = project.mapLayersByName(name)[0]
        props = layer.temporalProperties()
        assert props.isActive()
        for date in dates:
            ctx = QgsVectorLayerTemporalContext()
            ctx.setLayer(layer)
            expression = props.createFilterString(ctx, date)
            assert expression
            rows = list(
                layer.getFeatures(QgsFeatureRequest().setFilterExpression(expression))
            )
            assert len(rows) == 415, (len(rows), expression)
            assert all(r["month_start"] == date.begin().date() for r in rows)
    bookmarks = {b.name(): b.extent() for b in project.bookmarkManager().bookmarks()}

    rendered = set()

    def render(theme, place, key, date=None):
        rendered.add(theme)
        s = QgsMapSettings()
        s.setDestinationCrs(project.crs())
        s.setBackgroundColor(project.backgroundColor())
        s.setExtent(QgsRectangle(bookmarks[place]))
        s.setOutputSize(QSize(1024, 760))
        s.setOutputDpi(96)
        s.setLayers(layers(theme))
        if date:
            s.setIsTemporal(True)
            s.setTemporalRange(date)
        context = QgsExpressionContext()
        context.appendScopes(
            [
                QgsExpressionContextUtils.globalScope(),
                QgsExpressionContextUtils.projectScope(project),
                QgsExpressionContextUtils.mapSettingsScope(s),
            ]
        )
        s.setExpressionContext(context)
        job = QgsMapRendererSequentialJob(s)
        job.start()
        job.waitForFinished()
        assert not job.errors(), [(e.layerID, e.message) for e in job.errors()]
        img = job.renderedImage()
        assert not img.isNull()
        assert (
            len(
                {img.pixel(x, y) for x in range(0, 1024, 18) for y in range(0, 760, 18)}
            )
            > 12
        ), key
        if shots:
            assert img.save(str(shots / (key + ".png")))
        print("Rendered", key, flush=True)
        return img

    base = render("01 · Maps", "Solmara", "country")
    city = render("01 · Maps", "Navaro · Old Olive Road", "navaro")
    assert city != render("02 · Register", "Navaro · Old Olive Road", "register")
    render("01 · Maps", "Marindi · Market Square", "marindi")
    render("01 · Maps", "Orvan · Terraces", "orvan")
    render("03 · Terrain", "Solmara", "terrain")
    render("05 · Hospital access in rain", "Solmara", "rain_access")
    render("07 · Services", "Marindi · Market Square", "services")
    assert base != render("04 · Age 65+", "Solmara", "older")
    first = render("08 · Rainfall history", "Solmara", "rain1981", dates[0])
    assert first != render("08 · Rainfall history", "Solmara", "rain2024", dates[1])
    render("08 · Rainfall history", "Navaro · Port centre", "local_rain", dates[0])
    render("08 · Rainfall history", "Solmara", "static")
    render("09 · Temperature history", "Solmara", "heat", dates[1])
    render("12 · Coastal exposure", "Solmara", "coast")
    render("13 · Cyclone access", "Solmara", "storm")
    render("01 · Maps", "Eastmere · The working quay", "eastmere")
    render("01 · Maps", "Odrena · Water between the fields", "odrena")
    render("01 · Maps", "Pyr Island", "pyr")
    render("01 · Maps", "Fenyr", "fenyr")
    render("06 · Hospital access in dry weather", "Solmara", "dry_access")
    render("10 · Climate normals", "Solmara", "normals")
    render("11 · Projected warming", "Solmara", "warming")
    render("14 · Runoff", "Solmara", "runoff")
    render("15 · Land cover", "Solmara", "cover")
    render("16 · Annual rainfall", "Solmara", "annual")
    render("17 · Hospital access with delay", "Solmara", "delay")
    assert rendered == set(themes.mapThemes())
    landmarks = project.mapLayersByName("Local landmarks")[0]
    assert all(f["position"] != "centre" for f in landmarks.getFeatures())
    print(
        len(nodes),
        "valid layers,",
        len(themes.mapThemes()),
        "themes,",
        len(bookmarks),
        "bookmarks",
    )
    project.clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--shots", type=Path)
    args = parser.parse_args()
    gdal.UseExceptions()
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    with tempfile.TemporaryDirectory() as temp:
        app = application(Path(temp) / "profile")
        try:
            check(args.folder.resolve(), args.shots)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
