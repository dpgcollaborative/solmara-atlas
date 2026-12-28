"""Cross-check the current atlas inputs, operational routing and release."""

import csv
from collections import Counter
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

import networkx as nx
import numpy as np
from osgeo import ogr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import current_model as cm  # noqa: E402
import national_catalog as nc  # noqa: E402


class Rules(unittest.TestCase):
    def test_combine_only_when_both_soils_and_all_dimensions_flag_a_crossing(self):
        rows = [
            dict(crossing_id=c, scenario=s, flag=f)
            for c, s, f in [
                ("C1", "cyclone", "all"),
                ("C1", "drained", "all"),
                ("C1", "rainy", "upper"),
                ("C2", "cyclone", "all"),
                ("C2", "drained", "central"),
                ("C2", "rainy", "none"),
            ]
        ]
        sets = cm.restrictions(rows)
        self.assertEqual(sets["inspect"], ["C1"])
        self.assertEqual(sets["combined"], ["C1", "FR-01", "FR-02"])
        self.assertEqual(sets["expanded"], ["C1", "C2", "FR-01", "FR-02"])
        with self.assertRaisesRegex(ValueError, "crossing"):
            cm.restrictions(rows[:-2])

    def test_projected_barrier_lines_keep_both_endpoints(self):
        r = dict(
            step_id="X",
            x1=275000,
            y1=8922200,
            x2=275100,
            y2=8922100,
            crossing_id="K",
            flagged=1,
        )
        with patch.object(cm, "csv_rows", return_value=[r]):
            rows = cm.rows_from_source("care_steps", ROOT, {})
            self.assertEqual(rows[0]["xy"], [(275000, 8922200), (275100, 8922100)])

    def test_capacity_bounds_keep_the_assignment_rule_visible(self):
        rows = cm.capacity_checks(
            json.loads((ROOT / "data/studies/care/summary.json").read_text())
        )
        self.assertEqual(len(rows), 8)
        row = next(r for r in rows if r["id"] == "max_60/rainy_drive")
        self.assertEqual(row["maximum_served"] - row["served"], 48566)
        self.assertTrue(
            all(r["homes_55"] <= r["homes_60"] <= r["homes_65"] for r in rows)
        )

    def test_check_validates_installed_edition_before_rebuilding(self):
        with (
            patch.object(
                cm, "verify", side_effect=ValueError("Invalid manifest")
            ) as verify,
            patch.object(
                cm, "integrate", side_effect=AssertionError("Reached the rebuild first")
            ),
        ):
            with self.assertRaisesRegex(ValueError, "Invalid manifest"):
                cm.build(check=True)
            verify.assert_called_once_with(ROOT / "data/current")

    def test_mixed_study_inputs_fail_before_copy(self):
        with self.assertRaisesRegex(ValueError, "national.gpkg"):
            cm.check_study_inputs(
                "radio", {"inputs_sha256": {"national.gpkg": "wrong"}}, cm.BASE
            )
        with self.assertRaisesRegex(ValueError, "Missing"):
            cm.check_study_inputs("radio", {"inputs_sha256": {}}, cm.BASE)

    def test_only_newly_connected_or_newly_inside_the_hour_count(self):
        homes = {k: dict(residents=n) for k, n in zip("ABCDE", [2, 3, 5, 7, 11])}
        base = {"A": (62,), "B": (50,), "C": (73,)}
        relaxed = {"A": (59,), "B": (48,), "C": (69,), "D": (75,), "E": (57,)}
        self.assertEqual(cm.benefits(homes, base, relaxed), (18, 13))
        with self.assertRaisesRegex(ValueError, "worse"):
            cm.benefits(homes, relaxed, base)

    def test_values_preserve_identifiers_and_unknowns(self):
        self.assertEqual(cm.value("0"), 0)
        self.assertEqual(cm.value("001"), "001")
        self.assertEqual(cm.value("-1.018"), -1.018)
        self.assertIsNone(cm.value(""))
        self.assertEqual(cm.value("ST-0012"), "ST-0012")
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            cm.value("NaN")

    def test_reject_duplicate_and_unroutable_capacity_counts(self):
        r = dict(
            place_id="A",
            residents=100,
            homes_within_hour=40,
            served=35,
            unmet=5,
            beyond_hour=39,
            unreachable=20,
            unknown=1,
        )
        cm.check_home(r)
        with self.assertRaisesRegex(ValueError, "resident"):
            cm.check_home(dict(r, unmet=4, served=36, unknown=0))
        with self.assertRaisesRegex(ValueError, "resident"):
            cm.check_home(dict(r, served=36))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            cm.indexed([r, r], "place_id")


