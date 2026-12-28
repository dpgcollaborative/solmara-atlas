"""Check the issued field water results. Set QGIS_PYTHON to rebuild the input stage."""

from contextlib import closing
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import unittest

from epanet import toolkit as en

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_water as field  # noqa: E402


def table(folder, name):
    with (folder / (name + ".csv")).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class Inputs(unittest.TestCase):
    def test_published_parent_cannot_substitute_for_field_corridors(self):
        for folder in ("national", "current"):
            with (
                self.subTest(folder=folder),
                self.assertRaisesRegex(ValueError, "staged"),
            ):
                file = "national.gpkg" if folder == "national" else "solmara.gpkg"
                with closing(
                    sqlite3.connect(
                        (ROOT / "data" / folder / file).as_uri() + "?mode=ro", uri=True
                    )
                ) as db:
                    field.check_stage(db)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
            folder = Path(work)
            (folder / "studies/water").mkdir(parents=True)
            with self.assertRaises(FileExistsError):
                field.build(folder)


class Water(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH"))
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name)
        cls.folder = base / "field"
        (cls.folder / "market").mkdir(parents=True)
        # A published folder no longer has the private, pre-integration stage.
        # The repository's data/national is an earlier reference, never that stage.
        if (FIELD / "release.json").is_file():
            python = os.environ.get("QGIS_PYTHON")
            if not python:
                raise ValueError(
                    "Set QGIS_PYTHON to the configured QGIS Python executable"
                )
            subprocess.run(
                [
                    python,
                    "-B",
                    str(ROOT / "scripts/field_network.py"),
                    "prepare",
                    str(base / "input"),
                ],
                check=True,
            )
            cls.source = base / "national"
        else:
            cls.source = FIELD.parent / "national"
            (base / "national").symlink_to(cls.source, target_is_directory=True)
        shutil.copyfile(FIELD / "market/market.gpkg", cls.folder / "market/market.gpkg")
        field.build(cls.folder)
        cls.output = cls.folder / "studies/water"
        cls.audit = json.loads((cls.output / "audit.json").read_text())
        cls.db = sqlite3.connect(
            (cls.source / "national.gpkg").as_uri() + "?mode=ro", uri=True
        )
        cls.addClassCleanup(cls.db.close)

    def test_edition_inputs_and_six_cases(self):
        a = self.audit
        self.assertEqual(a["edition"], "2026.8")
        if (FIELD / "release.json").is_file():
            for name, digest_value in a["outputs"].items():
                self.assertEqual(
                    digest(FIELD / "studies/water" / name), digest_value, name
                )
        self.assertEqual(a["staged_parent"], "2026.7")
        self.assertEqual(a["epanet_version"], 20305)
        self.assertEqual(a["epanet_version"], en.getversion())
        for key, value in a["inputs"].items():
            self.assertEqual(value, digest(self.source / key))
        self.assertEqual(a["market_sha256"], digest(FIELD / "market/market.gpkg"))
        self.assertEqual(
            a["outputs"],
            {
                p.name: digest(p)
                for p in self.output.iterdir()
                if p.name != "audit.json"
            },
        )
        for case in (
            "initial",
            "adjusted",
            "peak",
            "outage",
            "elevation_fixed",
            "elevation",
        ):
            report = a[case] if case.startswith("elevation") else a["cases"][case]
            self.assertFalse(report["warnings"])
            self.assertIn(
                "Solmara 2026.8 - synthetic piped water - " + case,
                (self.output / f"{case}.inp").read_text(),
            )
        self.assertTrue(a["elevation_fixed"]["diagnostic_only"])
        self.assertEqual(a["cases"]["adjusted"]["low_pressure_places"], 0)

    def test_main_identity_and_branch_coverage(self):
        pipes = table(self.output, "pipes")
        now = {(p["source_id"], p["link_id"]): p["pipe_id"] for p in pipes}
        old = {
            (s, link): p
            for s, link, p in self.db.execute(
                "SELECT source_id,link_id,pipe_id FROM water_pipes"
            )
        }
        self.assertEqual(len(set(now.values())), 369)
        self.assertEqual(
            set(now),
            set(
                self.db.execute("""SELECT DISTINCT a.water_source,r.link_id FROM utility_routes r
             JOIN availability a ON a.id=r.place_id WHERE r.utility='water'""")
            ),
        )
        self.assertEqual(len(old.keys() & now.keys()), 364)
        for key in old.keys() & now.keys():
            self.assertEqual(old[key], now[key])
        self.assertEqual(
            set(old.values()) - set(now.values()), {"M108", "M109", "M113"}
        )
        cross = table(self.output, "pipe_crosswalk")
        self.assertEqual({row["old_pipe_id"] for row in cross}, set(old.values()))
        self.assertEqual({row["new_pipe_id"] for row in cross}, set(now.values()))
        self.assertEqual(len(cross), len(pipes))
        self.assertEqual(
            {
                (p["old_pipe_id"], p["new_pipe_id"], p["market_sequence"])
                for p in cross
                if p["old_pipe_id"] != p["new_pipe_id"]
            },
            {
                ("M108", "M368", "2"),
                ("M108", "M369", "1"),
                ("M109", "M370", "1"),
                ("M113", "M371", "1"),
                ("M113", "M372", "2"),
            },
        )

    def test_sites_and_measured_connection(self):
        sites = table(self.output, "sites")
        old = dict(self.db.execute("SELECT zone_id,source_id FROM water_tanks"))
        self.assertEqual({r["zone_id"]: r["source_id"] for r in sites}, old)
        self.assertEqual(len(sites), 98)
        self.assertFalse(self.audit["lineage"]["relocated_tanks"])
        self.assertEqual(
            {(r["zone_id"], float(r["lon"]), float(r["lat"])) for r in sites},
            set(self.db.execute("SELECT zone_id,lon,lat FROM water_tanks")),
        )
        blob = self.db.execute(
            "SELECT geom FROM net_stops WHERE id='ST-0516'"
        ).fetchone()[0]
        expected = struct.unpack("<dd", blob[-16:])
        inp = (self.output / "adjusted.inp").read_text()
        coords = inp.split("[COORDINATES]\n")[1].split("\n\n")[0]
        actual = {
            k: (float(x), float(y)) for k, x, y in map(str.split, coords.splitlines())
        }
        for key in ("ST-0516", "JST-0516", "RST-0516"):
            for a, b in zip(actual[key], expected, strict=True):
                self.assertAlmostEqual(a, b, places=8)
        row = next(
            r for r in table(self.output, "elevation") if r["place_id"] == "ST-0516"
        )
        self.assertEqual(float(row["registered_m"]), 14.5)

    def test_all_consumers_and_mass_balance(self):
        places = table(self.output, "places")
        systems = table(self.output, "systems")
        self.assertEqual(len(places), 704)
        self.assertEqual(len(systems), 236)
        for case in self.audit["cases"]:
            current = [r for r in places if r["scenario"] == case]
            self.assertEqual(sum(int(r["residents"]) for r in current), 1082851)
            for row in current:
                self.assertLessEqual(
                    float(row["delivered_m3"]), float(row["requested_m3"]) + 0.01
                )
        for row in systems:
            self.assertAlmostEqual(
                float(row["pumped_m3"]) + float(row["start_m3"]) - float(row["end_m3"]),
                float(row["delivered_m3"]),
                delta=0.1,
            )


if __name__ == "__main__":
    FIELD = Path(sys.argv.pop(1)).resolve()
    unittest.main()
