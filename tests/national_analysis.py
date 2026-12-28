"""Independent national analysis acceptance and fault injection."""

import sys
import json
from pathlib import Path
import unittest
from contextlib import closing
from shutil import copyfile
from tempfile import TemporaryDirectory
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from osgeo import ogr  # noqa: E402

ogr.UseExceptions()
import national_analysis as na  # noqa: E402
import national_catalog as nc  # noqa: E402


class Analysis(unittest.TestCase):
    def test_native_routing_rejects_wrong_published_clock(self):
        with TemporaryDirectory() as work:
            package = Path(work) / "test.gpkg"
            copyfile(OUT / "national.gpkg", package)
            with closing(sqlite3.connect(package)) as db, db:
                db.execute(
                    "UPDATE service_access SET minutes=0 WHERE id='ST-0904/hospital/dry_mixed'"
                )
            with self.assertRaisesRegex(ValueError, "ST-0904"):
                na.routes(package)

    def test_geographic_scenarios(self):
        with closing(nc.read(OUT / "national.gpkg")) as db:
            q = db.execute
            self.assertEqual(q("select count(*) from walk_access").fetchone()[0], 32652)
            self.assertEqual(
                q("select count(*) from walk_paths").fetchone()[0],
                q(
                    "select count(*) from walk_access where status='estimated'"
                ).fetchone()[0],
            )
            self.assertEqual(
                q(
                    "select count(*) from walk_access where status='estimated' and (minutes is null or edge_id is null or hospital is null)"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                q(
                    "select count(*) from walk_paths p join walk_access w on w.id=p.id where w.status!='estimated'"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                q(
                    "select sum(min_time),sum(max_60) from hospital_candidates"
                ).fetchone(),
                (9, 9),
            )
            self.assertEqual(
                q(
                    "select count(*) from hospital_candidates c join services s on s.settlementId=c.id where s.kind like '%hospital'"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                q("select count(*) from planning_access").fetchone()[0], 415 * 2 * 4
            )
            self.assertEqual(
                q(
                    "select count(*) from planning_access where destination is not null and destination not in(select id from services union all select id from hospital_candidates)"
                ).fetchone()[0],
                0,
            )

    def test_surface_audit(self):
        forms = na.land_checks(OUT)
        self.assertEqual(forms["channels"], 13117)
        self.assertLess(forms["perched_max_m"], 2)
        self.assertEqual(forms["above_5m"], 0)
        self.assertGreater(forms["grades_400m"]["added"]["windows"], 9000)
        self.assertLess(forms["grades_400m"]["added"]["max_pct"], 25.01)
        self.assertEqual(forms["weighted_wet_cells"], 0)

    def test_metrics_and_routing(self):
        r = json.loads((OUT / "analysis.json").read_text())
        audit = r["audit"]
        self.assertEqual(audit["routing"]["verified"], 23240)
        self.assertLess(audit["routing"]["max_error_min"], 1e-6)
        # Six off-island service groups, twelve outer island places. Walk in
        # two seasons isolates both islands. Each suspension adds its own.
        self.assertEqual(audit["routing"]["unreachable"], 6 * (12 * 2 + 8 + 4))
        self.assertEqual(audit["geometry"]["invalid"], 0)
        self.assertEqual(audit["geometry"]["misassigned_places"], 0)
        self.assertLess(audit["geometry"]["adm3_gap_overlap_m2"], 1)
        self.assertGreater(audit["geometry"]["features"], 60000)
        self.assertLess(audit["terrain"]["slope_median_error_deg"], 1)
        self.assertEqual(
            audit["terrain"]["crosswalk_cells"], r["terrain"]["active_cells"]
        )
        self.assertGreater(audit["terrain"]["shared_dry_outside_largest"], 0)
        self.assertTrue(audit["routing"]["tools"].startswith("QGIS"))
        self.assertEqual(len(r["outages"]), 4)
        self.assertLess(
            r["access"]["rainy_mixed"]["hospital"]["within60"],
            r["access"]["dry_mixed"]["hospital"]["within60"],
        )
        self.assertEqual(r["access"]["pyr_suspended"]["hospital"]["unreachable"], 10218)
        self.assertEqual(r["access"]["nor_suspended"]["hospital"]["unreachable"], 8376)
        with closing(nc.read(OUT / "national.gpkg")) as db:
            self.assertEqual(
                db.execute("select sum(cells) from basin_crosswalk").fetchone()[0],
                r["terrain"]["active_cells"],
            )
            self.assertEqual(
                db.execute("select count(*) from model_links").fetchone()[0],
                len(nc.LINKS),
            )


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
