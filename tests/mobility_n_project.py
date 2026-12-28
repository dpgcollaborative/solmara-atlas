"""Move M2 to a clean directory, verify the terrain index, render and inspect both layouts."""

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
from qgis.core import Qgis, QgsExpression, QgsFeatureRequest, QgsProject
from field_project import application, geom, render

PROJECT = "Mobility.qgz"
PHASES = {"01 · Baseline": 1, "02 · Proposed": 2}
PLACES = {"Orvan", "Tamva", "Arnyr", "Marindi", "Navaro", "Pyr Village"}
ROOT = Path(__file__).resolve().parents[1]


def relocate(source, folder):
    with ZipFile(source / PROJECT) as archive:
        xml = archive.read("Mobility.qgs")
    assert not any(
        token in xml
        for token in (b"/Users/", b"/Volumes/", b"/private/", b"/tmp/", b"file:///")
    )
    tree = ElementTree.fromstring(xml)
    assert not {"saveUser", "saveUserFull"} & tree.attrib.keys()
    paths = {
        i.text.partition("|")[0]
        for i in tree.findall("./projectlayers/maplayer/datasource")
    }
    assert paths == {
        "./terrain/context.vrt",
        "./terrain/islands.geojson",
        "./mobility.gpkg",
    }, paths
    raster = ElementTree.parse(source / "terrain/context.vrt")
    files = raster.findall(".//SourceFilename")
    assert len(files) == 415
    assert all(
        f.get("relativeToVRT") == "1" and Path(f.text).name == f.text for f in files
    )
    assert {f.text for f in files} == {
        p.name for p in (source / "terrain").glob("*.tif")
    }
    (folder / "terrain").mkdir(parents=True)
    for path in [PROJECT, *paths, *(f"terrain/{f.text}" for f in files)]:
        shutil.copyfile(source / path, folder / path)


def references(folder):
    with closing(
        sqlite3.connect((folder / "mobility.gpkg").as_uri() + "?mode=ro", uri=True)
    ) as db:
        assert db.execute(
            "select count(*),sum(households),sum(residents) from doors"
        ).fetchone() == (252263, 313233, 1318200)
        assert db.execute(
            "select count(*),count(distinct place_id) from destinations"
        ).fetchone() == (830, 415)
        counts = dict(db.execute("select phase,count(*) from links group by phase"))
        assert set(counts) == {0, 1, 2}
        assert db.execute("""SELECT count(*) FROM (
            SELECT place_id FROM destinations GROUP BY place_id
            HAVING count(*)!=2 OR min(target_index)!=0 OR max(target_index)!=1
        )""").fetchone() == (0,)
        # Orvan adds a bypass and keeps its original stair in both layouts.
        assert db.execute(
            "SELECT count(DISTINCT place_id) FROM links WHERE phase=2"
        ).fetchone() == (415,)
        assert db.execute("""SELECT place_id FROM links GROUP BY place_id
            HAVING sum(phase=1)=0""").fetchall() == [("ST-0904",)]
        # Every physical flight joins one and only one link. Raised
        # thresholds remain one-step links, not an array of physical treads.
        flights = db.execute(
            """SELECT count(*),sum(steps) FROM links WHERE kind='stairs'"""
        ).fetchone()
        assert (
            flights
            == db.execute("""SELECT count(DISTINCT l.id), count(*)
            FROM step_edges s JOIN links l USING(place_id,edge_index)
            WHERE l.kind='stairs' AND l.source_id=s.lane_id AND l.steps=s.steps
            AND l.phase=s.phase AND l.width_m=s.width_m AND s.top_m>s.base_m""").fetchone()
        )
        assert flights[1] == db.execute("SELECT count(*) FROM step_edges").fetchone()[0]
        for table in ("links", "doors", "destinations", "step_edges", "landings"):
            assert (
                db.execute(f"SELECT count(*) FROM {table}").fetchone()
                == db.execute(f"SELECT count(*) FROM rtree_{table}_geom").fetchone()
            )
        survey = ROOT / "data/reference/terraces/terraces.gpkg"
        db.execute("attach ? as s1", (survey.as_uri() + "?mode=ro",))
        stepped = dict(
            db.execute("select door_id,geom from s1.approaches where steps>0")
        )
        assert len(stepped) == 12
        for door, raw in stepped.items():
            path = list(geom(raw).coords)
            rises = sorted(
                (min(a[2], b[2]), max(a[2], b[2]), a[0], a[1])
                for a, b in zip(path, path[1:])
                if a[:2] == b[:2]
            )
            actual = db.execute(
                "select base_m,top_m,geom from step_edges where lane_id=? order by step_no",
                (door,),
            ).fetchall()
            assert len(actual) == len(rises) > 0, door
            for (lo, hi, x, y), (z0, z1, blob) in zip(rises, actual, strict=True):
                centre = geom(blob).centroid
                assert (
                    max(
                        abs(centre.x - x), abs(centre.y - y), abs(lo - z0), abs(hi - z1)
                    )
                    < 0.005
                ), door
            n = db.execute(
                "select count(*) from landings where lane_id=?", (door,)
            ).fetchone()[0]
            assert n == 2 + (len(actual) > 12), door
        return counts, stepped


