"""Open six relocated field projects and render their working views offscreen."""

import argparse
from contextlib import closing
import csv
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile

from osgeo import gdal
from qgis.core import (
    QgsMapRendererSequentialJob,
    QgsMapSettings,
    QgsProject,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsRectangle,
)
from qgis.PyQt.QtCore import QSize

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from study_project import application  # noqa: E402
from address_build import geom  # noqa: E402

# Theme, bookmark, required subject and preview name. A blank theme uses the
# project's saved visibility. No viewer needs a second copy of the country.
VIEWS = {
    "Field.qgz": [
        ("01 · Market Square", "01 · Market Square", "First public contacts", "market"),
        (
            "02 · Alvindi · 24 steps",
            "02 · Alvindi · 24 steps",
            "Cut and fill",
            "alvindi",
        ),
        (
            "03 · Ulmor · Drying racks",
            "03 · Ulmor · Drying racks",
            "Renamed landmarks",
            "ulmor",
        ),
    ],
    "Studies.qgz": [("06 · Suspended links", "Archipelago", None, "studies")],
    "cartography/Chart.qgz": [(None, "Marindi", None, "chart")],
    "addresses/Addresses.qgz": [(None, "Marindi", None, "addresses")],
    "addresses/Housing.qgz": [(None, "Orvan", None, "housing")],
    "climate/Climate.qgz": [
        ("04 · Coastal screening", "Coast · Navaro", None, "climate")
    ],
}


def relocate(source, folder):
    """Copy only referenced files. Reject implicit dependencies outside FIELD."""
    paths = set()
    stale = []
    for name in VIEWS:
        paths.add(Path(name))
        with ZipFile(source / name) as archive:
            xml = archive.read(Path(name).stem + ".qgs")
            project = ElementTree.fromstring(xml)
            assert not {"saveUser", "saveUserFull"} & project.attrib.keys()
            assert b"/Users/" not in xml and b"/Volumes/" not in xml
            # Rain and LTE still sample place centres. Journey origins use
            # public stops, including River Road in Marindi.
            prose = list(project.find("projectMetadata").itertext())
            prose.extend(
                item.get("labelText")
                for item in project.findall(".//Layouts//*[@labelText]")
            )
            for passage in prose:
                text = " ".join(passage.casefold().split())
                for phrase in (
                    "journeys from place centres",
                    "journeys start at place centres",
                ):
                    if phrase in text:
                        stale.append((name, phrase))
            for field in project.findall("./projectlayers/maplayer/datasource"):
                file = field.text.partition("|")[0]
                assert file.startswith(("./", "../")), file
                paths.add(
                    ((source / name).parent / file)
                    .resolve(strict=True)
                    .relative_to(source)
                )
    assert not stale, f"Outdated field journey origins in QGIS: {stale}"
    for file in sorted(paths):
        (folder / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / file, folder / file)


def check_layers(source, folder):
    with closing(sqlite3.connect(folder / "landmarks/landmarks.gpkg")) as db:
        db.execute("ATTACH ? AS a", (str(folder / "addresses/addresses.gpkg"),))
        assert (
            db.execute("""SELECT count(*) FROM landmarks x JOIN a.landmarks a
            ON x.landmark_id=a.id AND x.geom=a.geom AND x.name=a.name""").fetchone()[0]
            == 72
        )
        assert (
            db.execute("""SELECT count(*) FROM directions x JOIN a.doors d
            ON x.door_id=d.id AND x.label=d.label AND x.geom=d.geom
            JOIN a.address_aliases a ON a.door_id=x.door_id AND a.kind='alternate' AND x.previous=a.label
            JOIN landmarks l ON l.landmark_id=x.landmark_id AND l.place_id=x.place_id""").fetchone()[
                0
            ]
            == 884
        )
    with closing(sqlite3.connect(folder / "walks/market_joins.gpkg")) as db:
        with (source / "walks/market_joins.csv").open(newline="") as file:
            joins = {r["walk_id"]: r for r in csv.DictReader(file)}
        assert len(joins) == 12
        db.execute("ATTACH ? AS a", (str(folder / "addresses/addresses.gpkg"),))
        for walk, edge, f, delta, point, spur, remnant, plan in db.execute(
            """SELECT j.walk_id,j.edge_id,j.fraction,j.rainy_saved_s,j.geom,p.geom,s.geom,w.geom
            FROM joins j JOIN approaches p ON j.walk_id=p.walk_id
            LEFT JOIN suffixes s ON j.walk_id=s.walk_id JOIN a.walks w ON w.id=j.walk_id"""
        ):
            row = joins.pop(walk)
            assert row["edge_id"] == edge and f == float(row["fraction"])
            assert delta == float(row["rainy_saved_s"])
            contact, path, original = geom(point), geom(spur), geom(plan)
            assert abs(contact.x - float(row["easting"])) < 1e-6
            assert abs(contact.y - float(row["northing"])) < 1e-6
            assert abs(path.length - float(row["effective_m"])) < 0.0001
            assert path.coords[0] == original.coords[0]
            assert path.coords[-1] == contact.coords[0]
            if remnant:
                tail = geom(remnant)
                assert tail.coords[0] == contact.coords[0]
                assert tail.coords[-1] == original.coords[-1]
                assert abs(path.length + tail.length - original.length) < 1e-6
        assert not joins
        assert db.execute("SELECT count(*) FROM suffixes").fetchone()[0] == 11