def check_routes(db, cases):
    # Rebuild a parallel-edge graph using NetworkX, independently of Router.
    stops = dict(db.execute("select id,node_id from net_stops"))
    crossings = dict(db.execute("select id,node_id from net_crossings"))
    for name, closed in cases.items():
        blocked = {crossings[k] for k in closed if k in crossings}
        g = nx.MultiGraph()
        g.add_nodes_from(set(stops.values()) - blocked)
        for a, b, ferry, cost in db.execute(
            "select from_node,to_node,ferry_id,rainy_mixed_min from net_edges where rainy_mixed_min is not null"
        ):
            if a not in blocked and b not in blocked and ferry not in closed:
                g.add_edge(a, b, weight=cost)
        destinations = [
            stops[k]
            for (k,) in db.execute(
                "select id from services where kind like '%-hospital'"
            )
            if stops[k] not in blocked
        ]
        d = nx.multi_source_dijkstra_path_length(g, destinations)
        rows = db.execute(
            "select place_id,minutes from operational_access where scenario=? and category='hospital'",
            (name,),
        ).fetchall()
        assert len(rows) == 415
        for key, m in rows:
            expected = d.get(stops[key])
            assert (m is None and expected is None) or abs(m - expected) < 1e-6


def verify(folder):
    cm.verify(folder)
    path = folder / "solmara.gpkg"
    before = json.loads((cm.BASE / "catalog.json").read_text())
    layers = nc.describe(path)
    for k, r in before["layers"].items():
        assert r["sha256"] == layers[k]["sha256"], k
    with ogr.Open(str(path)) as data:
        for name in set(layers) - set(before["layers"]):
            if layers[name]["geometry"]:
                for f in data.GetLayerByName(name):
                    shape = f.geometry()
                    assert shape and not shape.IsEmpty() and shape.IsValid(), (
                        name,
                        f["id"],
                    )
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        summary = json.loads((folder / "summary.json").read_text())
        rows = list(map(dict, db.execute("select * from current_places")))
        assert len(rows) == 415 and sum(r["residents"] for r in rows) == 1318200
        assert Counter(r["assessment"] for r in rows) == {
            "stronger": 65,
            "marginal": 38,
            "below": 218,
            "uncertain": 94,
        }
        assert sum(r["mobile"] == "unknown" for r in rows) == 211
        for r in rows:
            cm.check_home(r)
            assert (
                (r["water"] == "piped")
                == (r["peak_low"] is not None)
                == (r["outage_low"] is not None)
            )
            assert np.isclose(
                r["capacity_pct"], 100 * r["served"] / r["residents"], atol=0.001
            )
            assert (
                r["stress_min"] is None or r["stress_min"] >= r["hospital_min"] - 1e-6
            )
        assert sum(r["peak_low"] or 0 for r in rows) == 83
        assert sum(r["outage_low"] or 0 for r in rows) == 44
        assert all(
            15 <= r["pressure_m"] <= 40.01 for r in rows if r["pressure_m"] is not None
        )
        assert len(summary["restrictions"]["inspect"]) == 7
        assert (
            db.execute(
                "select unreachable from inspection_sensitivity where scenario='expanded' and parameter='rougher'"
            ).fetchone()[0]
            == 354862
        )
        assert (
            db.execute("select count(*) from inspection_sensitivity").fetchone()[0] == 8
        )
        assert (
            db.execute("select count(*) from restoration").fetchone()[0]
            == 27 + 36 + 153
        )
        for n, k in [(9, "combined"), (18, "expanded")]:
            assert (
                db.execute(
                    "select count(*) from restoration where scenario=? and asset_b is not null",
                    (k,),
                ).fetchone()[0]
                == n * (n - 1) // 2
            )
        assert (
            db.execute(
                "select max(new_within_hour) from restoration where scenario='combined' and asset_b is null"
            ).fetchone()[0]
            == 104824
        )
        check_routes(db, summary["restrictions"])
        assert (
            db.execute("select count(*) from operational_access").fetchone()[0]
            == 415 * 4 * 8
        )
        assert db.execute("select count(*) from service_readiness").fetchone()[0] == 70
        assert db.execute("select count(*) from water_tanks").fetchone()[0] == 98
        assert (
            db.execute(
                "select count(*) from water_elevation where revised_min_m<15"
            ).fetchone()[0]
            == 5
        )
        assert (
            db.execute("select sum(fixed_empty) from water_curves").fetchone()[0] == 3
        )
        assert db.execute("select count(*) from water_elevation").fetchone()[0] == 176
        for row in db.execute("""
        SELECT s.id,s.reconnected,s.new_within_hour,
         coalesce(sum(case when b.minutes is null then b.residents else 0 end),0) as restored,
         coalesce(sum(case when (b.minutes>60 or b.minutes is null) and a.minutes<=60 then b.residents else 0 end),0) as inside
        FROM restoration s left join restoration_changes a on s.id=a.run_id
        left join operational_access b on a.before_id=b.id group by s.id
        """):
            assert (
                row["restored"] == row["reconnected"]
                and row["inside"] == row["new_within_hour"]
            ), row["id"]
        assert (
            db.execute("select count(loss_db) from radio_paths").fetchone()[0] == 12032
        )
        assert (
            db.execute(
                "select sum(both) from radio_retrofits where site_id='M-ST-0721'"
            ).fetchone()[0]
            == 9
        )
        assert db.execute("select count(*) from storm_crossings").fetchone()[0] == 513
        assert db.execute("select count(*) from care_access").fetchone()[0] == 3320
        assert layers["care_steps"]["crs"] == "EPSG:32744"
        assert tuple(
            db.execute("select count(*),sum(flagged) from care_steps").fetchone()
        ) == (458, 88)
        assert tuple(
            db.execute(
                "select sum(reference),sum(screened),sum(loss) from care_barriers"
            ).fetchone()
        ) == (531007, 522804, 8203)
        assert not db.execute(
            "select b.place_id from care_barriers b join current_places p on p.id=b.place_id where b.reference!=p.homes_within_hour or b.screened!=p.screened_homes or b.loss<0 limit 1"
        ).fetchone()
        for site, count, assigned, limit in db.execute(
            "select s.id,count(*),coalesce(sum(c.served),0),s.capacity from care_sites s left join care_flows c on c.hospital_id=s.id group by s.id"
        ):
            assert (
                count >= 1
                and assigned <= limit
                and assigned
                == db.execute(
                    "select served from care_sites where id=?", (site,)
                ).fetchone()[0]
            )
        with (folder / "current_places.csv").open() as stream:
            exported = {r["id"]: r for r in csv.DictReader(stream)}
        assert len(exported) == 415
        for r in rows:
            assert int(exported[r["id"]]["served"]) == r["served"]
    print(
        f"Verified {len(layers)} layers and all parent fingerprints. NetworkX agreed on {415 * 4:,} hospital searches."
    )


if __name__ == "__main__":
    out = (
        Path(sys.argv.pop(1))
        if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
        else None
    )
    tests = unittest.main(exit=False)
    if not tests.result.wasSuccessful():
        sys.exit(1)
    if out:
        verify(out)