def verify(folder, views):
    counts, stepped = references(folder)
    project = QgsProject.instance()
    assert project.read(str(folder / PROJECT)), project.error()
    assert project.crs().authid() == "EPSG:32744"
    nodes = project.layerTreeRoot().findLayers()
    for node in nodes:
        layer = node.layer()
        expected = "EPSG:4326" if layer.name() == "Island outlines" else "EPSG:32744"
        assert layer.isValid() and layer.crs().authid() == expected, node.name()
        if layer.name() == "Island outlines":
            assert layer.featureCount() == 3
        assert (
            Path(layer.source().partition("|")[0])
            .resolve(strict=True)
            .is_relative_to(folder)
        )
        if layer.providerType() == "ogr":
            assert layer.readOnly(), node.name()
            if layer.labelsEnabled():
                expression = QgsExpression(layer.labeling().settings().fieldName)
                assert not expression.hasParserError(), expression.parserErrorString()
    bookmarks = project.bookmarkManager().bookmarks()
    pilots = {
        b.name().split(" · ")[0]: b.extent()
        for b in bookmarks
        if b.group() == "01 · Pilot works"
    }
    sites = {
        b.name().split(" · ")[-1]: b.extent()
        for b in bookmarks
        if b.group() == "02 · Terrace steps"
    }
    local = [b for b in bookmarks if b.group().startswith("Places · ")]
    works = [b for b in bookmarks if b.group().startswith("Works · ")]
    assert len(bookmarks) == 843
    assert len({b.name() for b in works}) == 409
    assert len({b.name() for b in local}) == 415
    assert pilots.keys() == PLACES and sites.keys() == stepped.keys()
    assert project.viewSettings().defaultViewExtent() == pilots["Orvan"]
    collection = project.mapThemeCollection()
    assert set(collection.mapThemes()) == PHASES.keys()
    initial = {n.layer() for n in nodes if n.isVisible()}
    baseline = {}
    for theme, phase in PHASES.items():
        visible = set(collection.mapThemeVisibleLayers(theme))
        if phase == 1:
            assert visible == initial
        ordered = [n.layer() for n in nodes if n.layer() in visible]
        (links,) = [layer for layer in ordered if layer.name() in PHASES]
        assert links.name() == theme and links.subsetString() == f"phase IN (0,{phase})"
        # For large tables featureCount can report the unfiltered provider total.
        request = QgsFeatureRequest().setFlags(Qgis.FeatureRequestFlag.NoGeometry)
        request.setSubsetOfAttributes(["phase"], links.fields())
        actual = [0, 0, 0]
        for feature in links.getFeatures(request):
            actual[feature["phase"]] += 1
        assert actual == [
            counts[0],
            counts[1] if phase == 1 else 0,
            counts[2] if phase == 2 else 0,
        ], actual

        def preview(name, extent):
            image, text = render(project, ordered, extent)
            if views:
                assert image.save(str(views / f"{name}-{phase}.png"))
            return image, text

        for place, extent in pilots.items():
            image, text = preview(place, extent)
            if phase == 1:
                baseline[place] = image
            else:
                assert image != baseline[place], place
            if place == "Orvan":
                assert any("6 risers" in t for t in text), text
            if place in {"Marindi", "Arnyr", "Navaro", "Pyr Village"}:
                assert any("wide" in t for t in text), (place, text)
        example, _ = preview("Proposed", works[0].extent())
        if phase == 2:
            assert example != baseline["Proposed"]
        if phase == 1:
            baseline["Proposed"] = example
            for door, extent in sites.items():
                image, text = preview(door, extent)
                assert any("risers" in t for t in text), (door, text)
                without = [
                    layer
                    for layer in ordered
                    if "layername=step_edges" not in layer.source()
                ]
                assert image != render(project, without, extent)[0], door
            (national,) = [b for b in bookmarks if b.name() == "Solmara"]
            view, text = preview("Solmara", national.extent())
            assert len(text) >= 6
            assert (
                view
                != render(
                    project,
                    [
                        layer
                        for layer in ordered
                        if layer.name() == "Primary destinations"
                    ],
                    national.extent(),
                )[0]
            )
            assert preview("Local", local[0].extent())[1]
        print(
            theme,
            len(pilots) + 1,
            "comparisons",
            len(sites) if phase == 1 else 0,
            "S1 views",
            len(local),
            "settlement bookmarks",
            flush=True,
        )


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
