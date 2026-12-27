"""Audit P2 service counts and render the relocated project without the atlas."""

import argparse
from collections import Counter
from contextlib import closing
import csv
import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import struct
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_project as gis  # noqa: E402

THEMES = (
    "01 · Under five",
    "02 · By age one",
    "03 · Hospital in rain",
    "04 · Primary care",
)
BASE = (
    ("places", "places", "place_id", 415),
    ("communes", "adm3", "commune_code", 66),
    ("districts", "adm2", "district_code", 12),
    ("provinces", "adm1", "province_code", 4),
)


def records(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def controls(folder):
    coverage = {
        r["areaCode"]: r
        for r in records(ROOT / "data/country/registration-coverage.csv")
    }
    places = {
        r["place_id"]: r for r in records(folder / "population/registration/places.csv")
    }
    sites = {r["site_id"]: r for r in records(folder / "directory/sites.csv")}
    placements = {
        r["id"]: r for r in records(ROOT / "data/source/services/placements.csv")
    }
    assert len(placements) == 19
    for key, r in placements.items():
        assert sites[key]["place_id"] == r["settlementId"]
        assert all(
            float(sites[key][f]) == float(r[f]) for f in ("longitude", "latitude")
        )
    assigned = {
        (r["placeId"], r["facilityId"]): int(r["residents"])
        for r in records(ROOT / "data/health/catchments.csv")
    }
    columns = ("age0_4", "under5_registered", "births", "registered_by_one")
    fields = (
        "under5",
        "under5Registered",
        "estimatedBirths",
        "registeredWithinOneYear",
    )
    with closing(
        sqlite3.connect(
            (folder / "Services.gpkg").as_uri() + "?mode=ro&immutable=1", uri=True
        )
    ) as db:
        db.row_factory = sqlite3.Row
        db.execute(
            "ATTACH ? AS g2",
            ((ROOT / "data/reference/solmara.gpkg").as_uri() + "?mode=ro&immutable=1",),
        )
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert not db.execute("pragma foreign_key_check").fetchall()
        for layer, source, key, size in BASE:
            origin = "admin_code" if source != "places" else "place_id"
            rows = list(
                db.execute(
                    f"SELECT a.*, g.geom AS original, g.residents AS n FROM {layer} a LEFT JOIN g2.{source} g ON a.{key}=g.{origin}"
                )
            )
            assert len(rows) == len({r[key] for r in rows}) == size
            for r in rows:
                assert r["geom"] == r["original"] and r["n"] == r["residents"]
                assert (r["edition"], r["reference"]) == ("2026.8-P2", "2026.8-G2")
                control = places[r[key]] if source == "places" else coverage[r[key]]
                assert [r[c] for c in columns] == [
                    int(control[c]) for c in (columns if source == "places" else fields)
                ]
                assert (
                    r["under5_unregistered"]
                    == r["age0_4"] - r["under5_registered"]
                    >= 0
                )
                assert r["missed_by_one"] == r["births"] - r["registered_by_one"] >= 0
            assert [
                sum(r[c] for r in rows)
                for c in (*columns, "residents", "rainy60", "rainy_over60")
            ] == [116312, 105844, 23728, 21402, 1318200, 845416, 472784]
            assert sum(r["assigned_elsewhere"] for r in rows) == sum(
                n for (p, s), n in assigned.items() if sites[s]["place_id"] != p
            )
        assert (
            dict(
                ((p, s), n)
                for p, s, n in db.execute(
                    "select place_id,site_id,residents from assignments"
                )
            )
            == assigned
        )
        assert db.execute("select count(*) from assignments").fetchone()[0] == len(
            assigned
        )
        actual = list(db.execute("select * from sites"))
        assert len(actual) == len(sites) == 283
        assert Counter(r["service"] for r in actual) == dict(
            hospitals=14, healthCentres=102, nursingStations=145, civilOffices=22
        )
        assert Counter(r["position"] for r in actual) == dict(centre=257, entrance=26)
        proxies = {r["stop_id"]: r for r in db.execute("select * from proxies")}
        assert len(proxies) == 187
        assert sum(r["branches"] for r in proxies.values()) == 257
        assert set(proxies) == {
            r["stop_id"] for r in actual if r["position"] == "centre"
        }
        for row in actual:
            src = sites[row["site_id"]]
            assert struct.unpack("<dd", row["geom"][-16:]) == (
                float(src["longitude"]),
                float(src["latitude"]),
            )
            assert row["assigned_residents"] == (
                int(src["assigned_residents"]) if src["assigned_residents"] else None
            )
            assert row["stop_id"] == src["stop_id"]
            if row["position"] == "centre":
                stop = proxies[row["stop_id"]]
                assert not row["door_id"] and row["place_id"] == row["stop_id"]
                assert struct.unpack("<dd", stop["geom"][-16:]) == (
                    float(src["stop_lon"]),
                    float(src["stop_lat"]),
                )
                assert row["site_id"] in stop["site_ids"].split("|")
            else:
                assert (
                    row["door_id"] == src["door_id"]
                    and row["stop_id"] == row["site_id"]
                )
        print(
            "G2 geometry, civil controls, rainy travel, site positions, proxies and assignments pass"
        )


def relocation(folder, views):
    from qgis.core import (
        QgsExpression,
        QgsExpressionContext,
        QgsLayoutExporter,
        QgsLayoutItemLabel,
        QgsProject,
    )

    helpers = runpy.run_path(str(ROOT / "tests/climate_project.py"))
    with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        moved = Path(work).resolve() / "Services offline"
        moved.mkdir()
        for file in ("Services.gpkg", "Services.qgz"):
            shutil.copyfile(folder / file, moved / file)
        with ZipFile(moved / "Services.qgz") as archive:
            xml = archive.read("Services.qgs")
            assert b"/Users/" not in xml and b"/Volumes/" not in xml
            assert (
                not {"saveUser", "saveUserFull"}
                & ElementTree.fromstring(xml).attrib.keys()
            )
        with helpers["application"](moved.parent / "profile"):
            project = QgsProject.instance()
            assert project.read(str(moved / "Services.qgz")), project.error()
            assert project.crs().authid() == "EPSG:32744"
            nodes = project.layerTreeRoot().findLayers()
            themes = project.mapThemeCollection()
            assert set(themes.mapThemes()) == set(THEMES)
            assert {n.layer() for n in nodes if n.isVisible()} == set(
                themes.mapThemeVisibleLayers(THEMES[0])
            )
            tables = set()
            for node in nodes:
                layer = node.layer()
                path, name = layer.source().split("|layername=")
                assert Path(path).resolve() == moved / "Services.gpkg"
                assert layer.isValid() and layer.readOnly() and layer.featureCount()
                table = name.split("|")[0]
                tables.add(table)
                ctx = QgsExpressionContext()
                ctx.setFields(layer.fields())
                display = QgsExpression(layer.displayExpression())
                assert display.prepare(ctx), layer.name()
                renderer = layer.renderer()
                rules = (
                    [
                        QgsExpression(r.filterExpression())
                        for r in renderer.rootRule().children()
                    ]
                    if renderer and renderer.type() == "RuleRenderer"
                    else []
                )
                for rule in rules:
                    assert rule.prepare(ctx)
                for feature in layer.getFeatures():
                    if layer.isSpatial():
                        assert feature.geometry().isGeosValid()
                    ctx.setFeature(feature)
                    assert display.evaluate(ctx) and not display.hasEvalError(), (
                        layer.name()
                    )
                    tip = QgsExpression.replaceExpressionText(
                        layer.mapTipTemplate(), ctx
                    )
                    assert tip and "[%" not in tip, layer.name()
                    if rules:
                        assert sum(q.evaluate(ctx) == 1 for q in rules) == 1, (
                            layer.name()
                        )
            assert tables == {
                "places",
                "communes",
                "districts",
                "provinces",
                "sites",
                "proxies",
                "assignments",
            }
            extents = {
                b.name(): b.extent() for b in project.bookmarkManager().bookmarks()
            }
            images = []
            for theme in THEMES:
                active = themes.mapThemeVisibleLayers(theme)
                layers = [n.layer() for n in nodes if n.layer() in active]
                assert sorted(layer.featureCount() for layer in layers) == sorted(
                    [4, 12, 66, 415, (22, 22, 14, 247)[THEMES.index(theme)]]
                )
                image, labels = helpers["draw"](project, layers, extents["Archipelago"])
                assert image not in images and any("Navaro" in s for s in labels), (
                    labels
                )
                images.append(image)
                _, close = helpers["draw"](project, layers, extents["Orvan"])
                assert any("Orvan" in s for s in close), close
                layout = project.layoutManager().layoutByName(theme)
                assert layout.referenceMap().followVisibilityPresetName() == theme
                labels = [
                    i for i in layout.items() if isinstance(i, QgsLayoutItemLabel)
                ]
                assert all(i.sceneBoundingRect().right() < 82 for i in labels), [
                    (i.text(), i.sceneBoundingRect().right()) for i in labels
                ]
                assert all(
                    not a.sceneBoundingRect().intersects(b.sceneBoundingRect())
                    for j, a in enumerate(labels)
                    for b in labels[j + 1 :]
                )
                page = QgsLayoutExporter(layout).renderPageToImage(0, dpi=110)
                assert not page.isNull()
                if views:
                    views.mkdir(exist_ok=True, parents=True)
                    assert page.save(str(views / f"services-{theme[:2]}.png"))
                print(theme, "relocated, labelled and rendered")


def rejection(folder):
    with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as temp:
        root = Path(temp)
        case = root / "tampered"
        for path in (
            "population/summary.json",
            "population/places.csv",
            "population/schools/places.csv",
            "population/registration/places.csv",
            "population/access/places.csv",
            "population/access/cells.csv",
            "population/areas.csv",
            "population/area_services.csv",
            "directory/summary.json",
            "directory/sites.csv",
            "directory/assignments.csv",
            "directory/access/places.csv",
        ):
            (case / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / path, case / path)
        target = case / "population/area_services.csv"
        rows = records(target)
        next(r for r in rows if r["code"] == "XS")["registered_by_one"] = "0"
        with target.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        try:
            list(gis.layers(case))
        except ValueError as exc:
            assert "XS" in str(exc)
        else:
            raise AssertionError("Stale country control accepted")
        stage = root / "stage"
        stage.mkdir()
        (stage / "Services.qgz").write_text("keep")
        try:
            gis.build(stage)
        except FileExistsError:
            assert (stage / "Services.qgz").read_text() == "keep"
        else:
            raise AssertionError("Existing file was replaced")
        (root / "SHA256SUMS").touch()
        try:
            gis.build(stage)
        except ValueError as exc:
            assert "sealed" in str(exc)
        else:
            raise AssertionError("Sealed parent accepted")
        assert not (stage / "Services.gpkg").exists()
        places = {r["place_id"]: r for r in records(folder / "population/places.csv")}
        sites = records(folder / "directory/sites.csv")
        stops = Counter(r["stop_id"] for r in sites)
        proxy = next(
            r for r in sites if r["position"] == "centre" and stops[r["stop_id"]] == 1
        )
        proxy["stop_lon"] = str(float(proxy["stop_lon"]) + 0.01)
        with (stage / "sites.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=sites[0])
            writer.writeheader()
            writer.writerows(sites)
        try:
            gis.register(stage, places)
        except ValueError as exc:
            assert "proxy" in str(exc)
        else:
            raise AssertionError("Shifted proxy accepted")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--views", type=Path)
    args = parser.parse_args()
    rejection(args.folder)
    controls(args.folder.resolve())
    relocation(args.folder.resolve(), args.views)
