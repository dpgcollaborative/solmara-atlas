"""Portable simulation and sensitivity checks."""

import sys
import json
from pathlib import Path
import unittest
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import national_impact as impact  # noqa: E402
import national_catalog as nc  # noqa: E402


class Analysis(unittest.TestCase):
    def setUp(self):
        self.db = nc.read(PACK)
        self.addCleanup(self.db.close)

    def test_outage_and_invalid_asset(self):
        with self.assertRaisesRegex(ValueError, "Unknown"):
            impact.outage(self.db, "power", "not-an-asset")
        worst = impact.rank(self.db, "power")[0]
        simulated = impact.outage(self.db, "power", worst["id"])
        self.assertEqual(simulated["residents"], worst["residents"])
        self.assertEqual(simulated["places"], worst["places"])
        self.assertGreater(simulated["residents"], 10000)
        self.assertEqual(len(set(simulated["place_ids"])), simulated["places"])
        self.assertEqual(simulated["sites"], sum(simulated["facility_state"].values()))
        self.assertEqual(
            sum(r["residents"] for r in impact.rank(self.db, "mast")),
            self.db.execute(
                "select sum(residents) from availability where visible_masts=1"
            ).fetchone()[0],
        )
        for kind in ("water", "fibre", "mast"):
            lead = impact.rank(self.db, kind)[0]
            self.assertEqual(
                impact.outage(self.db, kind, lead["id"])["residents"], lead["residents"]
            )

    def test_reach_sensitivity(self):
        a = impact.sensitivity(self.db, "hospital", "rainy_mixed")
        self.assertLess(a["via_anchor"]["within60"], a["anchor"]["within60"])
        self.assertLess(a["slower"]["within60"], a["anchor"]["within60"])
        self.assertGreater(a["faster"]["within60"], a["anchor"]["within60"])
        self.assertEqual(a["anchor"]["population"], 1318200)
        self.assertEqual(a["anchor"]["unreachable"], 0)
        self.assertEqual(a["via_anchor"]["population"], 1318200)
        self.assertGreater(a["via_anchor"]["within60"], 0)

    def test_cli(self):
        cli = ROOT / "scripts/national_impact.py"
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(cli),
                str(PACK),
                "access",
                "hospital",
                "pyr_suspended",
            ],
            capture_output=True,
            check=True,
        )
        self.assertEqual(json.loads(proc.stdout)["anchor"]["unreachable"], 10218)
        self.assertEqual(proc.stderr, b"")
        proc = subprocess.run(
            [sys.executable, "-B", str(cli), str(PACK), "fail", "water", "404"],
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"Unknown", proc.stderr)
        self.assertNotIn(b"Traceback", proc.stderr)


if __name__ == "__main__":
    PACK = Path(sys.argv.pop(1)) / "national.gpkg"
    unittest.main()
