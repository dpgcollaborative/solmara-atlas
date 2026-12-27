"""Guards around rebuilding a multi-product geography release."""

import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import package_maps
from scripts import rebuild_geography as rebuild
from scripts.rebuild_geography import check_graph, check_closed


class RebuildTests(unittest.TestCase):
    def test_rebuilding_a_compact_checkout_preserves_downloads(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            data = folder / "data"
            data.mkdir()
            (data / "services.json").write_text('{"current":"2026.8-P2"}')
            original = data / "solmara-qgis.zip"
            original.write_bytes(b"existing project")
            with (
                patch.object(rebuild, "ROOT", folder),
                patch.object(package_maps, "ROOT", folder),
                patch.object(package_maps, "DATA", data),
            ):
                for partial in (False, True):
                    if partial:
                        (data / "reconciled").mkdir()
                        (data / "reconciled/index.html").touch()
                    with self.assertRaisesRegex(FileNotFoundError, "Restore"):
                        rebuild.copy_inputs(folder / "output")
                    with self.assertRaisesRegex(FileNotFoundError, "Restore"):
                        package_maps.package()
                    self.assertEqual(original.read_bytes(), b"existing project")

    def test_only_map_inputs_are_staged(self):
        with TemporaryDirectory() as work:
            source = Path(work) / "source"
            staged = Path(work) / "staged"
            files = [
                "stories.html",
                "maps/coverage.html",
                "LICENSE",
                "HEALTH.md",
                "licenses/example.txt",
                "assets/atlas-data.js",
                "miniature/land.js",
                "scripts/build_atlas.py",
                "tests/test_rebuild.py",
                "data/administrative/solmara-gazetteer.csv",
                "data/country/registration-coverage.csv",
                "data/context/facilities.csv",
                "data/health/staff.csv",
                "data/source/services/facilities.csv",
                "data/geography/catalog.json",
                "data/qgis/solmara.gpkg",
            ]
            for path in files + [
                "index.html",
                "maps/tiles/overview.js",
                "data/reference/solmara.gpkg",
                "data/reconciled/population/people.sqlite",
                "data/studies/grid.tif",
                "data/qgis/solmara.gpkg-wal",
            ]:
                (source / path).parent.mkdir(parents=True, exist_ok=True)
                (source / path).touch()
            with patch.object(rebuild, "ROOT", source):
                for view in (False, True):
                    if view:
                        for name in ("index.html", "Services.gpkg", "Services.qgz"):
                            files.append("data/reconciled/" + name)
                            (source / files[-1]).touch()
                    folder = staged / str(view)
                    rebuild.copy_inputs(folder)
                    self.assertCountEqual(
                        (
                            p.relative_to(folder).as_posix()
                            for p in folder.rglob("*")
                            if p.is_file()
                        ),
                        files,
                    )

    def test_service_maps_follow_their_inputs(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            (folder / "miniature").mkdir()
            (folder / "data/geography").mkdir(parents=True)
            physical = folder / "physical"
            physical.mkdir()
            for filename in (
                "solmara.gpkg",
                "solmara-terrain.qgz",
                "Solmara-scenarios.geojson",
            ):
                (physical / filename).touch()
            (physical / "catalog.json").write_text('{"grids":{}}')
            with (
                patch.object(rebuild, "copy_inputs"),
                patch.object(rebuild, "run") as run,
                patch.object(rebuild, "check_graph"),
            ):
                products = rebuild.stage(folder)
            self.assertLessEqual(
                {
                    Path(p)
                    for p in (
                        "assets/health-data.js",
                        "assets/registration-data.js",
                        "data/health/facilities.geojson",
                        "data/health/facilities.csv",
                        "data/health/catchments.csv",
                        "data/health/staffing.csv",
                        "data/health/infrastructure.csv",
                        "data/health/hospital-access.csv",
                        "data/country/registration-offices.geojson",
                        "data/source/services/placements.csv",
                    )
                },
                set(products),
            )
            commands = [call.args[1:] for call in run.call_args_list]
            order = [
                ("scripts/build_atlas.py",),
                (
                    "scripts/reconcile_placements.py",
                    "data/source/services/placements.csv",
                ),
                ("scripts/build_health_facilities.py",),
                ("scripts/build_health_map.py",),
                ("scripts/build_registration_map.py",),
                ("scripts/build_population.py", "--check"),
                ("scripts/build_travel.py",),
                ("scripts/build_hospital_access.py",),
                ("scripts/build_qgis.py",),
                ("scripts/package_maps.py",),
            ]
            indices = [commands.index(step) for step in order]
            self.assertEqual(indices, sorted(indices))
            self.assertNotIn(("scripts/build_population.py",), commands)

    def test_graph_changes_between_passes_are_detected(self):
        with TemporaryDirectory() as work:
            packages = [Path(work) / path for path in ("base.gpkg", "current.gpkg")]
            for filename in packages:
                with closing(sqlite3.connect(filename)) as db:
                    for name in (
                        "rivers",
                        "water_reaches",
                        "transport_nodes",
                        "transport_edges",
                        "places",
                    ):
                        db.execute(
                            f"CREATE TABLE {name}(ogc_fid INTEGER PRIMARY KEY,geom BLOB)"
                        )
                        db.execute(f"INSERT INTO {name} VALUES(1, X'0001')")
                    db.commit()
            check_graph(*packages)
            with closing(sqlite3.connect(packages[1])) as db:
                db.execute("UPDATE transport_edges SET geom=X'0022'")
                db.commit()
            with self.assertRaisesRegex(ValueError, "transport_edges"):
                check_graph(*packages)

    def test_active_edits_protect_the_previous_release(self):
        with TemporaryDirectory() as work:
            layer = Path(work) / "solmara.gpkg"
            check_closed(layer)
            Path(str(layer) + "-wal").write_bytes(b"edits")
            with self.assertRaisesRegex(ValueError, "Close"):
                check_closed(layer)
