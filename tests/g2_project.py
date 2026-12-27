"""Check the G2 field project against A4 and render four relocated bookmarks."""

import argparse
from contextlib import closing
import csv
import json
import os
from pathlib import Path
import shutil
import tempfile

from osgeo import gdal
from qgis.core import QgsProject

from hillside_project import FIELD, THEME, ONVERA, application, project_xml, render
from address_build import geom
from national_catalog import read

MARKET = "01 · Market Square"
ULMOR = "03 · Ulmor · Drying racks"


def relocate(source, folder):
    xml = project_xml(source)
    names = {node.text for node in xml.findall("./projectlayers/maplayer/layername")}
    assert "Remaining A4 plan" in names and "Remaining A3 plan" not in names, names
    paths = {Path("Field.qgz")}
    for node in xml.findall("./projectlayers/maplayer/datasource"):
        path = node.text.partition("|")[0]
        assert path.startswith("./"), path
        paths.add((source / path).resolve(strict=True).relative_to(source))
    for path in paths:
        (folder / path).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source / path, folder / path)


def verify_data(source, folder):
    for name in ("landmark_changes.csv", "direction_changes.csv", "landmarks.json"):
        assert (source / "landmarks" / name).read_bytes() == (
            FIELD / "landmarks" / name
        ).read_bytes()
    with closing(read(folder / "addresses/addresses.gpkg")) as db:
        db.execute("ATTACH ? AS m", (str(folder / "landmarks/landmarks.gpkg"),))
        db.execute("ATTACH ? AS w", (str(folder / "walks/market_joins.gpkg"),))
        db.execute("ATTACH ? AS net", (str(folder / "market/market.gpkg"),))
        assert db.execute("SELECT parent FROM edition").fetchall() == [("2026.8-G2",)]
        assert db.execute("""SELECT count(*) FROM m.landmarks l JOIN landmarks a
            ON a.id=l.landmark_id AND a.geom=l.geom AND a.name=l.name
            AND a.place_id=l.place_id""").fetchone() == (72,)
        assert db.execute("""SELECT count(DISTINCT r.door_id) FROM m.directions r
            JOIN doors d ON d.id=r.door_id AND d.geom=r.geom AND d.place_id=r.place_id AND d.label=r.label
            JOIN address_aliases a ON a.door_id=d.id AND a.label=r.previous AND a.kind='alternate'
            JOIN m.landmarks l ON l.landmark_id=r.landmark_id AND l.place_id=d.place_id
            WHERE d.label LIKE '% of ' || l.name""").fetchone() == (884,)
        with (source / "walks/market_joins.csv").open(newline="") as stream:
            rows = {r["walk_id"]: r for r in csv.DictReader(stream)}
        assert len(rows) == 10
        for (
            key,
            contact,
            approach,
            suffix,
            plan,
            edge,
            fraction,
            residents,
        ) in db.execute("""
            SELECT j.walk_id,j.geom,p.geom,s.geom,a.geom,e.geom,j.fraction,j.residents
            FROM w.joins j JOIN w.approaches p USING(walk_id)
            LEFT JOIN w.suffixes s USING(walk_id)
            JOIN walks a ON a.id=j.walk_id AND a.door_id=j.door_id
            JOIN net.net_edges e ON e.id=j.edge_id"""):
            row = rows.pop(key)
            point, path, original = map(geom, (contact, approach, plan))
            assert (
                point.distance(geom(edge).interpolate(fraction, normalized=True))
                < 0.001
            )
            assert residents == int(row["residents"])
            assert (
                path.coords[0] == original.coords[0]
                and path.coords[-1] == point.coords[0]
            )
            assert abs(path.length - float(row["effective_m"])) < 0.0001
            if suffix:
                tail = geom(suffix)
                assert (
                    tail.coords[0] == point.coords[0]
                    and tail.coords[-1] == original.coords[-1]
                )
                assert abs(path.length + tail.length - original.length) < 1e-6
        assert not rows
        assert db.execute("SELECT count(*) FROM w.suffixes").fetchone() == (9,)


def verify_views(folder, split, views):
    project = QgsProject.instance()
    assert project.read(str(folder / "Field.qgz")), project.error()
    assert "2026.8-G2" in project.title()
    assert "2026.8-A4" in project.metadata().abstract()
    nodes = project.layerTreeRoot().findLayers()
    for node in nodes:
        layer = node.layer()
        assert layer.isValid() and layer.readOnly() and layer.featureCount() > 0, (
            node.name()
        )
        assert (
            Path(layer.source().partition("|")[0])
            .resolve(strict=True)
            .is_relative_to(folder)
        )
    themes = project.mapThemeCollection()
    extents = {b.name(): b.extent() for b in project.bookmarkManager().bookmarks()}
    assert set(themes.mapThemes()) == {MARKET, THEME, ULMOR}
    assert set(extents) == {MARKET, THEME, ONVERA, ULMOR}
    for theme, bookmark, expected in (
        (MARKET, MARKET, {"Market Hall", "ATM"}),
        (ULMOR, ULMOR, {"The drying racks"}),
        (
            THEME,
            THEME,
            {"24 steps", "14 internal risers", "Door · 128.46 m", "Gate · 132.54 m"},
        ),
        (THEME, ONVERA, {"15 internal risers", "Rear · 201.34 m"}),
    ):
        active = set(themes.mapThemeVisibleLayers(theme))
        layers = [node.layer() for node in nodes if node.layer() in active]
        if theme == MARKET:
            assert active == {node.layer() for node in nodes if node.isVisible()}
        image, labels = render(project, layers, extents[bookmark])
        assert expected <= labels, (bookmark, labels)
        if theme == MARKET:
            assert {"73.2 s saved in rain", "17.3 s saved in rain"} <= labels, labels
            assert all("109 residents" not in label for label in labels)
        if views:
            name = {
                MARKET: "market",
                ULMOR: "ulmor",
                THEME: "alvindi",
                ONVERA: "onvera",
            }
            assert image.save(str(views / f"g2-{name[bookmark]}.png"))
        print(bookmark, "verified")
    for title in ("Internal stairs", "Split platforms", "Level breaks"):
        layer = project.mapLayersByName(title)[0]
        assert {f["building_id"] for f in layer.getFeatures()} == split.keys()
        assert layer in themes.mapThemeVisibleLayers(THEME) and len(split) == 13
        assert layer not in themes.mapThemeVisibleLayers(MARKET)
        assert layer not in themes.mapThemeVisibleLayers(ULMOR)


def main(source, views):
    if views:
        views.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
        folder = Path(directory) / "relocated"
        relocate(source, folder)
        verify_data(source, folder)
        split = json.loads((source / "terraces/terraces.json").read_text())["split"]
        app = application(Path(directory) / "profile")
        try:
            verify_views(folder, split, views)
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
