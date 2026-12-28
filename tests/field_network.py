"""Cross-edition tests of the shipped routing, planning and utility data."""

from pathlib import Path
import json
import csv
import sys
import unittest
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from national_transport import Router  # noqa: E402
import national_catalog as nc  # noqa: E402
import site_market  # noqa: E402

FIELD = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else ROOT / "data/field"
PACKAGE = FIELD / "solmara.gpkg"
BEFORE = ROOT / "data/current/solmara.gpkg"


class Network(unittest.TestCase):
    def test_travel(self):
        with (FIELD / "facility-travel.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 21000)
        with (ROOT / "data/country/facility-travel.csv").open() as stream:
            self.assertEqual(
                [tuple(r.values())[:4] for r in rows],
                [tuple(r.values())[:4] for r in csv.DictReader(stream)],
            )
        trips = json.loads((FIELD / "market/journeys.json").read_text())
        self.assertEqual(len(trips), 8)
        for t in trips:
            self.assertEqual(t["steps"][-1]["mode"], "walk")
            self.assertAlmostEqual(t["metres"], sum(s["metres"] for s in t["steps"]))
            self.assertEqual(t["steps"][-1]["name"], t["destination"])
        with (FIELD / "crossings.csv").open() as stream:
            self.assertEqual(len(list(csv.DictReader(stream))), 1050)

    def test_graph(self):
        router = Router(PACKAGE)
        parent = Router(BEFORE)
        market = site_market.replacement()
        self.assertEqual(
            router.edges.keys(),
            parent.edges.keys() - market.remove_edges | market.edges.keys(),
        )
        self.assertEqual(
            {k for k in router.stops if router.stops[k] != parent.stops[k]},
            {"MK-001", "AT-002", "ST-0516"},
        )
        for stop in ("MK-001", "AT-002"):
            for season in ("dry", "rainy"):
                for mode in ("mixed", "walk"):
                    self.assertGreater(
                        router.targets([stop], mode, season)["ST-0516"][0], 0
                    )
                # In the existing API, drive permits a final walk but no ferry.
                path = router.route("HH-0000001", stop, "drive", season)
                self.assertEqual(path["steps"][-1]["mode"], "walk")
                self.assertTrue(any(step["mode"] == "drive" for step in path["steps"]))
                self.assertFalse(any(step["mode"] == "ferry" for step in path["steps"]))
        with closing(nc.read(PACKAGE)) as db:
            self.assertEqual(
                db.execute("""select count(*) from net_nodes n left join (
                 select node, count(*) degree from (select from_node node from net_edges union all
                 select to_node from net_edges) group by node) d on n.id=d.node
                 where n.degree is not d.degree""").fetchone()[0],
                0,
            )
            for k in (
                "adm0",
                "adm1",
                "adm2",
                "adm3",
                "places",
                "residential_points",
            ):
                with closing(nc.read(BEFORE)) as parent_db:
                    self.assertEqual(list(nc.rows(db, k)), list(nc.rows(parent_db, k)))

    def test_atm_is_a_point_service_on_the_east_wall(self):
        with closing(nc.read(PACKAGE)) as db, closing(nc.read(BEFORE)) as parent:
            old = dict(nc.rows(parent, "services"))
            self.assertEqual(
                {k for k, digest in nc.rows(db, "services") if old.get(k) != digest},
                {"AT-002"},
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM services").fetchone()[0], 70
            )
            self.assertIn(
                "modelled connection",
                db.execute(
                    "SELECT description FROM gpkg_contents WHERE table_name='service_readiness'"
                ).fetchone()[0],
            )
        from osgeo import ogr
        from pyproj import Transformer

        with ogr.Open(str(PACKAGE)) as dataset:
            project = Transformer.from_crs(4326, 32744, always_xy=True).transform

            def site(layer, field="id"):
                return next(
                    r for r in dataset.GetLayerByName(layer) if r[field] == "AT-002"
                )

            registered = site("addresses", "site_id")
            door = registered.geometry().GetPoint_2D()
            for name in (
                "services",
                "facility_supply",
                "service_readiness",
                "net_stops",
            ):
                feature = site(name)
                xy = feature.geometry().GetPoint_2D()
                self.assertAlmostEqual(project(*xy)[0], door[0], places=5)
                self.assertAlmostEqual(project(*xy)[1], door[1], places=5)
                if name == "services":
                    self.assertEqual(xy, (feature["longitude"], feature["latitude"]))
                    self.assertIn("east", feature["placement"])
        self.assertIn(
            "settlement stops",
            json.loads((FIELD / "planning.json").read_text())["objective"],
        )

    def test_registry_and_routes(self):
        catalog = json.loads((FIELD / "catalog.json").read_text())
        self.assertEqual(catalog["release"], "2026.8")
        self.assertEqual(catalog["layers"], nc.describe(PACKAGE))
        nc.validate_links(PACKAGE, catalog["joins"])
        with closing(nc.read(PACKAGE)) as db:
            self.assertEqual(db.execute("pragma integrity_check").fetchone(), ("ok",))
            self.assertEqual(
                db.execute("select count(*) from service_access").fetchone()[0], 23240
            )
            self.assertEqual(
                db.execute("select count(*) from operational_access").fetchone()[0],
                13280,
            )
            self.assertEqual(
                db.execute("select count(*) from walk_access").fetchone()[0], 32652
            )
            self.assertEqual(
                db.execute("""with paths as (select r.*,lag(to_node) over(partition by place_id,utility order by seq) prior
             from utility_routes r) select count(*) from paths r join utility_links u on r.link_id=u.id join net_edges e on u.edge_id=e.id
             where (prior is not null and prior<>r.from_node) or r.from_node not in(e.from_node,e.to_node)
             or r.to_node not in(e.from_node,e.to_node) or r.from_node=r.to_node or abs(u.length_m-e.length_m)>.001""").fetchone()[
                    0
                ],
                0,
            )
            r = Router(PACKAGE)
            for key, run in catalog["scenarios"].items():
                times = r.targets(
                    [
                        x[0]
                        for x in db.execute(
                            "select id from services where kind like '%-hospital'"
                        )
                    ],
                    run["mode"],
                    run["season"],
                    run.get("closures", []),
                )
                q = "select place_id,minutes,service_id from {} where scenario=? and category='hospital'"
                table = (
                    "operational_access"
                    if key in {"combined", "expanded", "inspect", "sailings_paused"}
                    else "service_access"
                )
                rows = db.execute(q.format(table), (key,)).fetchall()
                self.assertEqual(len(rows), 415, key)
                for place, minutes, site in rows:
                    self.assertEqual(
                        (minutes, site),
                        (times[place][0], times[place][3])
                        if place in times
                        else (None, None),
                    )


if __name__ == "__main__":
    unittest.main()
