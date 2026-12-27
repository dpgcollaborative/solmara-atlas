"""Relocate the split-level field project and render both hillside bookmarks."""

import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile

from osgeo import gdal
from qgis.core import QgsProject

from field_project import application, render

FIELD = Path(__file__).resolve().parents[1] / "data/field"
THEME = "02 · Alvindi · 24 steps"
ONVERA = "02 · Onvera · Split levels"
NEW = {
    "Split platforms": "platforms",
    "Level breaks": "breaks",
    "Internal stairs": "connections",
}


def project_xml(folder):
    with ZipFile(folder / "Field.qgz") as archive:
        data = archive.read("Field.qgs")
    assert b"/Users/" not in data and b"/Volumes/" not in data
    xml = ElementTree.fromstring(data)
    assert not {"saveUser", "saveUserFull"} & xml.attrib.keys()
    return xml


def relocate(source, folder):
    original, revised = project_xml(FIELD), project_xml(source)
    layers = {
        node.findtext("layername"): node
        for node in revised.findall("./projectlayers/maplayer")
    }
    assert NEW.keys() <= layers.keys(), NEW.keys() - layers.keys()
    before = original.findall("./projectlayers/maplayer")
    assert len(layers) == len(before) + len(NEW)
    for old in before:
        new = layers[old.findtext("layername")]
        for field in ("id", "datasource"):
            assert new.findtext(field) == old.findtext(field)
        assert [node.get("fieldName") for node in new.findall(".//text-style")] == [
            node.get("fieldName") for node in old.findall(".//text-style")
        ]
    paths = {Path("Field.qgz")}
    for node in layers.values():
        path = node.findtext("datasource").partition("|")[0]
        assert path.startswith("./"), path
        paths.add((source / path).resolve(strict=True).relative_to(source))
    for path in paths:
        (folder / path).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source / path, folder / path)


def verify(folder, split, views):
    project = QgsProject.instance()
    assert project.read(str(folder / "Field.qgz")), project.error()
    tree = project.layerTreeRoot()
    nodes = tree.findLayers()
    for node in nodes:
        layer = node.layer()
        assert layer.isValid() and layer.readOnly(), node.name()
        assert (
            Path(layer.source().partition("|")[0])
            .resolve(strict=True)
            .is_relative_to(folder)
        )
        if node.name() in NEW:
            assert node.parent().name() == THEME and not node.isVisible()
            assert f"layername={NEW[node.name()]}" in layer.source()
            rows = list(layer.getFeatures())
            assert {f["building_id"] for f in rows} == split.keys()
            assert len(rows) == (26 if node.name() == "Split platforms" else 13)
    themes = project.mapThemeCollection()
    presets = project_xml(FIELD).findall("./visibility-presets/visibility-preset")
    assert set(themes.mapThemes()) == {p.get("name") for p in presets}
    for preset in presets:
        name = preset.get("name")
        expected = {item.get("id") for item in preset.findall("./layer[@visible='1']")}
        if name == THEME:
            expected.update(node.layerId() for node in nodes if node.name() in NEW)
        assert {layer.id() for layer in themes.mapThemeVisibleLayers(name)} == expected
        if name == "01 · Market Square":
            assert {node.layerId() for node in nodes if node.isVisible()} == expected
    active = set(themes.mapThemeVisibleLayers(THEME))
    layers = [node.layer() for node in nodes if node.layer() in active]
    extents = {b.name(): b.extent() for b in project.bookmarkManager().bookmarks()}
    bookmarks = {"B-040303-01-04743": THEME, "B-0115-103252": ONVERA}
    pads = project.mapLayersByName("Proposed pads")[0]
    for key, levels in split.items():
        name = bookmarks.get(key)
        if name:
            bounds = extents[name]
        else:
            bounds = (
                next(pads.getFeatures(f"building_id='{key}'")).geometry().boundingBox()
            )
            bounds.grow(4)
        image, labels = render(project, layers, bounds)
        assert f"{levels['internal_risers']} internal risers" in labels, (key, labels)
        for role in ("entry", "rear"):
            level = round(levels[role + "_m"], 2)
            assert f"{role.title()} · {level:g} m" in labels, (key, labels)
        if not name:
            continue
        if views:
            assert image.save(str(views / f"{key}.png"))
        if name == THEME:
            assert {"24 steps", "Door · 128.46 m", "Gate · 132.54 m"} <= labels, labels
        for subject in [*NEW, "Cut and fill"]:
            without = [layer for layer in layers if layer.name() != subject]
            assert render(project, without, bounds)[0] != image, (name, subject)
        print(name, "verified", sorted(labels))
    print(len(split), "split homes rendered with both levels and internal risers")


def main(source, views):
    if views:
        views.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
        folder = Path(directory) / "relocated"
        relocate(source, folder)
        split = json.loads((source / "terraces/terraces.json").read_text())["split"]
        assert len(split) == 13
        app = application(Path(directory) / "profile")
        try:
            verify(folder, split, views)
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
