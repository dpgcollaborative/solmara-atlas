"""Reproduce the hydraulic study and check it against the national routes."""

import csv
import json
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from shapely import Point

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/water_supply.py"
PUBLISHED = ROOT / "data/studies/water"
DATA = ROOT / "data/national"
sys.path.insert(0, str(SCRIPT.parent))
import water_supply as water  # noqa: E402


def table(folder, name):
    with (folder / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class Inputs(unittest.TestCase):
    def test_daily_pattern(self):
        self.assertEqual(len(water.PATTERN), 24)
        self.assertAlmostEqual(sum(water.PATTERN), 24)
        self.assertGreater(water.PATTERN[7], water.PATTERN[3])
        self.assertAlmostEqual(water.demand(432), 1.0)

    def test_pipe_loss_and_size(self):
        # A 100-mm, 1-km main at 5 L/s and C=130.
        self.assertAlmostEqual(water.loss(1000, 100, 5), 5.28, delta=0.01)
        self.assertGreater(water.diameter(80), water.diameter(5))

    def test_split_high_branches_from_the_seat(self):
        seat = dict(id="seat", source="seat", z=0, route=[])
        hill = dict(id="hill", source="seat", z=75, route=[])
        valley = dict(id="valley", source="seat", z=-10, route=[])
        self.assertEqual(len(water.zones({"seat": [seat, hill]}, "initial")), 1)
        self.assertEqual(len(water.zones({"seat": [seat, hill]}, "adjusted")), 2)
        self.assertEqual(len(water.zones({"seat": [seat, valley]}, "adjusted")), 1)

    def test_feeders_reject_ocean_and_invalid_elevation(self):
        # The only eligible tank is due east. Change a single intervening
        # cell without touching the 3 x 3 dry neighbourhood at the tank.
        dem = dict(
            size=[17, 17],
            geoTransform=[0, 0.001, 0, 0, 0, -0.001],
            bands=[dict(noDataValue=-9999)],
        )
        z = np.zeros((17, 17))
        z[8, 12] = 11.5
        mask = np.zeros_like(z)
        slope = np.full_like(z, 90)
        slope[8, 12] = 1
        grids = {
            "water_100m.tif": mask,
            "slope_100m.tif": slope,
            "elevation_100m.tif": z,
        }
        seat = dict(
            id="seat",
            source="seat",
            residents=1000,
            z=0,
            route=[],
            geom=b"12345678" + Point(0.0015, -0.0085).wkb,
        )

        def select():
            return water.tank_sites({"seat": seat}, {}, {"seat": [seat]})

        with (
            patch.object(
                water, "grid_data", side_effect=lambda name: (dem, grids[name])
            ),
            patch.object(water, "building_boxes", return_value=[np.array([])] * 3),
        ):
            self.assertEqual(select()["seat"]["channel_cells"], 0)
            mask[8, 6] = 1
            self.assertEqual(select()["seat"]["channel_cells"], 1)
            for code, height in (
                (-9999, -9999),
                (255, 0),
                (2, 0),
                (-9999, 0),
                (0, -9999),
                (0, np.nan),
                (1, -np.inf),
            ):
                with self.subTest(code=code, height=height):
                    mask[8, 6], z[8, 6] = code, height
                    with self.assertRaisesRegex(ValueError, "No dry tank site"):
                        select()

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            marker = path / "audit.json"
            marker.write_text("keep")
            result = subprocess.run(
                [sys.executable, "-B", SCRIPT, path], capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("already exists", result.stderr)
            self.assertEqual(marker.read_text(), "keep")


class National(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name) / "study"
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, cls.folder], capture_output=True, text=True
        )
        if result.returncode or result.stderr:
            raise AssertionError(result.stdout + result.stderr)
        cls.audit = json.loads((cls.folder / "audit.json").read_text())
        cls.places = table(cls.folder, "places.csv")
        cls.systems = table(cls.folder, "systems.csv")
        db = sqlite3.connect((DATA / "national.gpkg").as_uri() + "?mode=ro", uri=True)
        cls.addClassCleanup(db.close)
        cls.db = db

    def test_piped_places_match_the_national_register(self):
        expected = set(
            self.db.execute(
                "SELECT id,water_source,residents FROM availability WHERE water='piped'"
            )
        )
        self.assertEqual(len(expected), 176)
        self.assertEqual(len(self.places), 4 * len(expected))
        for scenario in ("initial", "adjusted", "peak", "outage"):
            rows = [r for r in self.places if r["scenario"] == scenario]
            self.assertEqual(
                {(r["place_id"], r["source_id"], int(r["residents"])) for r in rows},
                expected,
            )
            total = sum(float(r["requested_m3"]) for r in rows)
            self.assertAlmostEqual(
                total, 1082851 * (0.26 if scenario == "peak" else 0.2), delta=0.1
            )
            for row in rows:
                self.assertLessEqual(
                    float(row["delivered_m3"]), float(row["requested_m3"]) + 0.01
                )
                self.assertLessEqual(
                    float(row["min_pressure_m"]), float(row["max_pressure_m"])
                )
                self.assertTrue(0 <= float(row["hours_below_15m"]) <= 24)

    def test_shared_trunks_and_pressure(self):
        expected = set(
            self.db.execute(
                """SELECT DISTINCT water_source,link_id FROM utility_routes r
               JOIN availability a ON r.place_id=a.id WHERE utility='water'"""
            )
        )
        pipes = table(self.folder, "pipes.csv")
        self.assertEqual(len(pipes), len(expected))
        self.assertEqual({(r["source_id"], r["link_id"]) for r in pipes}, expected)
        self.assertEqual(len({r["link_id"] for r in pipes}), 366)
        self.assertTrue(all(float(r["crest_m"]) >= float(r["trough_m"]) for r in pipes))
        initial, adjusted, peak, outage = (
            [r for r in self.places if r["scenario"] == s]
            for s in ("initial", "adjusted", "peak", "outage")
        )
        self.assertGreater(sum(float(r["hours_below_15m"]) for r in initial), 0)
        self.assertTrue(all(float(r["min_pressure_m"]) >= 15 for r in adjusted))
        self.assertTrue(all(float(r["max_pressure_m"]) <= 40.1 for r in adjusted))
        self.assertTrue(all(float(r["min_route_m"]) > 0 for r in adjusted))
        self.assertTrue(any(float(r["min_pressure_m"]) < 15 for r in peak))
        self.assertEqual(len(outage), 176)

    def test_demand_points_preserve_published_coordinates(self):
        points = {
            k: struct.unpack("<dd", blob[-16:])
            for k, blob in self.db.execute(
                "SELECT id,geom FROM availability WHERE water='piped'"
            )
        }
        for scenario in water.CASES:
            inp = (self.folder / f"{scenario}.inp").read_text()
            coords = inp.split("[COORDINATES]\n")[1].split("\n\n")[0]
            xy = {
                k: (float(x), float(y))
                for k, x, y in (r.split() for r in coords.splitlines())
            }
            for k, (x, y) in points.items():
                self.assertAlmostEqual(xy[k][0], x, places=8)
                self.assertAlmostEqual(xy[k][1], y, places=8)

    def test_one_minute_sensitivity(self):
        places, pipes, systems = water.national()
        candidates = water.tank_sites(places, pipes, systems)
        with tempfile.TemporaryDirectory() as work:
            for case in (*water.CASES, "elevation_fixed", "elevation"):
                sites = None if case == "initial" else candidates
                model, floors, regulated = water.network(
                    places, pipes, systems, case, sites
                )
                path = Path(work) / f"{case}.inp"
                path.write_text(model.replace("TIMESTEP 0:05", "TIMESTEP 0:01"))
                report = Path(work) / "check.rpt"
                if case == "elevation_fixed":
                    _, fine = water.fixed_pump_diagnostic(
                        path, report, places, floors, sites
                    )
                    for field in ("empty_zones", "full_zones", "empty_zone_places"):
                        self.assertEqual(fine[field], self.audit[case][field])
                    continue
                revised = case == "elevation"
                _, _, fine, _ = water.evaluate(
                    path,
                    {k: dict(p, z=p["terrain_m"]) for k, p in places.items()}
                    if revised
                    else places,
                    pipes,
                    systems,
                    floors,
                    regulated,
                    report,
                    sites,
                )
                default = self.audit[case] if revised else self.audit["cases"][case]
                self.assertEqual(fine["hydraulic_steps"], 1440)
                self.assertEqual(
                    fine["low_pressure_places"], default["low_pressure_places"]
                )
                self.assertAlmostEqual(
                    fine["delivered_m3"], default["delivered_m3"], delta=20
                )
                self.assertAlmostEqual(
                    fine["min_pressure_m"], default["min_pressure_m"], delta=0.11
                )

    def test_sited_storage_and_feeders(self):
        sites = table(self.folder, "sites.csv")
        self.assertEqual(len(sites), 98)
        self.assertEqual(len({r["source_id"] for r in sites}), 59)
        self.assertEqual(len({r["zone_id"] for r in sites}), 98)
        self.assertEqual(len({(r["lon"], r["lat"]) for r in sites}), 98)
        self.assertEqual({r["site_type"] for r in sites}, {"gravity", "short_tower"})
        self.assertAlmostEqual(sum(float(r["capacity_m3"]) for r in sites), 108285.1)
        dem, z = water.grid_data("elevation_100m.tif")
        _, mask = water.grid_data("water_100m.tif")
        _, slope = water.grid_data("slope_100m.tif")
        x0, dx, _, y0, _, dy = dem["geoTransform"]
        for r in sites:
            i, j = int((float(r["lon"]) - x0) / dx), int((float(r["lat"]) - y0) / dy)
            self.assertTrue((mask[j - 1 : j + 2, i - 1 : i + 2] == 0).all())
            self.assertAlmostEqual(float(z[j, i]), float(r["ground_m"]), places=5)
            self.assertAlmostEqual(float(slope[j, i]), float(r["slope_deg"]), places=5)
            self.assertTrue(0 <= float(r["slope_deg"]) <= 8)
            self.assertTrue(0 < float(r["distance_m"]) <= 6000)
            self.assertTrue(0 <= float(r["stand_m"]) <= 12)
            if float(r["capacity_m3"]) > 1000:
                self.assertLessEqual(float(r["stand_m"]), 2)
            self.assertAlmostEqual(
                float(r["ground_m"]) + float(r["stand_m"]),
                float(r["tank_base_m"]),
                places=4,
            )
            self.assertGreater(float(r["feeder_min_m"]), 0)

    def test_solved_feeders_match_the_site_register(self):
        sites = table(self.folder, "sites.csv")
        for case in ("adjusted", "peak", "outage"):
            network = (self.folder / f"{case}.inp").read_text()

            def read_section(name):
                content = network.split(f"[{name}]\n")[1].split("\n\n")[0]
                return {row[0]: row[1:] for row in map(str.split, content.splitlines())}

            pipes = read_section("PIPES")
            tanks = read_section("TANKS")
            pumps = read_section("PUMPS")
            coords = read_section("COORDINATES")
            self.assertEqual(len(tanks), len(sites))
            for row in sites:
                zone = row["zone_id"]
                tank = "T" + zone
                self.assertEqual(
                    pumps["P" + zone][:2], ["R" + row["source_id"], "JH" + zone]
                )
                self.assertEqual(pipes["H" + zone][:2], ["JH" + zone, tank])
                self.assertEqual(pipes["F" + zone][:2], [tank, "J" + zone])
                self.assertEqual(float(tanks[tank][0]), float(row["tank_base_m"]))
                self.assertEqual(
                    list(map(float, coords[tank])),
                    [float(row["lon"]), float(row["lat"])],
                )
                for pipe in (pipes["H" + zone], pipes["F" + zone]):
                    self.assertEqual(float(pipe[2]), float(row["distance_m"]))
                    self.assertEqual(int(pipe[3]), int(row["feeder_mm"]))

    def test_sites_clear_buildings(self):
        sites = table(self.folder, "sites.csv")
        coords = "".join(f"{r['lon']} {r['lat']}\n" for r in sites)
        metres = subprocess.check_output(
            ["gdaltransform", "-s_srs", "EPSG:4326", "-t_srs", "EPSG:32744"],
            input=coords,
            text=True,
        ).splitlines()
        for row, loc in zip(sites, metres, strict=True):
            x, y, _ = map(float, loc.split())
            radius = water.sqrt(float(row["capacity_m3"]) / (8 * water.pi)) + 15
            count = self.db.execute(
                """SELECT count(*) FROM rtree_buildings_geom
                   WHERE minx<? AND maxx>? AND miny<? AND maxy>?""",
                (x + radius, x - radius, y + radius, y - radius),
            ).fetchone()[0]
            self.assertEqual(count, 0, row["zone_id"])

    def test_native_solver_and_volume_accounting(self):
        self.assertTrue(str(self.audit["epanet_version"]).startswith("203"))
        self.assertEqual(len(self.systems), 4 * 59)
        for scenario in ("initial", "adjusted", "peak", "outage"):
            network = (self.folder / f"{scenario}.inp").read_text()
            for section in ("JUNCTIONS", "RESERVOIRS", "PUMPS", "TANKS", "PATTERNS"):
                self.assertIn(f"[{section}]", network)
            cases = [r for r in self.systems if r["scenario"] == scenario]
            self.assertEqual(len({r["source_id"] for r in cases}), 59)
            self.assertEqual(self.audit["cases"][scenario]["warnings"], [])
            for r in cases:
                self.assertGreater(float(r["energy_kwh"]), 0)
                self.assertGreater(float(r["min_storage_m3"]), 0)
                self.assertAlmostEqual(
                    float(r["pumped_m3"]) + float(r["start_m3"]) - float(r["end_m3"]),
                    float(r["delivered_m3"]),
                    delta=0.1,
                )
        state = {r["scenario"]: 0 for r in self.systems}
        for r in self.systems:
            state[r["scenario"]] += float(r["min_storage_m3"])
        self.assertLess(state["outage"], state["adjusted"])

    def test_high_ground_and_valley_regulation(self):
        for row in table(self.folder, "pipes.csv"):
            for case in ("adjusted", "peak", "outage"):
                self.assertGreater(float(row[f"{case}_min_m"]), 0, row["pipe_id"])
                self.assertLess(float(row[f"{case}_max_m"]), 150, row["pipe_id"])
        self.assertTrue(all(0 <= float(r["delivery_pct"]) <= 100 for r in self.places))

    def test_storage_elevation_screen(self):
        rows = [r for r in self.systems if r["scenario"] == "adjusted"]
        self.assertTrue(any(float(r["head_gap_m"]) > 0 for r in rows))
        self.assertTrue(any(float(r["head_gap_m"]) == 0 for r in rows))
        for r in rows:
            self.assertAlmostEqual(
                float(r["head_gap_m"]),
                max(0, float(r["tank_base_m"]) - float(r["dry_high_2km_m"])),
                places=4,
            )

    def test_independent_energy_and_storage(self):
        for case in self.audit["cases"].values():
            self.assertLess(case["max_zone_residual_m3"], 0.1)
            self.assertLess(case["energy_error_pct"], 0.2)
            self.assertGreater(case["min_tank_pct"], 0)

    def test_energy_and_power_scenarios(self):
        cases = self.audit["cases"]
        self.assertLess(cases["adjusted"]["energy_kwh"], cases["initial"]["energy_kwh"])
        self.assertLess(abs(cases["adjusted"]["storage_change_m3"]), 2)
        self.assertGreater(cases["adjusted"]["zones"], 59)
        for row in self.systems:
            offline = row["scenario"] == "outage" and row["supply"] == "grid"
            self.assertEqual(float(row["pump_off_h"]), 4 if offline else 0)

    def test_terrain_elevation_sensitivity(self):
        samples = table(self.folder, "elevation.csv")
        ordinary = {
            r["place_id"]: r for r in self.places if r["scenario"] == "adjusted"
        }
        self.assertEqual(len(samples), len(ordinary))
        self.assertEqual({r["place_id"] for r in samples}, set(ordinary))
        self.assertEqual(sum(abs(float(r["delta_m"])) > 1 for r in samples), 36)
        coords = {
            k: (e, *struct.unpack("<dd", g[-16:]))
            for k, e, g in self.db.execute(
                "SELECT place_id,elevation_m,geom FROM places"
            )
        }
        dem, z = water.grid_data("elevation_100m.tif")
        x0, dx, _, y0, _, dy = dem["geoTransform"]
        for row in samples:
            key = row["place_id"]
            registered, x, y = coords[key]
            u, v = (x - x0) / dx - 0.5, (y - y0) / dy - 0.5
            values = [
                (float(z[j, i]), (1 - abs(u - i)) * (1 - abs(v - j)))
                for i in [int(u), int(u) + 1]
                for j in [int(v), int(v) + 1]
                if z[j, i] != -9999
            ]
            ground = sum(h * w for h, w in values) / sum(w for _, w in values)
            self.assertAlmostEqual(float(row["registered_m"]), registered)
            self.assertAlmostEqual(float(row["terrain_m"]), ground, places=5)
            self.assertAlmostEqual(float(row["delta_m"]), ground - registered, places=5)
            self.assertEqual(row["adjusted_min_m"], ordinary[key]["min_pressure_m"])
            self.assertEqual(row["zone_id"], ordinary[key]["zone_id"])
            self.assertEqual(
                int(row["band_changed"]),
                int(
                    float(row["revised_min_m"]) < 15
                    or float(row["revised_max_m"]) > 40.01
                ),
            )
        self.assertEqual(self.audit["elevation"]["warnings"], [])
        self.assertLess(self.audit["elevation"]["max_zone_residual_m3"], 0.1)

    def test_frozen_pumps_and_duty_adjustments(self):
        def read(case, section):
            network = (self.folder / f"{case}.inp").read_text()
            return [
                r.split()
                for r in network.split(f"[{section}]\n")[1]
                .split("\n\n")[0]
                .splitlines()
            ]

        records = table(self.folder, "elevation_curves.csv")
        self.assertEqual(len(records), 98)
        curves = {r["zone_id"]: r for r in records}
        self.assertEqual(len(curves), 98)
        outlets = {r["place_id"]: r for r in table(self.folder, "elevation.csv")}
        dry = {zone for zone, r in curves.items() if int(r["fixed_empty"])}
        self.assertEqual(dry, {"ST-0107", "LST-0115", "ST-0115"})
        self.assertEqual(sorted(dry), self.audit["elevation_fixed"]["empty_zones"])
        self.assertEqual(self.audit["elevation_fixed"]["warnings"], [])
        self.assertEqual(read("adjusted", "CURVES"), read("elevation_fixed", "CURVES"))
        self.assertEqual(
            read("elevation", "JUNCTIONS"), read("elevation_fixed", "JUNCTIONS")
        )
        self.assertEqual(
            read("elevation", "RESERVOIRS"), read("elevation_fixed", "RESERVOIRS")
        )
        for case in ("elevation", "elevation_fixed"):
            for section in (
                "TANKS",
                "PIPES",
                "PUMPS",
                "VALVES",
                "COORDINATES",
                "PATTERNS",
            ):
                self.assertEqual(read(case, section), read("adjusted", section))
        changed = {}
        for before, after in zip(
            read("adjusted", "CURVES"), read("elevation", "CURVES"), strict=True
        ):
            self.assertEqual(before[:2], after[:2])
            row = curves[before[0][1:]]
            expected = -float(outlets[row["source_id"]]["delta_m"])
            self.assertAlmostEqual(
                float(after[2]) - float(before[2]), expected, places=5
            )
            self.assertAlmostEqual(float(row["pump_head_delta_m"]), expected, places=5)
            changed[before[0][1:]] = row
        self.assertEqual(set(changed), set(curves))
        for node, head in read("elevation", "RESERVOIRS"):
            self.assertAlmostEqual(
                float(head), float(outlets[node[1:]]["terrain_m"]), places=5
            )
        for node, height, *_ in read("elevation", "JUNCTIONS"):
            if node in outlets:
                self.assertAlmostEqual(
                    float(height), float(outlets[node]["terrain_m"]), places=5
                )
        for r in outlets.values():
            self.assertEqual(int(r["fixed_empty"]), int(r["zone_id"] in dry))
        self.assertEqual(sum(int(r["band_changed"]) for r in outlets.values()), 5)

    def test_example_reproduces(self):
        for path in self.folder.iterdir():
            self.assertEqual(
                path.read_bytes(), (PUBLISHED / path.name).read_bytes(), path.name
            )


if __name__ == "__main__":
    unittest.main()
