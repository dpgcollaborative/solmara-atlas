"""Reopen the relocated register and render its pilot views in isolation."""

import argparse
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

from osgeo import gdal
from qgis.core import (
    QgsProject,
    QgsSettings,
    QgsMapSettings,
    QgsMapRendererSequentialJob,
    QgsExpressionContext,
    QgsExpressionContextUtils,
)
from qgis.PyQt.QtCore import QSize

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from study_project import application  # noqa: E402


def render(project, layers, bounds):
    settings = QgsMapSettings()
    settings.setDestinationCrs(project.crs())
    settings.setTransformContext(project.transformContext())
    settings.setBackgroundColor(project.backgroundColor())
    settings.setLayers(layers)
    settings.setExtent(bounds)
    settings.setOutputSize(QSize(1280, 880))
    context = QgsExpressionContext()
    context.appendScope(QgsExpressionContextUtils.mapSettingsScope(settings))
    settings.setExpressionContext(context)
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    assert not job.errors(), [e.message for e in job.errors()]
    image = job.renderedImage()
    assert not image.isNull()
    results = job.takeLabelingResults()
    return image, {label.labelText for label in results.allLabels()}


def verify_sources(xml, housing):
    root = ElementTree.fromstring(xml)
    assert not {"saveUser", "saveUserFull"} & root.attrib.keys()
    assert b"/Users/" not in xml and b"/Volumes/" not in xml
    expected = {"./addresses.gpkg", "../current/solmara.gpkg"}
    if housing:
        expected.add("./housing.gpkg")
    sources = {
        entry.text.split("|")[0]
        for entry in root.findall("./projectlayers/maplayer/datasource")
    }
    assert sources == expected, (sources, expected)


def verify_housing(project, tables, layers, views_by_name, views):
    assert {"homes", "waymarks", "shelter_sites", "shelter_paths"} <= tables.keys()
    assert "landmarks" not in tables
    assert tables["homes"] in layers and tables["structures"] not in layers
    assert tables["waymarks"] in layers
    assert tables["homes"].featureCount() == tables["structures"].featureCount()
    if "directions" in tables:
        assert "revised_label" in tables["doors"].fields().names()
        for change in tables["directions"].getFeatures():
            (door,) = tables["doors"].getFeatures(f"id='{change['door_id']}'")
            assert door["revised_label"] == change["label"]
            assert door["label"] == change["previous"]
            break
    assert {"Pine Drive", "Twin Pepper House"} <= views_by_name.keys()
    tree = project.layerTreeRoot()
    exercise = tree.findGroup("Shelter exercise")
    assert exercise and not exercise.isVisible()
    phases = exercise.findGroup("Phase")
    assert phases.isMutuallyExclusive()
    initial, recovery = phases.findLayers()
    assert initial.itemVisibilityChecked() and not recovery.itemVisibilityChecked()
    assert all(not node.isVisible() for node in exercise.findLayers())
    assert {r.label() for r in tables["homes"].renderer().rootRule().children()} == {
        "Metal",
        "Concrete",
        "Tile",
        "Thatch",
    }
    for pid in ("ST-0649", "ST-0907", "ST-0739", "ST-0516", "ST-0904"):
        (site,) = tables["shelter_sites"].getFeatures(f"place_id='{pid}'")
    exercise.setItemVisibilityChecked(True)
    for place, pid in (("Navaro", "ST-0649"), ("Orvan", "ST-0904")):
        name = f"{place} shelter exercise"
        bounds = views_by_name[name]
        query = f"place_id='{pid}'"
        (site,) = tables["shelter_sites"].getFeatures(query)
        assert bounds.contains(site.geometry().boundingBox())
        baseline, _ = render(project, layers, bounds)
        for node, field, kinds in (
            (initial, "initial", {"tent", "tarp", "water", "wash"}),
            (recovery, "recovery", {"core", "water", "wash"}),
        ):
            node.setItemVisibilityChecked(True)
            assert initial.isVisible() != recovery.isVisible()
            pads = node.layer()
            assert {p[field] for p in pads.getFeatures(query)} == kinds
            active = [n.layer() for n in exercise.findLayers() if n.isVisible()]
            image, _ = render(project, active + layers, bounds)
            assert image != baseline, name
            if field == "initial":
                first = image
            else:
                assert image != first, name
            if views:
                assert image.save(str(views / f"{name} {field}.png"))


