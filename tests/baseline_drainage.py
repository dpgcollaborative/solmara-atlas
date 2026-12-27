"""Reproduce the two drainage runs or verify an existing scenarios folder."""

import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import baseline_drainage as bd  # noqa: E402

FOLDER = None


class Drainage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if FOLDER:
            folder = FOLDER
        else:
            tmp = tempfile.TemporaryDirectory()
            cls.addClassCleanup(tmp.cleanup)
            folder = Path(tmp.name)
            summary = bd.build(ROOT / "data", folder)
            if summary != json.loads((folder / "drainage/summary.json").read_text()):
                raise AssertionError("Summary differs from build")
        cls.path = folder / "drainage"
        cls.summary = json.loads((cls.path / "summary.json").read_text())

    def rows(self, name):
        with (self.path / name).open() as stream:
            return list(csv.DictReader(stream))

    def test_paired_centres(self):
        rows = self.rows("places.csv")
        self.assertEqual(len(set(r["place_id"] for r in rows)), 415)
        self.assertEqual(sum(int(r["residents"]) for r in rows), 1318200)
        for case, own, on_stream in [("current", 409, 0), ("terrain", 169, 42)]:
            self.assertEqual(
                sum(float(r[case + "_400_area_km2"]) == 0.16 for r in rows), own
            )
            self.assertEqual(
                sum(int(r[case + "_400_channel"]) for r in rows), on_stream
            )
        self.assertEqual(
            sum(r["current_400_outlet"] != r["terrain_400_outlet"] for r in rows), 63
        )
        self.assertEqual(sum(float(r["shift_400_m"]) > 1000 for r in rows), 21)
        self.assertEqual(sum(int(r["current_100_channel"]) for r in rows), 0)
        self.assertEqual(self.summary["fine"]["active_cells"], 762649)
        self.assertEqual(self.summary["fine"]["changed_receivers"], 21261)
        self.assertEqual(self.summary["fine"]["shifted_places"], 81)
        self.assertEqual(self.summary["fine"]["places_over_km"], 20)
        self.assertEqual(self.summary["validated_grids"], 9)
        lurva = next(r for r in rows if r["place_id"] == "LC-030101-02")
        self.assertEqual(float(lurva["terrain_400_area_km2"]), 728.16)
        self.assertEqual(float(lurva["terrain_100_area_km2"]), 0.06)

    def test_homes(self):
        rows = self.rows("overlap.csv")
        indexed = {(r["sample"], r["screen"]): r for r in rows}
        self.assertEqual(len(indexed), 8)
        for sample in ["entrance", "building"]:
            for screen in ["channel", "dry_5", "dry_10", "dry_20"]:
                r = indexed[sample, screen]
                for measure in ["doors", "residents"]:
                    self.assertEqual(
                        int(r["current_" + measure]) + int(r["added_" + measure]),
                        int(r["terrain_" + measure]) + int(r["removed_" + measure]),
                    )
        r = indexed["building", "dry_10"]
        self.assertEqual(
            [int(r["current_" + k]) for k in ("cells", "doors", "residents")],
            [21, 228, 1024],
        )
        self.assertEqual(int(indexed["building", "dry_5"]["current_residents"]), 8239)
        self.assertEqual(int(indexed["building", "dry_20"]["current_residents"]), 0)
        self.assertEqual(
            int(indexed["entrance", "channel"]["terrain_residents"]), 21059
        )
        self.assertEqual(
            int(indexed["building", "channel"]["terrain_residents"]), 21063
        )

    def test_crossings_and_map(self):
        rows = self.rows("crossings.csv")
        self.assertEqual(len({r["id"] for r in rows}), 171)
        self.assertLess(max(float(r["current_m"]) for r in rows), 1)
        self.assertGreater(max(float(r["terrain_m"]) for r in rows), 100)
        geo = json.loads((self.path / "changes.geojson").read_text())
        self.assertEqual(geo["type"], "FeatureCollection")
        self.assertEqual(
            sum(f["properties"]["layer"] == "place" for f in geo["features"]), 415
        )
        self.assertEqual(
            sum(f["properties"]["layer"] == "crossing" for f in geo["features"]), 171
        )

    def test_tracks_separate(self):
        rows = self.rows("tracks.csv")
        group = [r for r in rows if r["zone"] == "rural-smallholder"]
        self.assertEqual([int(r["within60"]) for r in group], [82870, 58897, 35103])
        self.assertEqual({int(r["residents"]) for r in group}, {208064})
        baseline = [r for r in rows if int(r["extra_track_m"]) == 0]
        self.assertEqual(sum(int(r["occupied_doors"]) for r in baseline), 50036)
        self.assertEqual(sum(int(r["residents"]) for r in baseline), 251239)
        self.assertEqual(sum(int(r["neighbour_over_50m"]) for r in baseline), 35)

    def test_local_checks(self):
        places = self.rows("places.csv")
        self.assertEqual(sum(int(r["terrain_channel_entrances"]) for r in places), 4136)
        self.assertEqual(sum(int(r["terrain_roofs"]) for r in places), 642)
        self.assertEqual(sum(int(r["terrain_100_channel"]) for r in places), 7)
        self.assertEqual(sum(int(r["terrain_m"] != "") for r in places), 415)
        self.assertEqual(
            sum(float(r["terrain_m"]) > 100 for r in self.rows("crossings.csv")), 36
        )
        self.assertEqual(sum(int(r["residents"]) for r in self.rows("roofs.csv")), 3424)
        self.assertEqual(len(self.rows("contacts.csv")), 88)
        self.assertTrue(all(float(r["gap_m"]) > 1 for r in self.rows("contacts.csv")))


class Checks(unittest.TestCase):
    def test_bad_receivers(self):
        with self.assertRaisesRegex(ValueError, "cycle"):
            bd.receivers(np.array([1, 0, -1]), 3)
        for index in (-2, 3, 6):
            with self.assertRaisesRegex(ValueError, "Invalid drainage link"):
                bd.receivers(np.array([-1, -1, index, -1, -1, -1]), 3)

    def test_sealed_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "SHA256SUMS").touch()
            with self.assertRaisesRegex(ValueError, "unsealed"):
                bd.build(ROOT / "data", path / "trial")
            self.assertFalse((path / "trial").exists())

    def test_preserve_other_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "drainage"
            out.mkdir()
            with self.assertRaises(FileExistsError):
                bd.build(ROOT / "data", out.parent)
            self.assertFalse(list(out.iterdir()))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        FOLDER = Path(sys.argv.pop(1))
    unittest.main()
