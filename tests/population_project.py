"""Reconcile P1 layers with G2, then open and render only the two relocated files."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import os
import runpy
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
LAYERS = {
    "places": ("places", "place_id", "place_id", 415),
    "communes": ("adm3", "admin_code", "commune_code", 66),
    "districts": ("adm2", "admin_code", "district_code", 12),
    "provinces": ("adm1", "admin_code", "province_code", 4),
}
INPUTS = (
    "places.csv",
    "registration/places.csv",
    "schools/places.csv",
    "access/places.csv",
)
THEMES = ("01 · Children", "02 · Older residents", "03 · Hospital access")


def records(folder):
    places = defaultdict(dict)
    for name in INPUTS:
        with (folder / name).open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        assert len(rows) == len({row["place_id"] for row in rows}) == 415
        for row in rows:
            places[row["place_id"]].update(row)
    assert len(places) == 415
    with (folder / "access/cells.csv").open(newline="", encoding="utf-8") as file:
        cells = list(csv.DictReader(file))
    for key, row in places.items():
        for band, field in (("0-4", "age0_4"), ("65+", "age65_plus")):
            local = [r for r in cells if r["place_id"] == key and r["age_band"] == band]
            assert sum(int(r["residents"]) for r in local) == int(row[field])
            row[f"{field}_rainy_over60"] = str(
                int(row[field]) - sum(int(r["rainy60"]) for r in local)
            )
    return places


def data(reference, folder):
    places = records(folder)
    metrics = {k for k, v in next(iter(places.values())).items() if v.isdigit()} - {
        "urban"
    }
    assert {"age65_plus", "primary_demand", "missed_by_one", "rainy60"} <= metrics
    uri = (folder / "Population.gpkg").resolve().as_uri() + "?immutable=1&mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        source = (
            reference / "solmara.gpkg"
        ).resolve().as_uri() + "?immutable=1&mode=ro"
        db.execute("ATTACH ? AS g2", (source,))
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert not db.execute("pragma foreign_key_check").fetchall()
        assert {
            tuple(row)
            for row in db.execute("select table_name,srs_id from gpkg_contents")
        } == {(k, 4326) for k in LAYERS}
        for layer, (origin, src_id, key, count) in LAYERS.items():
            totals = defaultdict(Counter)
            for place in places.values():
                totals[place[key]].update({k: int(place[k]) for k in metrics})
            assert len(totals) == count
            rows = list(
                db.execute(f"""
                select a.*, b.geom as original, b.residents as baseline from {layer} a
                left join g2.{origin} b on a.{key} = b.{src_id}""")
            )
            assert len(rows) == count
            for row in rows:
                assert row["geom"] and row["geom"] == row["original"]
                assert row["residents"] == row["baseline"]
                assert row["edition"] == "2026.8-P1" and row["reference"] == "2026.8-G2"
                assert row["as_of"] == "2026-01-01"
                assert totals.pop(row[key]) == {k: row[k] for k in metrics}, row[key]
                assert row["rainy_over60"] == row["residents"] - row["rainy60"]
            assert not totals
            assert (
                db.execute(f"select count(*) from rtree_{layer}_geom").fetchone()[0]
                == count
            )
            assert sum(r["residents"] for r in rows) == 1318200
    with ZipFile(folder / "Population.qgz") as project:
        xml = project.read("Population.qgs")
        doc = ElementTree.fromstring(xml)
        assert not {"saveUser", "saveUserFull"} & doc.attrib.keys()
        assert b"/Users/" not in xml and b"/Volumes/" not in xml
        assert {p.text for p in doc.findall("./projectlayers/maplayer/datasource")} == {
            "./Population.gpkg|layername=" + name for name in LAYERS
        }
    print("All 497 geometries and all P1 counts match their sources at four scales")


def views(folder, images):
    helpers = runpy.run_path(str(ROOT / "tests/climate_project.py"))
    application, draw = (helpers[k] for k in ("application", "draw"))
    from qgis.core import (
        QgsExpression,
        QgsExpressionContext,
        QgsProject,
        QgsSettings,
        QgsLayoutExporter,
        QgsLayoutItemLabel,
    )

    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        moved = Path(work).resolve() / "Portable maps"
        moved.mkdir()
        for name in ("Population.gpkg", "Population.qgz"):
            shutil.copyfile(folder / name, moved / name)
        profile = moved.parent / "profile"
        with application(profile):
            assert Path(QgsSettings().fileName()).resolve().is_relative_to(profile)
            project = QgsProject.instance()
            assert project.read(str(moved / "Population.qgz")), project.error()
            assert project.crs().authid() == "EPSG:32744"
            assert "2026.8-P1" in project.title()
            themes = project.mapThemeCollection()
            assert set(themes.mapThemes()) == set(THEMES)
            root = project.layerTreeRoot()
            nodes = root.findLayers()
            initial = {n.layer() for n in nodes if n.isVisible()}
            assert initial == set(themes.mapThemeVisibleLayers(THEMES[0]))
            extents = {
                b.name(): b.extent() for b in project.bookmarkManager().bookmarks()
            }
            assert extents["Archipelago"] == project.viewSettings().defaultViewExtent()
            for node in nodes:
                layer = node.layer()
                path, table = layer.source().split("|layername=")
                assert Path(path).resolve() == moved / "Population.gpkg"
                assert (
                    layer.isValid()
                    and layer.readOnly()
                    and layer.crs().authid() == "EPSG:4326"
                )
                assert layer.featureCount() == LAYERS[table][-1]
                context = QgsExpressionContext()
                context.setFields(layer.fields())
                tests = []
                if table in ("places", "communes"):
                    tests = [
                        QgsExpression(rule.filterExpression())
                        for rule in layer.renderer().rootRule().children()
                    ]
                    assert len(tests) == 4
                display = QgsExpression(layer.displayExpression())
                for expr in (display, *tests):
                    assert expr.prepare(context), expr.expression()
                for feature in layer.getFeatures():
                    assert feature.geometry().isGeosValid()
                    context.setFeature(feature)
                    assert display.evaluate(context) and not display.hasEvalError()
                    if tests:
                        assert sum(expr.evaluate(context) == 1 for expr in tests) == 1
                    tip = QgsExpression.replaceExpressionText(
                        layer.mapTipTemplate(), context
                    )
                    assert feature["name"] in tip and "[%" not in tip and "older" in tip
            rendered = []
            for theme in THEMES:
                active = set(themes.mapThemeVisibleLayers(theme))
                layers = [n.layer() for n in nodes if n.layer() in active]
                assert len(layers) == 4
                image, labels = draw(project, layers, extents["Archipelago"])
                assert labels and any("Navaro" in s for s in labels), labels
                assert image not in rendered
                rendered.append(image)
                _, close = draw(project, layers, extents["Orvan"])
                assert any("Orvan" in s for s in close), close
                layout = project.layoutManager().layoutByName(theme)
                assert (
                    layout
                    and layout.referenceMap().followVisibilityPresetName() == theme
                )
                captions = [
                    i for i in layout.items() if isinstance(i, QgsLayoutItemLabel)
                ]
                assert all(i.sceneBoundingRect().right() < 82 for i in captions)
                assert any("POPULATION" in i.text() for i in captions)
                assert any(
                    "commune" in i.text() and "place" in i.text() for i in captions
                )
                assert all(
                    not a.sceneBoundingRect().intersects(b.sceneBoundingRect())
                    for j, a in enumerate(captions)
                    for b in captions[j + 1 :]
                )
                page = QgsLayoutExporter(layout).renderPageToImage(0, dpi=110)
                assert not page.isNull()
                if images:
                    images.mkdir(parents=True, exist_ok=True)
                    assert page.save(str(images / f"population-{theme[:2]}.png"))
                print(theme, "relocated, rendered, labelled and print layout checked")


def rejection(reference, folder):
    sys.path.insert(0, str(ROOT / "scripts"))
    import population_project

    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        stage = Path(work)
        for name in (*INPUTS, "access/cells.csv"):
            (stage / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(folder / name, stage / name)
        file = stage / "access/places.csv"
        lines = file.read_text().splitlines()
        bad = lines[1].split(",")
        bad[1] = "-1"
        for defect, reason in [
            (lines[:-1], "place_id"),
            (lines + [lines[-1]], "place_id"),
            ([lines[0], ",".join(bad), *lines[2:]], "residents"),
        ]:
            file.write_text("\n".join(defect) + "\n")
            try:
                population_project.build(reference, stage)
            except ValueError as exc:
                assert reason in str(exc), exc
            else:
                raise AssertionError(f"Accepted bad access input: {reason}")
            assert not list(stage.glob("Population.*"))
        file.write_text("\n".join(lines) + "\n")
        cells = stage / "access/cells.csv"
        lines = cells.read_text().splitlines()
        cells.write_text("\n".join(lines + [lines[1]]) + "\n")
        try:
            population_project.build(reference, stage)
        except ValueError as exc:
            assert "access cell" in str(exc), exc
        else:
            raise AssertionError("Accepted duplicate age and route overlap")
        cells.write_text("\n".join(lines) + "\n")
        bad_ref = stage / "reference"
        bad_ref.mkdir()
        shutil.copyfile(reference / "SHA256SUMS", bad_ref / "SHA256SUMS")
        (bad_ref / "solmara.gpkg").write_bytes(b"wrong edition")
        try:
            population_project.build(bad_ref, stage)
        except ValueError as exc:
            assert "solmara.gpkg" in str(exc), exc
        else:
            raise AssertionError("Accepted mismatched geography")
        existing = stage / "Population.qgz"
        existing.write_bytes(b"existing")
        try:
            population_project.build(reference, stage)
        except FileExistsError:
            assert existing.read_bytes() == b"existing"
            assert not (stage / "Population.gpkg").exists()
        else:
            raise AssertionError("Overwrote an existing project")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--reference", type=Path, default=ROOT / "data/reference")
    cli.add_argument("--views", type=Path)
    cli.add_argument("--data-only", action="store_true")
    args = cli.parse_args()
    rejection(args.reference, args.folder)
    data(args.reference, args.folder)
    if not args.data_only:
        views(args.folder, args.views)
