"""Reopen the two-file growth map after relocation and exercise all dates."""

import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

from osgeo import gdal
from qgis.core import QgsFeatureRequest, QgsProject, QgsSettings

from address_project import render

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from growth_project import (  # noqa: E402
    AXES,
    building_periods,
    project_sources,
    street_types,
)
from study_project import application  # noqa: E402

YEARS = (1949, 1979, 1999, 2014, 2026)
PILOTS = {"Marindi", "Orvan", "Marovel", "Navaro", "Eastmere", "Pyr Village"}
VILLAGES = {"Fenyr", "Luryr", "Nor Village", "Talmera", "Peira", "Albrena"}


def classify(records, predicates):
    """SQL and QGIS share these simple field comparisons."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "create table sample (kind text, upgrade_year integer, built_year integer)"
        )
        db.executemany("insert into sample values(?,?,?)", records)
        return [
            [
                label
                for (label, condition) in predicates
                if db.execute(
                    f"select coalesce(({condition}),0) from sample where rowid=?", (i,)
                ).fetchone()[0]
            ]
            for i in range(1, len(records) + 1)
        ]


def boundaries():
    data = Path(__file__).resolve().parents[1] / "data"
    register, pilots = project_sources({"2026.7", "2026.7-A2", "2026.7-H1"})
    assert register == data / "addresses/addresses.gpkg" and len(pilots) == 6
    g2 = {"2026.8", "2026.8-A3", "2026.8-H2", "2026.7-G1"}
    register, national = project_sources(g2)
    assert register == data / "field/addresses/addresses.gpkg"
    assert pilots.items() < national.items() and len(national) == 12
    for invalid in (g2 - {"2026.7-G1"}, (g2 - {"2026.8-A3"}) | {"2026.7-A2"}):
        try:
            project_sources(invalid)
        except ValueError as exc:
            assert "edition" in str(exc)
        else:
            raise AssertionError("Mismatched growth editions accepted")
    buildings = [(None, None, year) for year in (1950, 1979, 1980, 2000, 2014, 2015)]
    assert classify(buildings, building_periods(1979)) == [
        ["1950–1979"],
        ["1950–1979"],
        ["Earlier site"],
        ["Earlier site"],
        ["Earlier site"],
        ["Earlier site"],
    ]
    assert classify(buildings, building_periods(2026)) == [
        ["1950–1979"],
        ["1950–1979"],
        ["1980–1999"],
        ["2000–2014"],
        ["2000–2014"],
        ["2015–2026"],
    ]
    roads = [("lane", 1979, None), ("lane", 1980, None), ("path", None, None)]
    assert classify(roads, street_types(1979)) == [["Lane"], ["Path"], ["Path"]]
    assert classify([("road", None, None), ("trail", None, None)], AXES) == [
        ["Regional road"],
        ["Regional trail"],
    ]


def table(layer):
    return layer.source().split("layername=")[1].split("|")[0]


def verify(folder, db, views):
    national = bool(
        db.execute("select 1 from inputs where edition='2026.8'").fetchone()
    )
    file = folder / "Growth.qgz"
    with ZipFile(file) as archive:
        xml = archive.read("Growth.qgs")
    assert b"/Users/" not in xml and b"/Volumes/" not in xml
    root = ElementTree.fromstring(xml)
    assert not {"saveUser", "saveUserFull"} & root.attrib.keys()
    assert {
        entry.text.split("|")[0]
        for entry in root.findall("./projectlayers/maplayer/datasource")
    } == {"./growth.gpkg"}
    project = QgsProject.instance()
    assert project.read(str(file)), project.error()
    assert project.crs().authid() == "EPSG:32744"
    bookmarks = {
        view.name(): view.extent() for view in project.bookmarkManager().bookmarks()
    }
    assert set(bookmarks) == (PILOTS | VILLAGES | {"Solmara"} if national else PILOTS)
    assert all(v.crs() == project.crs() for v in bookmarks.values())
    assert bookmarks["Marindi"] == project.viewSettings().defaultViewExtent()
    tree = project.layerTreeRoot()
    if national:
        (locator,) = [n for n in tree.findLayers() if table(n.layer()) == "localities"]
        assert locator.parent() == tree and locator.isVisible()
        places = locator.layer()
        assert places.featureCount() == 415
        assert places.isInScaleRange(500000) and not places.isInScaleRange(3500)
        assert bookmarks["Solmara"].contains(places.extent())
        centres = {f["name"]: f.geometry().asPoint() for f in places.getFeatures()}
        for name in PILOTS | VILLAGES:
            assert bookmarks[name].center().distance(centres[name]) < 0.001
    (axes,) = [n for n in tree.findLayers() if table(n.layer()) == "axes"]
    assert axes.parent() == tree and axes.isVisible()
    regional = axes.layer()
    assert not regional.subsetString()
    assert (
        regional.featureCount()
        == db.execute("select count(*) from axes").fetchone()[0]
        > 0
    )
    axis_rules = regional.renderer().rootRule().children()
    assert [(r.label(), r.filterExpression()) for r in axis_rules] == AXES
    assert axis_rules[0].symbol().width() > axis_rules[1].symbol().width()
    selector = tree.findGroup("Settlement year")
    assert selector and selector.isMutuallyExclusive()
    groups = {int(group.name()): group for group in selector.children()}
    assert sorted(groups) == list(YEARS)
    assert groups[2026].isVisible()
    for layer in project.mapLayers().values():
        assert layer.isValid() and layer.readOnly(), layer.name()
        assert Path(layer.source().split("|")[0]) == folder / "growth.gpkg"
        if national and table(layer) not in {"localities", "districts"}:
            assert layer.isInScaleRange(3500) and not layer.isInScaleRange(500000)
    if views:
        views.mkdir(exist_ok=True, parents=True)
    if national:
        layers = [n.layer() for n in tree.findLayers() if n.isVisible()]
        overview = bookmarks.pop("Solmara")
        image, labels = render(project, layers, overview)
        base = next(layer for layer in layers if table(layer) == "districts")
        assert base.featureCount() == 12 and base.isInScaleRange(500000)
        assert (
            image
            != render(project, [layer for layer in layers if layer != base], overview)[
                0
            ]
        )
        assert {"Navaro", "Marindi", "Pyr Village", "Nor Village"} <= labels, labels
        if views:
            assert image.save(str(views / "Solmara.png"))
    old = None
    for year in YEARS:
        group = groups[year]
        group.setItemVisibilityChecked(True)
        assert [y for y in YEARS if groups[y].isVisible()] == [year]
        layers = [n.layer() for n in tree.findLayers() if n.isVisible()]
        expected_tables = {"axes", "lanes", "lots", "structures"}
        if national:
            expected_tables.update({"localities", "districts"})
        assert sorted(map(table, layers)) == sorted(expected_tables)
        for layer in layers:
            name = table(layer)
            if name in {"axes", "localities", "districts"}:
                continue
            expected = db.execute(
                f"select count(*) from {name} where first_year <= ?", (year,)
            ).fetchone()[0]
            actual_count = layer.featureCount()
            assert expected == actual_count > 0, (
                year,
                name,
                expected,
                actual_count,
                layer.subsetString(),
            )
            if national:
                # Check the data QGIS actually supplies as well as the layer count.
                assert layer.geometryType().name == (
                    "Line" if name == "lanes" else "Polygon"
                ), (name, layer.geometryType())
                request = QgsFeatureRequest().setSubsetOfAttributes(
                    ["first_year"], layer.fields()
                )
                dates = [f["first_year"] for f in layer.getFeatures(request)]
                assert len(dates) == expected and max(dates) <= year, (year, name)
            if name in {"lanes", "structures"}:
                rules = layer.renderer().rootRule().children()
                actual = [(rule.label(), rule.filterExpression()) for rule in rules]
                assert actual == (
                    building_periods(year)
                    if name == "structures"
                    else street_types(year)
                )
                conditions = "+".join(f"coalesce(({expr}),0)" for _, expr in actual)
                bad = db.execute(
                    f"select id from {name} where first_year<=? and ({conditions})<>1 limit 1",
                    (year,),
                ).fetchone()
                assert bad is None, (year, name, bad)
        sites = next(layer for layer in layers if table(layer) == "lots")
        for place, bounds in bookmarks.items():
            image, _ = render(project, layers, bounds)
            # A hamlet can have no modelled sites in the earliest snapshot.
            request = QgsFeatureRequest().setFilterRect(bounds).setLimit(1)
            if next(sites.getFeatures(request), None) is None:
                assert year < 2026, place
            else:
                pixels = {
                    image.pixelColor(x, y).name()
                    for x in range(0, image.width(), 9)
                    for y in range(0, image.height(), 9)
                }
                assert len(pixels) > 1, (place, year)
            if place == "Marindi":
                assert image != old, year
                if year == 1949:
                    local = [layer for layer in layers if layer != regional]
                    assert render(project, local, bounds)[0] != image
                old = image
            if views:
                assert image.save(str(views / f"{place}-{year}.png"))
    overlays = [n for n in groups[2026].findLayers() if not n.isVisible()]
    assert sorted(table(n.layer()) for n in overlays) == ["gates", "walks"]
    for node in overlays:
        node.setItemVisibilityChecked(True)
    layers = [n.layer() for n in tree.findLayers() if n.isVisible()]
    assert render(project, layers, bookmarks["Marindi"])[0] != old
    groups[1949].setItemVisibilityChecked(True)
    assert not any(n.isVisible() for n in overlays)
    print(
        f"Growth.qgz reopened with {len(bookmarks)} settlements, "
        "five exclusive snapshots and 2026 access overlays"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--views", type=Path)
    args = parser.parse_args()
    boundaries()
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    with TemporaryDirectory() as work:
        moved = Path(work).resolve() / "Moved growth"
        moved.mkdir()
        for name in ("growth.gpkg", "Growth.qgz"):
            shutil.copyfile(args.folder / name, moved / name)
        profile = moved.parent / "profile"
        app = application(profile)
        try:
            assert Path(QgsSettings().fileName()).resolve().is_relative_to(profile)
            uri = (args.folder / "growth.gpkg").resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                verify(moved, db, args.views)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
