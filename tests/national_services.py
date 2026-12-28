"""Check interdependent lifelines, terrain visibility and travel-time scenarios."""

from pathlib import Path
import csv
import sys
import unittest

from osgeo import gdal
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import national_services as ns  # noqa: E402
import national_catalog as nc  # noqa: E402


class SupplyRules(unittest.TestCase):
    def test_mobile_unknown_and_offline_distinct(self):
        self.assertEqual(ns.connection("unknown"), "unknown")
        self.assertEqual(ns.connection("none"), "offline")
        self.assertEqual(ns.connection("voice-only"), "voice-sms")
        self.assertEqual(ns.connection("patchy-4g"), "intermittent")
        with self.assertRaises(ValueError):
            ns.connection("5G?")

    def test_service_categories(self):
        self.assertIn("primary", ns.groups("combined-school"))
        self.assertNotIn("hospital", ns.groups("health-centre"))
        self.assertIn("hospital", ns.groups("referral-hospital"))
        self.assertIn("civil", ns.groups("cr-office"))
        self.assertNotIn("civil", ns.groups("outreach"))

    def test_network_specific_closure(self):
        self.assertEqual(ns.disruption("grid-backup", True), "backup")
        self.assertEqual(ns.disruption("solar-battery", True), "independent")
        self.assertEqual(ns.disruption("grid", True), "interrupted")
        self.assertEqual(ns.disruption("grid", False), "normal")

    def test_distribution_denominators(self):
        samples = [
            {"minutes": 15, "residents": 19},
            {"minutes": None, "residents": 33},
            {"minutes": 89, "residents": 92},
        ]
        counts = ns.summarize(samples)
        self.assertEqual(counts["within60"], 19)
        self.assertEqual(counts["within120"], 111)
        self.assertEqual(counts["unreachable"], 33)
        self.assertEqual(counts["population"], 144)


class Services(unittest.TestCase):
    def setUp(self):
        self.db = nc.read(OUT / "national.gpkg")
        self.addCleanup(self.db.close)
        self.q = self.db.execute

    def test_continuity(self):
        self.assertEqual(self.q("select count(*) from availability").fetchone()[0], 415)
        self.assertEqual(
            self.q("select count(*) from facility_supply").fetchone()[0], 70
        )
        self.assertEqual(
            self.q(
                "select count(*) from availability where water='piped' and (crest_m is null or crest_m>100 or trough_m < -180)"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.q(
                "select count(*) from availability a join places p on p.place_id=a.id where p.mobile!=a.mobile"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.q(
                "select sum(residents) from availability where mobile='unknown'"
            ).fetchone()[0],
            324926,
        )
        with (ROOT / "data/context/facilities.csv").open() as f:
            for r in csv.DictReader(f):
                self.assertEqual(
                    self.q(
                        "select power, connection from facility_supply where id=?",
                        (r["id"],),
                    ).fetchone(),
                    (r["power"], r["connection"]),
                )
        self.assertEqual(
            self.q("select power from facility_supply where id='SC-010'").fetchone()[0],
            "solar-battery",
        )
        self.assertEqual(
            self.q(
                "select count(*) from utility_links u join net_edges e on e.id=u.edge_id where e.kind='ferry'"
            ).fetchone()[0],
            0,
        )
        self.assertGreater(
            self.q("select count(*) from utility_links where water=1").fetchone()[0], 0
        )
        self.assertGreater(
            self.q("select count(*) from availability where supply='grid'").fetchone()[
                0
            ],
            50,
        )
        self.assertEqual(
            self.q(
                "select count(*) from availability where id in ('ST-0187','ST-0739','ST-0904') and supply='grid'"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.q(
                "select count(*) from availability where (supply='grid') != (power_source is not null)"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.q(
                "select count(*) from availability where (water='piped') != (water_source is not null)"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.q(
                "select count(*) from utility_routes a join utility_links b on a.link_id=b.id where (a.utility='water' and b.water=0) or (a.utility='power' and b.power=0)"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.q(
                "select count(*) from availability a join places p on a.id=p.place_id join places w on a.water_source=w.place_id where p.commune_code!=w.commune_code"
            ).fetchone()[0],
            0,
        )

    def test_radio(self):
        with gdal.ExceptionMgr(), gdal.Open(str(OUT / "visibility.tif")) as ds:
            self.assertEqual(ds.GetSpatialRef().GetAuthorityCode(None), "32744")
            a = ds.ReadAsArray()
            self.assertTrue(np.all((a <= 29) | (a == 255)))
            self.assertTrue(np.any((a >= 2) & (a <= 29)))
        self.assertEqual(self.q("select count(*) from tower_supply").fetchone()[0], 29)
        self.assertTrue(
            self.q(
                "select sum(residents) from availability where visible_masts>0"
            ).fetchone()[0]
            > 0
        )

    def test_access(self):
        q = self.q
        for scenario in ns.RUNS:
            self.assertEqual(
                q(
                    f"""SELECT count(*) FROM hospital_access h JOIN service_access a ON h.id=a.place_id
                WHERE a.category='hospital' AND a.scenario=? AND h.{scenario}_site IS NOT a.service_id""",
                    (scenario,),
                ).fetchone()[0],
                0,
            )
        self.assertEqual(
            q("select count(*) from service_access").fetchone()[0],
            415 * len(ns.CLASSES) * len(ns.RUNS),
        )
        self.assertEqual(
            q(
                "select count(*) from service_access where (minutes is null)!=(service_id is null) or minutes<0"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            q(
                "select count(*) from (select scenario,category from service_access group by 1,2 having sum(residents)!=1318200 or sum(households)!=313233 or count(distinct place_id)!=415)"
            ).fetchone()[0],
            0,
        )

        def trip(run):
            return q(
                "select minutes,wait_min from service_access where place_id='ST-0739' and category='hospital' and scenario=?",
                (run,),
            ).fetchone()

        self.assertEqual(trip("dry_mixed")[1], 25)
        self.assertEqual(trip("rainy_mixed")[1], 65)
        self.assertGreater(trip("rainy_mixed")[0], trip("dry_mixed")[0])
        self.assertIsNone(trip("pyr_suspended")[0])
        self.assertIsNone(trip("dry_walk")[0])
        self.assertEqual(
            q("""select count(*) from service_access d join service_access w using(place_id,category)
          where d.scenario='dry_mixed' and w.scenario='rainy_mixed' and w.minutes<d.minutes-0.01""").fetchone()[
                0
            ],
            0,
        )
        self.assertEqual(
            q(
                "select sum(authored),sum(planned) from district_supply where service='hospitals'"
            ).fetchone(),
            (5, 14),
        )
        self.assertEqual(
            q("select count(*) from district_supply where authored>planned").fetchone()[
                0
            ],
            0,
        )
        self.assertEqual(
            q(
                "select sum(planned) from district_supply where service='primarySchools'"
            ).fetchone()[0],
            620,
        )
        self.assertEqual(q("select count(*) from district_supply").fetchone()[0], 132)


if __name__ == "__main__":
    OUT = (
        Path(sys.argv.pop(1))
        if len(sys.argv) > 1 and sys.argv[1] != "SupplyRules"
        else ROOT / "data/national"
    )
    unittest.main()
