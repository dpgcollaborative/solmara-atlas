"""Reproduce the G2 water siting and gravity comparisons in a temporary directory."""

from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import baseline_water as water  # noqa: E402
from map_districts import shapes  # noqa: E402
from population_households import read_csv, open_db  # noqa: E402
from place_setting import UTM  # noqa: E402


class Water(unittest.TestCase):
    def test_signed_gap(self):
        self.assertEqual(water.gap(21.6, 21.6), 0)
        self.assertEqual(water.gap(21.7, 21.6), 0.1)
        self.assertEqual(water.gap(6.6, 21.6), -15)
        self.assertIsNone(water.gap(None, 21.6))

    def test_thresholds(self):
        p = {"place_id": "fixture", "zone_full_m": 40, "source_full_m": 45}
        counts, offsets = water.measure(p, 7, 2, 30, 30)
        self.assertEqual(offsets, [-10, -15])
        self.assertEqual(counts["zone_under_10m_head"], 0)
        self.assertEqual(counts["zone_under_15m_head"], 7)
        self.assertEqual(counts["source_under_15m_head"], 0)
        counts, offsets = water.measure(p, 7, 2, 30.1, 30.06)
        self.assertEqual(counts["zone_under_10m_head"], 7)
        counts, offsets = water.measure(p, 7, 2, None, None)
        self.assertEqual(counts["unknown"], 7)
        self.assertEqual(offsets, [None, None])
        self.assertEqual(counts["zone_under_15m_head"], 0)
        with self.assertRaisesRegex(ValueError, "Unexpected A4 ground"):
            water.measure(p, 7, 2, 30.1, 31.0)

    def test_edition_guard(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder / "reference").mkdir()
            (folder / "reference/SHA256SUMS").write_text("wrong edition")
            with self.assertRaisesRegex(ValueError, "Unexpected parent edition"):
                water.build(folder, folder)
            self.assertFalse((folder / "water").exists())

    def test_replay(self):
        data = ROOT / "data"
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            out = folder / "water"
            report = water.build(data, folder)
            self.assertEqual(report, json.loads((out / "summary.json").read_text()))
            self.assertEqual(len(list(read_csv(out / "sources.csv"))), 59)
            places = {r["place_id"]: r for r in read_csv(out / "places.csv")}
            self.assertEqual(len(places), 176)
            self.assertEqual(int(places["ST-0649"]["zone_above"]), 113618)
            self.assertEqual(int(places["ST-0649"]["source_above"]), 27682)
            self.assertTrue(
                all(float(p["outlet_min_m"]) >= 15 for p in places.values())
            )
            total = report["residents"]
            self.assertEqual(total["in_scope"], 1082851)
            self.assertEqual(total["zone_above"], 204460)
            self.assertEqual(total["source_above"], 42708)
            self.assertEqual(total["zone_above_10m"], 159312)
            self.assertEqual(total["source_above_10m"], 33098)
            self.assertEqual(total["zone_above_grid"], 204817)
            self.assertEqual(total["source_above_grid"], 42742)
            self.assertEqual(total["unknown"], 0)
            zone = source = people = 0
            with gzip.open(out / "doors.csv.gz", "rt") as fp:
                for r in csv.DictReader(fp):
                    n = int(r["residents"])
                    people += n
                    zone += n * (float(r["zone_gap_m"]) > 0)
                    source += n * (float(r["source_gap_m"]) > 0)
            self.assertEqual((people, zone, source), (1082851, 204460, 42708))
            conflicts = [
                r
                for r in read_csv(out / "clearance.csv")
                if float(r["clearance_m"]) < 0
            ]
            self.assertEqual(len(conflicts), 27)
            self.assertEqual(len({r["zone_id"] for r in conflicts}), 15)
            self.assertEqual(sum(int(r["residents"]) > 0 for r in conflicts), 24)
            self.assertEqual(sum(int(r["residents"]) for r in conflicts), 107)
            tanks = list(read_csv(out / "tanks.csv"))
            self.assertEqual(len(tanks), 98)
            proposed = [t for t in tanks if t["action"] == "candidate"]
            self.assertEqual(sum(int(t["within_buffer"]) > 0 for t in proposed), 27)
            self.assertIn(
                "ST-0107", {t["zone_id"] for t in tanks if t["action"] == "unresolved"}
            )
            by_zone = {t["zone_id"]: t for t in tanks}
            self.assertIn("lanes", by_zone["ST-0107"]["current_intrusions"])
            self.assertIn("farm_plots", by_zone["LST-0516"]["current_intrusions"])
            self.assertIn("net_edges", by_zone["ST-0292"]["current_constraints"])
            self.assertTrue(
                all(
                    not t["current_constraints"]
                    for t in tanks
                    if t["action"] == "retain"
                )
            )
            self.assertTrue(
                all(t["action"] == "candidate" for t in tanks if int(t["overlaps"]) > 0)
            )
            self.assertEqual(
                report["siting"]["sites_under_15m"],
                len(
                    {
                        r["zone_id"]
                        for r in read_csv(out / "clearance.csv")
                        if float(r["clearance_m"]) < 15
                    }
                ),
            )
            self.assertEqual(len(set(r["zone_id"] for r in proposed)), len(proposed))
            self.assertEqual(
                sum(
                    int(r["channel_cells"]) > 0
                    for r in proposed
                    if int(r["within_buffer"]) > 0
                ),
                4,
            )
            self.assertEqual(
                len(json.loads((out / "sites.geojson").read_text())["features"]),
                98 + len(proposed),
            )
            with closing(open_db(data / "reference/addresses/addresses.gpkg")) as db:
                for t in proposed:
                    x, y = UTM(float(t["candidate_lon"]), float(t["candidate_lat"]))
                    limit = float(t["radius_m"]) + 20
                    footprints = shapes(
                        b
                        for (b,) in db.execute(
                            "select geom from structures where fid in (select id from rtree_structures_geom where minx<=? and maxx>=? and miny<=? and maxy>=?)",
                            (x + limit, x - limit, y + limit, y - limit),
                        )
                    )
                    self.assertTrue(
                        (sh.distance(sh.Point(x, y), footprints) >= limit - 0.001).all()
                    )
                    self.assertAlmostEqual(
                        float(t["tank_base_m"]),
                        float(t["candidate_ground_m"]) + float(t["candidate_stand_m"]),
                        places=4,
                    )
                    self.assertLessEqual(
                        float(t["candidate_stand_m"]),
                        2 if float(t["capacity_m3"]) > 1000 else 12,
                    )
                    self.assertLessEqual(float(t["candidate_distance_m"]), 6000)
                    self.assertLessEqual(float(t["candidate_slope_deg"]), 8)
                    self.assertLessEqual(
                        float(t["candidate_crest_m"]), float(t["tank_base_m"]) - 1
                    )
            with self.assertRaises(FileExistsError):
                water.build(data, folder)


if __name__ == "__main__":
    unittest.main()
