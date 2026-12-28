"""Reopen the transportable QGIS project, check all sources, render map themes."""

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from osgeo import gdal
from qgis.core import (
    QgsApplication,
    QgsProject,
    QgsMapSettings,
    QgsMapRendererSequentialJob,
    QgsLayoutExporter,
    QgsRectangle,
)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QFont


def check(folder, views):
    file = folder / "Solmara.qgz"
    with ZipFile(file) as z:
        xml = z.read(next(x for x in z.namelist() if x.endswith(".qgs")))
        doc = ElementTree.fromstring(xml)
        assert not {"saveUser", "saveUserFull"} & doc.attrib.keys()
        assert b"/Users/" not in xml and b"/Volumes/" not in xml
        assert all(
            m.text.startswith("./")
            for m in doc.findall("./projectlayers/maplayer/datasource")
        )
    catalog = json.loads((folder / "catalog.json").read_text())
    project = QgsProject.instance()
    assert project.read(str(file)), project.error()
    assert project.crs().authid() == "EPSG:32744"
    seen = set()
    for layer in project.mapLayers().values():
        assert layer.isValid(), layer.name()
        name, _, table = layer.source().partition("|layername=")
        assert Path(name).parent == folder
        seen.add(table.split("|")[0] or Path(name).name)
    assert (catalog["layers"].keys() | catalog["grids"].keys()) <= seen, (
        catalog["layers"].keys() | catalog["grids"].keys()
    ) - seen
    relations = project.relationManager().relations()
    assert len(relations) >= 10 and all(r.isValid() for r in relations.values())
    theme = project.mapThemeCollection()
    master = {n.name() for n in project.layerTreeRoot().findLayers() if n.isVisible()}
    assert {"Settlements", "Streams", "Elevation (m)", "Hillshade"} <= master
    extents = {b.name(): b.extent() for b in project.bookmarkManager().bookmarks()}
    maps = [
        ("Terrain", "Archipelago", "terrain"),
        ("Rainy hospital access", "Archipelago", "travel"),
        ("Local addresses", "Marindi market", "market"),
        ("Supply corridors", "Marindi valley", "networks"),
        ("Mast visibility", "Archipelago", "signal"),
        ("Local paths", "Orvan highlands", "highlands"),
    ]
    # Inspect the actual layer stack. Merely loading three aligned strokes
    # or a raster hidden behind the opaque DEM would pass source checks.
    corridors = {
        layer.name(): layer.renderer().symbol().symbolLayer(0).offset()
        for layer in theme.mapThemeVisibleLayers("Supply corridors")
        if layer.name() in {"Distribution lines", "Water supply", "Fibre links"}
    }
    assert len(set(corridors.values())) == 3, corridors
    if views:
        views.mkdir(exist_ok=True, parents=True)
    for name, bookmark, key in maps:
        assert name in theme.mapThemes(), name
        assert bookmark in extents, bookmark
        if not views and name not in ("Local addresses", "Mast visibility"):
            continue
        settings = QgsMapSettings()
        settings.setDestinationCrs(project.crs())
        settings.setTransformContext(project.transformContext())
        settings.setBackgroundColor(project.backgroundColor())
        settings.setLayers(theme.mapThemeVisibleLayers(name))
        settings.setExtent(QgsRectangle(extents[bookmark]))
        settings.setOutputSize(QSize(1760, 1420) if views else QSize(600, 480))
        settings.setOutputDpi(118)
        job = QgsMapRendererSequentialJob(settings)
        job.start()
        job.waitForFinished()
        assert not job.errors(), [str(e.message) for e in job.errors()]
        image = job.renderedImage()
        assert not image.isNull()
        assert (
            len(
                {
                    image.pixel(x, y)
                    for x in range(0, image.width(), 10)
                    for y in range(0, image.height(), 10)
                }
            )
            > 30
        ), key
        if key == "signal":
            settings.setLayers(
                [
                    x
                    for x in theme.mapThemeVisibleLayers(name)
                    if x.name() != "Visible masts"
                ]
            )
            underneath = QgsMapRendererSequentialJob(settings)
            underneath.start()
            underneath.waitForFinished()
            assert not underneath.errors()
            other = underneath.renderedImage()
            pixels = [
                (x, y)
                for x in range(0, image.width(), 10)
                for y in range(0, image.height(), 10)
            ]
            changed = sum(image.pixel(*p) != other.pixel(*p) for p in pixels)
            assert changed > len(pixels) * 0.05, "Visibility grid obscured"
        if views:
            assert image.save(str(views / (key + ".png")))
    if views:
        layout = project.layoutManager().layoutByName("Solmara")
        assert layout
        exp = QgsLayoutExporter(layout)
        image = exp.renderPageToImage(0, QSize(2112, 1914))
        assert not image.isNull() and image.save(str(views / "national.png"))
    print(
        len(seen),
        "sources,",
        len(theme.mapThemes()),
        "themes,",
        len(extents),
        "bookmarks",
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("folder", type=Path)
    args.add_argument("--views", type=Path)
    opts = args.parse_args()
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    app = QgsApplication([], False)
    app.setFont(QFont("Arial"))
    app.initQgis()
    try:
        check(opts.folder.resolve(), opts.views)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