def verify(folder, views, *, housing=False):
    file = folder / ("Housing.qgz" if housing else "Addresses.qgz")
    with ZipFile(file) as archive:
        verify_sources(archive.read(f"{file.stem}.qgs"), housing)
    project = QgsProject.instance()
    assert project.read(str(file)), project.error()
    assert project.crs().authid() == "EPSG:32744"
    nodes = project.layerTreeRoot().findLayers()
    layers = [n.layer() for n in nodes if n.isVisible() and n.layer().isSpatial()]
    tables = {}
    for node in nodes:
        layer = node.layer()
        assert layer.isValid() and layer.readOnly(), layer.name()
        if layer.subsetString():
            assert layer.featureCount() > 0, layer.name()
        else:
            tables[layer.source().split("layername=")[1].split("|")[0]] = layer
    assert {
        "structures",
        "localities",
        "lots",
        "lanes",
        "waymarks" if housing else "landmarks",
        "gates",
        "walks",
        "doors",
        "water_reaches",
        "net_edges",
        "address_cases",
        "address_units",
        "address_aliases",
        "occupancy",
        "premises",
    } <= tables.keys()
    assert tables["walks"] not in layers
    assert not tables["doors"].isInScaleRange(100000)
    assert tables["doors"].isInScaleRange(1000)
    relations = project.relationManager().relations()
    assert all(r.isValid() for r in relations.values())
    (market,) = tables["doors"].getFeatures("site_id='MK-001'")
    units = list(relations["door_units"].getRelatedFeatures(market))
    assert any(u["label"] == "Stall 12" for u in units)
    (home,) = tables["premises"].getFeatures("id='PR-007'")
    unit = relations["unit_premises"].getReferencedFeature(home)
    assert any(
        h["household_id"] == "HH-0000007"
        for h in relations["unit_occupancy"].getRelatedFeatures(unit)
    )
    views_by_name = {
        b.name(): b.extent() for b in project.bookmarkManager().bookmarks()
    }
    assert {
        "Marindi",
        "Navaro",
        "Orvan",
        "Pyr Village",
        "Pyr Landing",
        "Orchard Lane",
    } <= views_by_name.keys()
    opening = project.viewSettings().defaultViewExtent()
    assert opening.contains(market.geometry().asPoint())
    if views:
        views.mkdir(exist_ok=True, parents=True)
    for name, bounds in views_by_name.items():
        if name.endswith(" shelter exercise"):
            continue  # Render both optional phases separately below.
        image, labels = render(project, layers, bounds)
        assert labels, name
        if name == "Marindi":
            assert bounds == opening and {"1 Market Square", "ATM"} <= labels, labels
        if name == "Orchard Lane":
            assert "6 Orchard Lane" in labels, labels
        if name == "Pyr Landing":
            assert name in labels, labels
        if name in {"Orvan", "Pyr Village"}:
            assert any(label.startswith("The ") for label in labels), labels
        if views:
            assert image.save(str(views / f"{name}.png"))
    if housing:
        verify_housing(project, tables, layers, views_by_name, views)
    print(
        f"{file.name}: {len(nodes)} read-only layers, {len(relations)} relations "
        f"and {len(views_by_name)} bookmarks after relocation"
    )


if __name__ == "__main__":
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--views", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        folder = Path(work).resolve() / "Moved register"
        for name in ("addresses.gpkg", "../current/solmara.gpkg", "Addresses.qgz"):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.folder / name, folder / name)
        profile = folder.parent / "profile"
        app = application(profile)
        try:
            assert Path(QgsSettings().fileName()).resolve().is_relative_to(profile)
            verify(folder, args.views)
            if (args.folder / "housing.gpkg").is_file():
                # The original map must still open before copying either extension file.
                QgsProject.instance().clear()
                for name in ("housing.gpkg", "Housing.qgz"):
                    shutil.copyfile(args.folder / name, folder / name)
                verify(
                    folder, args.views / "Housing" if args.views else None, housing=True
                )
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
