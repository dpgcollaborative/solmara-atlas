"""Check the G2 cartography adapter against a modified copy of the field model."""

from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from osgeo import ogr
import shapely as sh
from shapely.affinity import translate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import g2_cartography as chart  # noqa: E402
import map_view  # noqa: E402
import national_catalog as nc  # noqa: E402
import national_explorer  # noqa: E402

FIELD = ROOT / "data/field"
REFERENCE = ROOT / "data/reference"
VERSION = "2026.8-G2"


def payload(path, key="data"):
    text = path.read_text()
    return json.loads(
        text.split(f'id="{key}"', 1)[1].split(">", 1)[1].split("</script>", 1)[0]
    )


def fixture(folder):
    folder.mkdir()
    for name in ("solmara.gpkg", "planning.json", "Crossings.html"):
        shutil.copyfile(FIELD / name, folder / name)
    for name in ("basemaps", "studies"):
        shutil.copytree(FIELD / name, folder / name)
    nc.write(
        folder / "summary.json",
        json.loads((FIELD / "summary.json").read_text()) | {"release": VERSION},
    )
    package = folder / "solmara.gpkg"
    with closing(sqlite3.connect(package)) as db, db:
        db.execute(
            "INSERT INTO model_releases(id,parent) VALUES(?, '2026.8')", (VERSION,)
        )
        db.execute(
            "UPDATE care_access SET accessmod_minutes=59.123 WHERE place_id='ST-0904' AND layout='named' AND scenario='rainy_drive'"
        )
        db.execute(
            "UPDATE walk_access SET minutes=5 WHERE place_id='ST-0904' AND season='rainy'"
        )
    with ogr.Open(str(package), 1) as db:
        with ogr.Open(str(REFERENCE / "solmara.gpkg")) as reference:
            db.CopyLayer(reference.GetLayerByName("home_access"), "home_access")
        buildings = db.GetLayerByName("buildings")
        f = buildings.GetNextFeature()
        moved = translate(sh.from_wkb(bytes(f.geometry().ExportToWkb())), xoff=25)
        f.SetGeometry(ogr.CreateGeometryFromWkb(moved.wkb))
        buildings.SetFeature(f)
    # Exercise the actual hand-off from the national access exporter.
    export = folder.parent / "export"
    export.mkdir()
    for target, source in (
        ("national.gpkg", package),
        ("planning.json", folder / "planning.json"),
        ("elevation_100m.tif", folder / "basemaps/elevation_100m.tif"),
    ):
        (export / target).symlink_to(source)
    national_explorer.build(export)
    shutil.copyfile(export / "Access.html", folder / "Access.html")