def render(p, layers, bounds):
    settings = QgsMapSettings()
    settings.setDestinationCrs(p.crs())
    settings.setBackgroundColor(p.backgroundColor())
    settings.setTransformContext(p.transformContext())
    settings.setExtent(QgsRectangle(bounds))
    settings.setOutputSize(QSize(1280, 880))
    settings.setLayers(layers)
    ctx = QgsExpressionContext()
    ctx.appendScope(QgsExpressionContextUtils.mapSettingsScope(settings))
    ctx.appendScope(QgsExpressionContextUtils.projectScope(p))
    settings.setExpressionContext(ctx)
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    assert not job.errors(), [r.message for r in job.errors()]
    image = job.renderedImage()
    assert not image.isNull()
    assert (
        len({image.pixel(x, y) for x in range(0, 1280, 10) for y in range(0, 880, 10)})
        > 6
    )
    results = job.takeLabelingResults()
    return image, {
        label.labelText for label in results.allLabels()
    } if results else set()


def check(folder, views):
    p = QgsProject.instance()
    for name, cases in VIEWS.items():
        p.clear()
        assert p.read(str(folder / name)), p.error()
        assert p.crs().authid() == "EPSG:32744"
        for layer in p.mapLayers().values():
            assert layer.isValid(), (name, layer.name())
            path = Path(layer.source().split("|")[0]).resolve(strict=True)
            assert path.is_relative_to(folder), layer.name()
            if name == "Field.qgz":
                if layer.labelsEnabled():
                    assert "get_feature(" not in layer.labeling().settings().fieldName
                assert layer.readOnly() and layer.featureCount() > 0, layer.name()
        extents = {b.name(): b.extent() for b in p.bookmarkManager().bookmarks()}
        themes = p.mapThemeCollection()
        order = [n.layer() for n in p.layerTreeRoot().findLayers()]
        defaults = {n.layer() for n in p.layerTreeRoot().findLayers() if n.isVisible()}
        for theme, bookmark, subject, key in cases:
            if theme:
                assert theme in themes.mapThemes(), (name, theme)
            active = set(themes.mapThemeVisibleLayers(theme)) if theme else defaults
            layers = [layer for layer in order if layer in active and layer.isSpatial()]
            if key == "market":
                assert active == defaults
            image, labels = render(p, layers, extents[bookmark])
            if views:
                assert image.save(str(views / (key + ".png")))
            if subject:
                without = [layer for layer in layers if layer.name() != subject]
                assert len(without) < len(layers)
                assert render(p, without, extents[bookmark])[0] != image, key
                expected = {
                    "market": "Market Hall",
                    "alvindi": "24 steps",
                    "ulmor": "drying racks",
                }[key]
                assert any(expected in label for label in labels), (key, labels)
                if key == "market":
                    assert any("109 residents" in label for label in labels), labels
                    assert extents[bookmark].contains(
                        p.mapLayersByName("Door to first contact")[0].extent()
                    )
                if key == "alvindi":
                    assert {"Door · 128.46 m", "Gate · 132.54 m"} <= labels, labels
        print(
            name, len(p.mapLayers()), "valid layers,", len(cases), "views", flush=True
        )


def main(source, views=None):
    if views:
        views.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
        folder = Path(directory) / "relocated"
        relocate(source, folder)
        check_layers(source, folder)
        app = application(Path(directory) / "profile")
        try:
            check(folder, views)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    cli.add_argument("--views", type=Path)
    args = cli.parse_args()
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    main(args.field.resolve(), args.views)
