"""Verify the propagation study against the national register and Py1812."""

import csv
from collections import Counter
import json
import math
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import radio_paths as radio  # noqa: E402


def rows(path):
    with path.open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src))


class Profiles(unittest.TestCase):
    def test_retrofit_preserves_better_existing_signal(self):
        area = dict(place_id="x", rsrp_100m_dbm=-100, rsrp_50m_dbm=-117)
        candidate = dict(site_id="y", loss_db=140, loss_50m_db=113)
        r = radio.retrofit(area, candidate, False)
        self.assertEqual(r["new_100m_dbm"], -100)
        self.assertEqual((r["crossed_100m"], r["crossed_50m"], r["both"]), (0, 1, 0))
        self.assertIsNone(radio.retrofit(area, candidate, True)["both"])

    def test_instability_and_unmodelled_nearby_site(self):
        fixed = dict(
            place_id="here", site_id="a", rsrp_dbm=-100, screen="stronger", too_close=0
        )
        weaker = dict(fixed, site_id="b", rsrp_dbm=-110, screen="marginal")
        self.assertEqual(radio.sampling(fixed, fixed)["assessment"], "stronger")
        self.assertEqual(radio.sampling(fixed, weaker)["assessment"], "uncertain")
        short = dict(fixed, too_close=1)
        self.assertEqual(radio.sampling(short, short)["assessment"], "uncertain")

    def test_reference_loss_precision(self):
        samples = [["Lb (dB)", "Eq (69)", "", "142.5000000"]]
        self.assertAlmostEqual(
            radio.reference_error(samples, 142.50000004), 4e-8, delta=1e-12
        )
        with self.assertRaisesRegex(ValueError, "reference loss"):
            radio.reference_error(samples, 142.5001)

    def test_sea_crossings(self):
        d = np.arange(9) / 10
        tx, rx = radio.coast(d, np.array([3, 3, 1, 1, 3, 1, 3, 3, 3]))
        self.assertAlmostEqual(tx, 0.15)
        self.assertAlmostEqual(rx, 0.25)
        self.assertEqual(radio.coast(d, np.full(9, 4)), (500, 500))

    def test_great_circle(self):
        d, lon, lat = radio.arc((79.1, -10.0), (80.1, -10.5))
        self.assertAlmostEqual(d[0], 0)
        self.assertLessEqual(max(np.diff(d)), 0.100001)
        np.testing.assert_allclose(lon[[0, -1]], [79.1, 80.1])
        np.testing.assert_allclose(lat[[0, -1]], [-10.0, -10.5])
        self.assertLess(lat[len(d) // 2], -10.25)
        self.assertGreaterEqual(len(radio.arc((79, -10), (79.0025, -10))[0]), 5)
        finer = radio.arc((79.1, -10.0), (80.1, -10.5), step_m=50)[0]
        self.assertAlmostEqual(finer[-1], d[-1])
        self.assertLessEqual(max(np.diff(finer)), 0.050001)

    def test_thresholds(self):
        self.assertEqual(radio.screen(None), "unmodelled")
        self.assertEqual(radio.screen(-115.01), "below")
        self.assertEqual(radio.screen(-115), "marginal")
        self.assertEqual(radio.screen(-105), "stronger")
        with self.assertRaises(ValueError):
            radio.screen(math.nan)

    def test_voice_sites_are_a_separate_upgrade(self):
        paths = [
            dict(site_id="voice", loss_db=90, distance_km=5, service="voice-only"),
            dict(site_id="data", loss_db=130, distance_km=21, service="patchy-4g"),
        ]
        self.assertEqual(radio.strongest({}, paths, "baseline")["site_id"], "data")
        self.assertEqual(radio.strongest({}, paths, "all_sites")["site_id"], "voice")
        self.assertEqual(
            radio.strongest({}, paths, "radius_16km")["screen"], "unmodelled"
        )
        self.assertAlmostEqual(
            radio.strongest({}, paths, "baseline")["rsrp_dbm"], -106.7815125
        )

    def test_water_and_clutter(self):
        terrain = radio.Terrain()
        # Sample lake, sea, woodland and settlement cells between dry endpoints.
        xy = []
        for mask in (
            terrain.water == 0,
            terrain.water == 2,
            terrain.water == -9999,
            terrain.clutter == 15,
            terrain.clutter == 10,
            terrain.water == 0,
        ):
            cells = np.argwhere(mask)
            row, col = cells[len(cells) // 2] * (4 if mask.shape == (361, 361) else 1)
            xy.append(
                (
                    terrain.left + (col + 0.5) * terrain.dx,
                    terrain.top - (row + 0.5) * terrain.dy,
                )
            )
        heights, clutter, zones = terrain.sample(*np.array(xy).T)
        self.assertNotEqual(zones[1], 1)
        self.assertEqual(zones[2], 1)
        self.assertEqual(heights[2], 0)
        np.testing.assert_array_equal(clutter, [0, 0, 0, 15, 10, 0])


class Study(unittest.TestCase):
    def test_full_build(self):
        with TemporaryDirectory() as tmp:
            results = Path(tmp) / "radio"
            command = [
                sys.executable,
                "-B",
                str(ROOT / "scripts/radio_paths.py"),
                str(results),
            ]
            run = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stderr, "")
            retry = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(retry.returncode, 0)
            self.assertIn("already exists", retry.stderr)
            self.check_results(results)
            for name in (
                "places.csv",
                "paths.csv",
                "stations.csv",
                "sampling.csv",
                "retrofit.csv",
            ):
                self.assertEqual(
                    (results / name).read_bytes(),
                    (ROOT / "data/studies/radio" / name).read_bytes(),
                )

    def check_results(self, results):
        audit = json.loads((results / "audit.json").read_text())
        self.assertEqual(audit["model"], "ITU-R P.1812-8")
        self.assertEqual(audit["validation"]["profiles"], 19)
        self.assertEqual(audit["validation"]["cases"], 63)
        self.assertLessEqual(audit["validation"]["max_error_db"], 1e-8)
        db = sqlite3.connect(
            (ROOT / "data/national/national.gpkg").as_uri() + "?mode=ro", uri=True
        )
        try:
            service = {
                key: (mobile, visible, review)
                for key, mobile, visible, review in db.execute(
                    "SELECT id,mobile,visible_masts,review FROM availability"
                )
            }
            sites = dict(db.execute("SELECT site_id,height_m FROM masts"))
            lte = {
                r[0]
                for r in db.execute(
                    "SELECT site_id FROM masts WHERE service LIKE '%-4g'"
                )
            }
        finally:
            db.close()
        stations = rows(results / "stations.csv")
        self.assertEqual({s["site_id"]: int(s["height_m"]) for s in stations}, sites)
        paths = rows(results / "paths.csv")
        self.assertEqual(len(paths), 415 * 29)
        self.assertEqual(
            len({(p["place_id"], p["site_id"]) for p in paths}), len(paths)
        )
        excluded = [p for p in paths if float(p["distance_km"]) < 0.25]
        self.assertEqual(len(excluded), 3)
        self.assertTrue(all(not p["loss_db"] for p in excluded))
        by_place = {key: [] for key in service}
        for path in paths:
            self.assertIn(path["site_id"], sites)
            if path["loss_db"]:
                by_place[path["place_id"]].append(path)
                self.assertEqual(
                    int(path["samples"]),
                    sum(
                        int(path[c])
                        for c in ("inland_samples", "coastal_samples", "sea_samples")
                    ),
                )
                self.assertEqual(
                    bool(path["tx_coast_km"]), bool(int(path["sea_samples"]))
                )
                if path["tx_coast_km"]:
                    self.assertLess(
                        float(path["tx_coast_km"]) + float(path["rx_coast_km"]),
                        float(path["distance_km"]),
                    )
                self.assertGreaterEqual(int(path["samples"]), 5)
                self.assertLessEqual(
                    float(path["distance_km"]), (int(path["samples"]) - 1) / 10
                )
        places = rows(results / "places.csv")
        scenarios = {
            "baseline",
            "bare",
            "high_band",
            "low_power",
            "radius_16km",
            "raised",
            "all_sites",
        }
        self.assertEqual(len(places), 415 * len(scenarios))
        self.assertEqual(
            {(p["place_id"], p["scenario"]) for p in places},
            {(key, s) for key in service for s in scenarios},
        )
        baseline = [r for r in places if r["scenario"] == "baseline"]
        sampling = rows(results / "sampling.csv")
        self.assertEqual(len(sampling), len(service))
        self.assertEqual({r["place_id"] for r in sampling}, set(service))
        self.assertEqual(Counter(r["assessment"] for r in sampling), audit["sampling"])
        baseline_by_id = {r["place_id"]: r for r in baseline}
        candidates = rows(results / "retrofit.csv")
        self.assertEqual(len(candidates), 415 * 5)
        self.assertEqual(
            {(r["place_id"], r["site_id"]) for r in candidates},
            {(key, site) for key in service for site in sites.keys() - lte},
        )
        links = {(p["place_id"], p["site_id"]): p for p in paths}
        paired = {p["place_id"]: p for p in sampling}
        for r in candidates:
            p = links[r["place_id"], r["site_id"]]
            old = paired[r["place_id"]]
            close = not p["loss_db"] or int(baseline_by_id[r["place_id"]]["too_close"])
            self.assertEqual(int(r["too_close"]), int(close))
            if close:
                self.assertEqual(
                    (r["new_100m_dbm"], r["new_50m_dbm"], r["both"]), ("", "", "")
                )
                continue
            for step, col in [("100m", "loss_db"), ("50m", "loss_50m_db")]:
                before = float(old[f"rsrp_{step}_dbm"])
                after = max(before, 51 - 10 * math.log10(600) - float(p[col]))
                self.assertEqual(float(r[f"old_{step}_dbm"]), before)
                self.assertAlmostEqual(
                    float(r[f"new_{step}_dbm"]), after, delta=0.000002
                )
                self.assertEqual(int(r[f"crossed_{step}"]), int(before < -115 <= after))
            self.assertEqual(
                int(r["both"]), int(r["crossed_100m"]) * int(r["crossed_50m"])
            )
        for r in sampling:
            key = r["place_id"]
            original = baseline_by_id[key]
            self.assertEqual(r["screen_100m"], original["screen"])
            self.assertEqual(r["site_100m"], original["site_id"])
            self.assertEqual(r["rsrp_100m_dbm"], original["rsrp_dbm"])
            links = [p for p in by_place[key] if p["site_id"] in lte]
            best = min(links, key=lambda p: float(p["loss_50m_db"]))
            self.assertEqual(r["site_50m"], best["site_id"])
            fine = 51 - 10 * math.log10(600) - float(best["loss_50m_db"])
            self.assertAlmostEqual(float(r["rsrp_50m_dbm"]), fine, delta=0.000002)
            self.assertEqual(r["screen_50m"], radio.screen(fine))
            changed = r["screen_50m"] != r["screen_100m"]
            self.assertEqual(int(r["changed"]), int(changed))
            self.assertEqual(
                r["assessment"],
                "uncertain"
                if changed or int(original["too_close"])
                else original["screen"],
            )
        self.assertEqual(
            Counter(r["review"] for r in baseline),
            {
                "service-shadow": 12,
                "visible-gap": 9,
                "unassessed": 211,
                "consistent": 183,
            },
        )
        self.assertTrue(
            all(
                r["screen"] != "unmodelled" and not int(r["too_close"])
                for r in baseline
                if r["review"] in {"service-shadow", "visible-gap"}
            )
        )
        for row in places:
            key, scenario = row["place_id"], row["scenario"]
            self.assertEqual(
                service[key], (row["mobile"], int(row["visible_masts"]), row["review"])
            )
            valid = by_place[key]
            if scenario != "all_sites":
                valid = [p for p in valid if p["site_id"] in lte]
            if scenario == "radius_16km":
                valid = [p for p in valid if float(p["distance_km"]) <= 16]
            self.assertEqual(int(row["paths"]), len(valid))
            if not valid:
                self.assertEqual((row["screen"], row["rsrp_dbm"]), ("unmodelled", ""))
                continue
            col = {
                "bare": "bare_db",
                "high_band": "high_band_db",
                "raised": "raised_db",
            }.get(scenario, "loss_db")
            best = min(valid, key=lambda p: float(p[col]))
            self.assertEqual(best["site_id"], row["site_id"])
            rsrp = 46 + 15 - 3 - 10 * math.log10(600) - 3 - 4 - float(best[col])
            if scenario == "low_power":
                rsrp -= 6
            self.assertAlmostEqual(float(row["rsrp_dbm"]), rsrp, delta=0.000002)
            self.assertEqual(
                row["screen"],
                "stronger" if rsrp >= -105 else "marginal" if rsrp >= -115 else "below",
            )


if __name__ == "__main__":
    unittest.main()