class Cartography(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.folder = Path(work.name) / "reference"
        cls.out = cls.folder / "cartography"
        fixture(cls.folder)
        cls.audit = chart.build(cls.folder)

    def test_numeric_results_and_ferry_tracks_survive_refined_drawing(self):
        raw = payload(self.folder / "Simulations.html")
        shown = payload(self.out / "Simulations.html")
        self.assertEqual(raw["release"], VERSION)
        self.assertEqual(
            raw["places"]["ST-0904"]["care"]["named/rainy_drive"][0], 59.123
        )
        with ogr.Open(str(self.out / "chart.gpkg")) as db:
            drawn = map_view.study_paths(db)
        drawn["roads"].append(raw["roads"][-1])
        self.assertEqual(shown, raw | drawn)
        self.assertNotIn(
            "original 2026.7 inputs", (self.out / "Simulations.html").read_text()
        )

    def test_revised_sample_roofs_and_unchanged_regional_routes(self):
        shown = payload(self.out / "Linework.html")
        original = payload(FIELD / "cartography/Linework.html")
        self.assertTrue(shown["roofs"] != original["roofs"])
        for view, old in zip(shown["maps"], original["maps"], strict=True):
            self.assertEqual(view, old | {"roads": view["roads"]})
        with ogr.Open(str(self.folder / "solmara.gpkg")) as db:
            roofs = map_view.read(db, "buildings", False)[1]
        tiles = {(x, y): paths for x, y, paths in shown["roofs"]}
        x, y = map_view.xy(roofs[0].centroid)
        self.assertIn(
            map_view.path(roofs[0]), tiles[x // 2000 * 2000, y // 2000 * 2000]
        )
        self.assertEqual(
            sum(p.count("M") for p in tiles.values()),
            sum(map_view.path(g).count("M") for g in roofs),
        )

    def test_weighted_walks_and_crossing_results(self):
        page = self.folder / "Access.html"
        place = payload(page, "model")["places"]["ST-0904"]
        self.assertEqual(place["rainy"], [place["residents"]] * 3 + [0])
        self.assertIn("16,326", page.read_text())
        self.assertIn("settlement stop", page.read_text())
        original = payload(FIELD / "Crossings.html", "atlas")
        current = payload(self.folder / "Crossings.html", "atlas")
        self.assertEqual(
            current, original | {"version": VERSION, "roads": current["roads"]}
        )
        self.assertEqual(current["roads"].count("M"), original["roads"].count("M") - 2)
        for name in (
            "Access.html",
            "Crossings.html",
            "Simulations.html",
            "cartography/Linework.html",
            "cartography/Simulations.html",
        ):
            self.assertIn(VERSION, (self.folder / name).read_text())

    def test_household_approaches_follow_a4_walks(self):
        with ogr.Open(str(self.folder / "solmara.gpkg")) as db:
            moves = {r["id"]: (r, g) for r, g in zip(*map_view.read(db, "home_access"))}
            retired = {
                r["id"]: g
                for r, g in zip(*map_view.read(db, "net_edges"))
                if r["name"] in moves
            }
        self.assertEqual(len(retired), 5)
        with ogr.Open(str(self.out / "chart.gpkg")) as db:
            roads = {r["id"]: (r, g) for r, g in zip(*map_view.read(db, "roads"))}
        self.assertFalse(retired.keys() & roads.keys())
        self.assertEqual(len(roads), 1280)
        maps = payload(self.out / "Linework.html")["maps"]
        for home, (walk, path) in moves.items():
            row, drawn = roads["home/" + home]
            self.assertEqual(row["class"], "trail")
            self.assertEqual(drawn, path)
            self.assertLess(
                sh.Point(drawn.coords[-1]).distance(roads[walk["edge_id"]][1]), 0.001
            )
            for view in maps:
                self.assertIn(map_view.path(path), view["roads"]["trail"])
        for name, key in (
            ("Access.html", "model"),
            ("Simulations.html", "data"),
            ("cartography/Simulations.html", "data"),
        ):
            self.assertEqual(
                payload(self.folder / name, key)["roads"][0].count("M"), 485
            )
        for name in (
            "Simulations.html",
            "cartography/Simulations.html",
            "cartography/Linework.html",
        ):
            self.assertIn("home_access", (self.folder / name).read_text())
        with ZipFile(self.folder / "Studies.qgz") as archive:
            xml = ET.fromstring(archive.read("Studies.qgs"))
            sources = [
                r.text
                for r in xml.findall(".//maplayer/datasource")
                if "net_edges" in r.text and "ferry" not in r.text
            ]
        self.assertEqual(len(sources), 1)
        for key in retired:
            self.assertIn(key, sources[0])

    def test_refresh_matches_a_clean_build(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            for name in (
                "Access.html",
                "Crossings.html",
                "Simulations.html",
                "Studies.qgz",
                "solmara.gpkg",
                "summary.json",
            ):
                shutil.copyfile(self.folder / name, folder / name)
            for name in ("cartography", "basemaps"):
                shutil.copytree(self.folder / name, folder / name)
            original = {
                p.relative_to(folder): nc.sha(p)
                for p in folder.rglob("*")
                if p.is_file()
            }
            chart.refresh(folder)
            nc.validate_sources(folder, original)

    def test_portable_layers_and_sealed_chart(self):
        with ZipFile(self.folder / "Studies.qgz") as archive:
            xml = ET.fromstring(
                archive.read(next(n for n in archive.namelist() if n.endswith(".qgs")))
            )
        self.assertIn(VERSION, xml.findtext("title"))
        layers = xml.findall(".//maplayer/datasource")
        self.assertGreater(len(layers), 10)
        for layer in layers:
            self.assertTrue((self.folder / layer.text.split("|")[0]).is_file())
        self.assertEqual(self.audit["parent"], VERSION)
        self.assertEqual(len(nc.check_files(self.out)), 5)
        nc.validate_sources(self.folder, self.audit["inputs"])
        with self.assertRaises(FileExistsError):
            chart.build(self.folder)

    def test_reject_stale_access_before_any_output(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            for name in ("solmara.gpkg", "summary.json"):
                shutil.copyfile(self.folder / name, folder / name)
            for name in ("Access.html", "Crossings.html"):
                shutil.copyfile(FIELD / name, folder / name)
            with self.assertRaisesRegex(ValueError, "Access.html"):
                chart.build(folder)
            self.assertFalse((folder / "Simulations.html").exists())

    def test_failed_map_render_can_be_retried(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "reference"
            fixture(folder)
            before = {
                name: nc.sha(folder / name)
                for name in ("Access.html", "Crossings.html")
            }
            with patch.object(
                chart, "_linework", side_effect=ValueError("broken sample")
            ):
                with self.assertRaisesRegex(ValueError, "broken sample"):
                    chart.build(folder)
            nc.validate_sources(folder, before)
            for name in ("Studies.qgz", "cartography", "Simulations.html"):
                self.assertFalse((folder / name).exists())


if __name__ == "__main__":
    unittest.main()
