"""Audit history against the CSVs and draw local and national views after relocation."""

import argparse
from collections import Counter
from contextlib import closing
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

from qgis.core import (
    QgsExpression,
    QgsExpressionContext,
    QgsLayoutExporter,
    QgsLayoutItemLabel,
    QgsProject,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from infrastructure_history_model import read  # noqa: E402
from infrastructure_history_gis import build  # noqa: E402

THEMES = (
    "01 · Opening years",
    "02 · First reports",
    "03 · Revised reports",
    "04 · Monthly returns",
    "05 · Case sites",
)


def controls(folder):
    assert {f.name for f in (folder / "gis").iterdir()} == {
        "History.gpkg",
        "History.qgz",
    }

    def uri(path):
        return path.resolve().as_uri() + "?mode=ro&immutable=1"

    with closing(sqlite3.connect(uri(folder / "gis/History.gpkg"), uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute(
            "ATTACH ? AS g2", (uri(ROOT / "data/reference/addresses/addresses.gpkg"),)
        )
        db.execute("ATTACH ? AS p2", (uri(ROOT / "data/reconciled/Services.gpkg"),))
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert not db.execute("pragma foreign_key_check").fetchall()
        assert (
            db.execute(
                "select count(*) from districts join p2.districts using(district_code,geom)"
            ).fetchone()[0]
            == 12
        )
        for table in ("changes", "facilities", "cyclone_returns"):
            expected = read(folder / f"{table}.csv")
            actual = db.execute(f"SELECT * FROM {table} ORDER BY fid").fetchall()
            assert len(actual) == len(expected)
            for record, row in zip(expected, actual, strict=True):
                assert record == {
                    k: "" if row[k] is None else str(row[k]) for k in record
                }
        assert (
            db.execute(
                "select data_type from gpkg_contents where table_name='changes'"
            ).fetchone()[0]
            == "attributes"
        )
        assert (
            db.execute("select count(*) from changes where site_id is null").fetchone()[
                0
            ]
            >= 2
        )
        changes = {r["key"]: r for r in db.execute("select * from changes")}
        assert changes["MA-011"]["replaces"] == "MA-010"
        assert changes["CY-013"]["replaces"] == "CY-012"
        sites = {r["site_id"]: r for r in read(folder / "sites.csv") if r["door_id"]}
        doors = db.execute(
            "select a.*, b.geom as original from case_doors a join g2.doors b on a.door_id=b.id and a.site_id=b.site_id"
        ).fetchall()
        assert (
            len(doors) == len(sites) and {r["site_id"] for r in doors} == sites.keys()
        )
        for door in doors:
            assert door["geom"] == door["original"]
            expected = (
                changes["CY-001"]
                if door["site_id"] == "SC-006"
                else sites[door["site_id"]]
            )
            assert door["door_id"] == expected["door_id"]
            if door["site_id"] == "SC-006":
                assert door["access_point"] == "shelter"
        directory = {
            r["site_id"]: r for r in read(ROOT / "data/reconciled/directory/sites.csv")
        }
        facilities = db.execute("select * from facilities").fetchall()
        assert (
            len(facilities) == 261
            and sum(r["position"] == "entrance" for r in facilities) == 15
        )
        for row in facilities:
            src = directory[row["site_id"]]
            assert row["opening_year"] == int(src["opening_year"])
            xy = (
                ("door_lon", "door_lat")
                if src["door_id"]
                else ("longitude", "latitude")
            )
            assert struct.unpack("<dd", row["geom"][-16:]) == tuple(
                float(src[k]) for k in xy
            )
        weekly = db.execute(
            "select * from cyclone_returns join facilities using(site_id, geom)"
        ).fetchall()
        assert len(weekly) == 18
        for day in ("2025-02-14", "2025-03-10", "2025-03-31"):
            rows = [r for r in weekly if r["recorded"] == day]
            assert (
                len(rows) == 6
                and sum(r["weekly_return"] == "outstanding" for r in rows) == 5
            )
            tamor = next(r for r in rows if r["site_id"] == "HF-173")
            assert tamor["service_key"] == (
                "CY-012" if day == "2025-02-14" else "CY-013"
            )
            assert all(not r["received"] or r["received"] <= day for r in rows)
        assert Counter(r["monthly_return"] for r in rows) == {
            "on_time": 3,
            "late": 2,
            "outstanding": 1,
        }


def relocation(folder, views):
    helpers = runpy.run_path(str(ROOT / "tests/climate_project.py"))
    with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        moved = Path(work).resolve() / "History offline"
        moved.mkdir()
        for name in ("History.gpkg", "History.qgz"):
            shutil.copyfile(folder / "gis" / name, moved / name)
        with ZipFile(moved / "History.qgz") as archive:
            xml = archive.read("History.qgs")
            assert (
                b"/Users/" not in xml
                and b"/Volumes/" not in xml
                and b"/private/" not in xml
            )
            assert (
                not {"saveUser", "saveUserFull"}
                & ElementTree.fromstring(xml).attrib.keys()
            )
        with helpers["application"](moved.parent / "profile"):
            project = QgsProject.instance()
            assert project.read(str(moved / "History.qgz")), project.error()
            themes = project.mapThemeCollection()
            assert set(themes.mapThemes()) == set(THEMES)
            assert project.crs().authid() == "EPSG:32744"
            relation = project.relationManager().relation("site_changes")
            assert relation.isValid()
            changes = read(folder / "changes.csv")
            for site in relation.referencedLayer().getFeatures():
                keys = {f["key"] for f in relation.getRelatedFeatures(site)}
                assert keys and keys == {
                    r["key"] for r in changes if r["site_id"] == site["site_id"]
                }
            nodes = project.layerTreeRoot().findLayers()
            assert {n.layer() for n in nodes if n.isVisible()} == set(
                themes.mapThemeVisibleLayers(THEMES[0])
            )
            for node in nodes:
                layer = node.layer()
                assert layer.isValid() and layer.readOnly() and layer.featureCount()
                assert (
                    Path(layer.source().split("|")[0]).resolve()
                    == moved / "History.gpkg"
                )
                context = QgsExpressionContext()
                context.setFields(layer.fields())
                display = QgsExpression(layer.displayExpression())
                assert display.prepare(context), layer.name()
                renderer = layer.renderer()
                rules = (
                    [
                        QgsExpression(rule.filterExpression())
                        for rule in renderer.rootRule().children()
                    ]
                    if renderer and renderer.type() == "RuleRenderer"
                    else []
                )
                for f in layer.getFeatures():
                    context.setFeature(f)
                    assert display.evaluate(context) and not display.hasEvalError(), (
                        layer.name()
                    )
                    assert "[%" not in QgsExpression.replaceExpressionText(
                        layer.mapTipTemplate(), context
                    )
                    if rules:
                        assert sum(r.evaluate(context) == 1 for r in rules) == 1, (
                            layer.name()
                        )
            bounds = {
                b.name(): b.extent() for b in project.bookmarkManager().bookmarks()
            }
            images = []
            for theme in THEMES:
                active = themes.mapThemeVisibleLayers(theme)
                layers = [n.layer() for n in nodes if n.layer() in active]
                local = theme == THEMES[-1]
                areas = (
                    ["Marindi", "Marindi Market", "Pyr Village", "Carrowen Harbour"]
                    if local
                    else ["Solmara" if theme == THEMES[0] else "Cyclone"]
                )
                for area in areas:
                    image, labels = helpers["draw"](project, layers, bounds[area])
                    assert image not in images and labels, (theme, area, labels)
                    images.append(image)
                    if local:
                        assert any(area.split()[0] in s for s in labels), labels
                        if area == "Marindi Market":
                            assert {
                                "Marindi Market Hall",
                                "Marindi Market Hall ATM",
                            } <= labels
                    elif area == "Cyclone":
                        assert any("Tamor" in s for s in labels), labels
                        assert any("11 Feb" in s for s in labels), labels
                    if not local:
                        layout = project.layoutManager().layoutByName(theme)
                        assert (
                            layout.referenceMap().followVisibilityPresetName() == theme
                        )
                        items = [
                            i.sceneBoundingRect()
                            for i in layout.items()
                            if isinstance(i, QgsLayoutItemLabel)
                        ]
                        assert all(
                            a.right() < 82
                            and not any(a.intersects(b) for b in items[i + 1 :])
                            for i, a in enumerate(items)
                        ), theme
                        image = QgsLayoutExporter(layout).renderPageToImage(0, dpi=110)
                        assert not image.isNull()
                    if views:
                        views.mkdir(exist_ok=True, parents=True)
                        assert image.save(
                            str(views / f"history-{theme[:2]}-{area}.png")
                        )
                    print(theme, area, "relocated, labelled and rendered")


def rejection():
    with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        sample = Path(work)
        (sample / "facilities.csv").write_text("stale")
        try:
            build(sample)
        except ValueError as exc:
            assert "Stale history input facilities.csv" in str(exc)
        else:
            raise AssertionError("Stale facilities accepted")
        (sample / "gis").mkdir()
        try:
            build(sample)
        except FileExistsError:
            assert not list((sample / "gis").iterdir())
        else:
            raise AssertionError("Existing output accepted")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--views", type=Path)
    args = cli.parse_args()
    rejection()
    controls(args.folder)
    relocation(args.folder, args.views)
