"""Reproduce the published walks, then replace one stair with an incline."""

import csv
import filecmp
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from osgeo import ogr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hillside_access as access  # noqa: E402

FIELD = ROOT / "data/field"
ALVINDI = "W-040303-01-04743"


def incline(folder):
    """Keep the original door, gate and end landings. Vary only the test spur."""
    with ogr.ExceptionMgr(), ogr.Open(str(folder / "terraces.gpkg"), 1) as db:
        layer = db.GetLayerByName("approaches")
        layer.SetAttributeFilter(f"walk_id='{ALVINDI}'")
        feature = layer.GetNextFeature()
        line = feature.GetGeometryRef()
        x, y, _ = line.GetPoint(0)
        u, v, gate = line.GetPoint(line.GetPointCount() - 1)
        run = math.hypot(u - x, v - y)
        rise = (run - 1) * 0.06
        path = ogr.Geometry(ogr.wkbLineString25D)
        for d, z in (
            (0, gate - rise),
            (0.5, gate - rise),
            (run - 0.5, gate),
            (run, gate),
        ):
            path.AddPoint(x + (u - x) * d / run, y + (v - y) * d / run, z)
        feature.SetGeometry(path)
        updates = dict(
            length_m=round(1 + math.hypot(run - 1, rise), 4),
            pad_m=round(gate - rise, 4),
            steps=0,
            riser_m=0.0,
            max_incline_pct=6.0,
            access_pct=round(100 * rise / run, 4),
        )
        for key, value in updates.items():
            feature.SetField(key, value)
        layer.SetFeature(feature)
    path = folder / "terraces.csv"
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    next(row for row in rows if row["walk_id"] == ALVINDI).update(updates)
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return updates["length_m"] - 15.8267


class HillsideAccess(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH"))
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        for item in ("addresses", "market", "solmara.gpkg"):
            (self.folder / item).symlink_to(FIELD / item)
        self.sites = self.folder / "terraces"
        shutil.copytree(FIELD / "terraces", self.sites)
        self.out = self.folder / "walks"

    def test_reproduces_baseline(self):
        access.build(self.folder)
        for name in (
            "changes.csv",
            "effective.csv.gz",
            "market_joins.csv",
            "places.csv",
            "summary.json",
        ):
            self.assertTrue(
                filecmp.cmp(FIELD / "walks" / name, self.out / name, shallow=False),
                name,
            )
        audit = json.loads((self.out / "hillside.json").read_text())
        self.assertEqual(len(audit["walks"]), 13)
        self.assertEqual(audit["changed_residents"], 0)
        self.assertEqual(audit["changed_walks"], 0)
        with self.assertRaises(FileExistsError):
            access.build(self.folder)

    def test_changes_only_the_door_and_counts_residents_once(self):
        diff = incline(self.sites)
        report = access.build(self.folder)
        self.assertEqual(report["walks"], 252263)
        self.assertEqual(report["residents"], 1318200)
        self.assertEqual(report["steps_people"], 6360 - 3)
        self.assertEqual(report["steps_walks"], 1161 - 1)
        self.assertEqual(report["dry_no_steps_within_hour"], 823000 + 3)
        self.assertEqual(report["rainy_no_steps_within_hour"], 549498 + 3)
        audit = json.loads((self.out / "hillside.json").read_text())
        self.assertEqual(audit["changed_walks"], 1)
        self.assertEqual(audit["changed_residents"], 3)
        self.assertEqual(audit["before"]["risers"], 97)
        self.assertEqual(audit["after"]["risers"], 73)
        row = audit["walks"][ALVINDI]
        self.assertEqual(row["residents"], 3)
        self.assertEqual(row["before"]["steps"], 24)
        self.assertEqual(row["after"]["steps"], 0)
        for season, speed in (("dry", 3), ("rainy", 2)):
            self.assertAlmostEqual(
                row["hospital_delta_s"][season], diff * 3.6 / speed, places=5
            )
            for mode in ("walk", "hospital", "suspended", "foot"):
                name = f"{season}_{mode}_min"
                self.assertAlmostEqual(
                    row["after"][name] - row["before"][name],
                    diff * 0.06 / speed,
                    places=6,
                )
            self.assertIsNone(row["before"][season + "_no_steps_min"])
            self.assertEqual(
                row["after"][season + "_no_steps_min"],
                row["after"][season + "_hospital_min"],
            )

    def test_stale_geometry_never_reaches_routing(self):
        incline(self.sites)
        shutil.copyfile(FIELD / "terraces/terraces.gpkg", self.sites / "terraces.gpkg")
        with self.assertRaisesRegex(ValueError, ALVINDI):
            access.build(self.folder)
        self.assertFalse(self.out.exists())

    def test_bad_spur_length_even_when_both_records_agree(self):
        incline(self.sites)
        with ogr.ExceptionMgr(), ogr.Open(str(self.sites / "terraces.gpkg"), 1) as db:
            layer = db.GetLayerByName("approaches")
            layer.SetAttributeFilter(f"walk_id='{ALVINDI}'")
            feature = layer.GetNextFeature()
            line = feature.GetGeometryRef()
            x, y, z = line.GetPoint(1)
            line.SetPoint(1, x, y, z + 0.1)
            layer.SetFeature(feature)
        with self.assertRaisesRegex(ValueError, "3D length"):
            access.check_approaches(self.folder)

    def test_step_lane_still_blocks_a_level_door(self):
        with (FIELD / "walks/changes.csv").open(newline="") as stream:
            row = next(r for r in csv.DictReader(stream) if r["walk_id"] == ALVINDI)
        old = dict(row, step_lane_m="2.35")
        new = dict(old, steps="0")
        change = access.change(old, new)
        self.assertIsNone(change["after"]["dry_no_steps_min"])
        with self.assertRaisesRegex(ValueError, "steps"):
            access.change(old, dict(new, dry_no_steps_min=new["dry_hospital_min"]))


if __name__ == "__main__":
    unittest.main()
