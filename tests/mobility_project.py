"""Relocate Mobility.qgz and render both phases of all six walking studies."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile

from osgeo import gdal
from qgis.core import Qgis, QgsFeatureRequest, QgsProject
from field_project import application, render

PROJECT = "Mobility.qgz"
PHASES = {"01 · Baseline": 1, "02 · Proposed": 2}
PLACES = {"Orvan", "Tamva", "Arnyr", "Marindi", "Navaro", "Pyr Village"}


def relocate(source, folder):
    with ZipFile(source / PROJECT) as archive:
        xml = archive.read("Mobility.qgs")
    assert not any(
        token in xml
        for token in (b"/Users/", b"/Volumes/", b"/private/", b"/tmp/", b"file:///")
    )
    tree = ElementTree.fromstring(xml)
    assert not {"saveUser", "saveUserFull"} & tree.attrib.keys()
    paths = {Path(PROJECT)}
    for item in tree.findall("./projectlayers/maplayer/datasource"):
        path = item.text.partition("|")[0]
        assert path.startswith("./"), path
        paths.add((source / path).resolve(strict=True).relative_to(source))
    assert paths == {
        Path(PROJECT),
        Path("mobility.gpkg"),
        *(p.relative_to(source) for p in (source / "terrain").glob("*.tif")),
    }
    assert len(paths) == 8
    for path in paths:
        (folder / path).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source / path, folder / path)


def verify(folder, views):
    project = QgsProject.instance()
    assert project.read(str(folder / PROJECT)), project.error()
    assert project.crs().authid() == "EPSG:32744"
    nodes = project.layerTreeRoot().findLayers()
    for node in nodes:
        layer = node.layer()
        assert layer.isValid() and layer.crs() == project.crs(), node.name()
        assert (
            Path(layer.source().partition("|")[0])
            .resolve(strict=True)
            .is_relative_to(folder)
        )
        if layer.providerType() == "ogr":
            assert layer.readOnly() and layer.featureCount() > 0, node.name()
    bookmarks = {
        b.name().split(" · ")[0]: b.extent()
        for b in project.bookmarkManager().bookmarks()
    }
    assert bookmarks.keys() == PLACES
    assert project.viewSettings().defaultViewExtent() == bookmarks["Orvan"]
    collection = project.mapThemeCollection()
    assert set(collection.mapThemes()) == PHASES.keys()
    initial = {n.layer() for n in nodes if n.isVisible()}
    baseline = {}
    with closing(
        sqlite3.connect((folder / "mobility.gpkg").as_uri() + "?mode=ro", uri=True)
    ) as db:
        for theme, phase in PHASES.items():
            visible = set(collection.mapThemeVisibleLayers(theme))
            if phase == 1:
                assert visible == initial
            ordered = [n.layer() for n in nodes if n.layer() in visible]
            (links,) = [layer for layer in ordered if layer.name() == theme]
            # OGR may report the unfiltered table count for a large layer.
            # Read the actual phase of every feature the theme presents.
            request = QgsFeatureRequest().setFlags(Qgis.FeatureRequestFlag.NoGeometry)
            request.setSubsetOfAttributes(["phase"], links.fields())
            actual = [0, 0, 0]
            for f in links.getFeatures(request):
                actual[f["phase"]] += 1
            expected = [0, 0, 0]
            for i, n in db.execute(
                "select phase,count(*) from links where phase in (0,?) group by phase",
                (phase,),
            ):
                expected[i] = n
            assert actual == expected, (links.name(), actual, expected)
            labels = set()
            for place, extent in bookmarks.items():
                image, text = render(project, ordered, extent)
                if views:
                    assert image.save(str(views / f"{place}-{phase}.png"))
                labels.update(text)
                if phase == 1:
                    baseline[place] = image
                else:
                    assert image != baseline[place], place
                if place == "Orvan":
                    assert any("6 risers" in t for t in text), text
                    for target in ("step_edges", "landings"):
                        without = [
                            layer
                            for layer in ordered
                            if f"layername={target}" not in layer.source()
                        ]
                        assert render(project, without, extent)[0] != image, target
                if place in {"Marindi", "Arnyr", "Navaro"}:
                    assert any("wide" in t for t in text), (place, text)
                if place == "Pyr Village":
                    assert any("wide" in t and "flood exposure" in t for t in text), (
                        text
                    )
                print(theme, place, len(text), "labels", flush=True)
            assert all(
                any(name in t for t in labels)
                for name in (
                    "Market Square",
                    "District welfare office",
                    "Visiting clinic",
                    "Jetty",
                )
            ), labels


def main(source, views=None):
    if views:
        views.mkdir(exist_ok=True, parents=True)
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
        folder = Path(directory) / "relocated"
        relocate(source, folder)
        app = application(Path(directory) / "profile")
        try:
            verify(folder, views)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--views", type=Path)
    args = cli.parse_args()
    main(args.folder.resolve(), args.views)
