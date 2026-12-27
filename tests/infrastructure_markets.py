"""Check the I1 market calendar and the seasonal cargo screens on the sealed G2 graph."""

from collections import Counter
from contextlib import closing
import csv
from datetime import time
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_markets as markets  # noqa: E402

G2 = ROOT / "data/reference"
P1 = Path(os.environ.get("SOLMARA_POPULATION", ROOT / "data/population"))


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class Timing(unittest.TestCase):
    def test_arriving_early_waits_and_finishing_at_the_cutoff_misses(self):
        self.assertEqual(markets.ready(200, 30, 250, 300), (270, True))
        self.assertEqual(markets.ready(200, 79.9, 250, 300), (299.9, True))
        self.assertEqual(markets.ready(200, 80, 250, 300), (300, False))

    def test_fair_screen_uses_the_centre_and_the_dry_network(self):
        self.assertEqual(markets.local_tier(4999, 29.99, True), "")
        self.assertEqual(markets.local_tier(5000, 29.99, True), "weekly")
        self.assertEqual(markets.local_tier(1750, 30, False), "exchange")
        self.assertEqual(markets.local_tier(1750, 30, True), "weekly")


class Network(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir=os.environ.get("AGENT_SCRATCH"))
        cls.addClassCleanup(temp.cleanup)
        cls.out = Path(temp.name)
        cls.folder = cls.out / "markets"
        cls.summary = markets.build(G2, P1, cls.out)
        cls.sites = read(cls.folder / "sites.csv")
        cls.supply = read(cls.folder / "supply.csv")
        cls.locations = {r["place_id"]: r for r in cls.sites}
        cls.trips = {(r["run"], r["season"]): r for r in cls.supply}

    def test_national_market_mix_and_assumptions(self):
        sites = self.sites
        self.assertEqual(len(sites), len(self.locations))
        self.assertEqual(len(sites), len({r["site_id"] for r in sites}))
        self.assertEqual(len({r["district_code"] for r in sites}), 12)
        self.assertEqual({r["service"] for r in sites}, {"markets"})
        self.assertEqual({r["kind"] for r in sites}, {"market"})
        self.assertEqual(Counter(r["tier"] for r in sites), self.summary["tiers"])
        self.assertEqual(self.summary["tiers"]["wholesale"], 3)
        self.assertEqual(self.summary["tiers"]["town"], 12)
        self.assertEqual(
            {r["zone"] for r in sites}, {r["zone"] for r in read(P1 / "places.csv")}
        )
        self.assertEqual(
            {r["place"] for r in sites if r["zone"] == "outer-island"},
            {"Pyr Village", "Nor Village"},
        )
        self.assertEqual(len([r for r in sites if r["zone"] == "remote-highland"]), 5)
        self.assertEqual(self.locations["ST-0013"]["place"], "Mero Quay")
        for r in sites:
            self.assertRegex(r["days"], r"^[1-7]+$")
            self.assertEqual(r["days"], "".join(sorted(set(r["days"]))))
            self.assertLess(
                time.fromisoformat(r["opens"]), time.fromisoformat(r["closes"])
            )
            self.assertGreater(int(r["stalls"]), 0)
            if r["source"] == "scenario":
                self.assertEqual((r["operator"], r["address_id"]), ("", ""))
            if r["zone"] in {"outer-island", "remote-highland"}:
                self.assertEqual(r["tier"], "exchange")
            if r["tier"] == "weekly":
                self.assertEqual(len(r["days"]), 1)
        self.assertEqual(
            self.summary, json.loads((self.folder / "summary.json").read_text())
        )

    def test_authored_hall_keeps_stall_and_entrance_distinct_from_atm(self):
        authored = [r for r in self.sites if r["source"] == "authored"]
        self.assertEqual([r["site_id"] for r in authored], ["MK-001"])
        hall = authored[0]
        inventory = {r["site_id"]: r for r in read(P1 / "inventory/sites.csv")}
        for key in ("name", "access", "services", "operator", "place_id", "address_id"):
            self.assertEqual(hall[key], inventory["MK-001"][key])
        self.assertNotEqual(hall["address_id"], inventory["AT-002"]["address_id"])
        self.assertGreaterEqual(int(hall["stalls"]), 12)
        self.assertIn("3", hall["auction_days"])
        self.assertIn("6", hall["days"])
        self.assertLess(hall["receive_open"], hall["auction"])
        self.assertTrue(set(hall["auction_days"]) <= set(hall["days"]))

    def test_siting_records_exclusions_and_cross_district_links(self):
        rows = read(self.folder / "siting.csv")
        self.assertEqual(len(rows), 66)
        self.assertEqual(
            {r["place_id"] for r in rows if r["tier"]}, set(self.locations)
        )
        self.assertEqual(
            {r["place_id"] for r in rows},
            {
                r["place_id"]
                for r in read(P1 / "places.csv")
                if r["place_id"].startswith("ST-")
            },
        )
        self.assertTrue(any(r["tier"] == "" for r in rows))
        self.assertTrue(
            any(
                r["district_code"]
                != self.locations[r["regular_place_id"]]["district_code"]
                for r in rows
            )
        )

    def test_wet_osnor_is_no_through_lorry_and_the_market_day_is_not_cancelled(self):
        dry, rain = [self.trips["osnor-hall", s] for s in ("dry", "rainy")]
        self.assertEqual((dry["origin"], dry["destination"]), ("AG-001", "MK-001"))
        self.assertAlmostEqual(float(dry["minutes"]), 258.9, delta=0.1)
        self.assertAlmostEqual(float(rain["minutes"]), 760.9, delta=0.1)
        self.assertEqual((dry["window"], rain["window"]), ("in_time", "late"))
        self.assertGreater(float(rain["walk_m"]), 21000)
        self.assertEqual(rain["road_minutes"], "")
        self.assertTrue(dry["road_minutes"])
        self.assertEqual(self.trips["osnor-fair", "rainy"]["window"], "in_time")
        self.assertEqual(self.trips["odrena-hall", "rainy"]["window"], "late")
        self.assertEqual(self.trips["odrena-pack", "rainy"]["window"], "in_time")
        self.assertEqual(self.trips["pack-hall", "rainy"]["window"], "in_time")
        self.assertIn("grid", self.trips["pack-hall", "rainy"]["dependency"])

    def test_ferry_wait_is_counted_once_and_suspension_breaks_the_route(self):
        for run, waits in (("pyr", (25, 65)), ("nor", (10, 25))):
            for season, wait in zip(("dry", "rainy"), waits, strict=True):
                row = self.trips[run, season]
                self.assertEqual(int(row["wait_min"]), wait)
                self.assertEqual(row["without_ferry"], "unreachable")
                self.assertGreater(float(row["walk_m"]), 1000)
                self.assertEqual(row["road_minutes"], "")
        self.assertEqual(self.trips["pyr", "rainy"]["window"], "late")
        self.assertIn("ice", self.trips["harbour-fish", "dry"]["dependency"])
        self.assertEqual(self.trips["harbour-fish", "dry"]["road_minutes"], "")

    def test_power_and_water_are_place_profiles_not_evidence_of_refrigeration(self):
        with closing(
            sqlite3.connect((G2 / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
        ) as db:
            utility = {
                k: (power, water)
                for k, power, water in db.execute(
                    "SELECT id,power,water FROM current_places"
                )
            }
        for key, row in self.locations.items():
            self.assertEqual((row["power"], row["water"]), utility[key])
            if row["zone"] in {"outer-island", "coastal-fishing"} or key == "ST-0271":
                self.assertEqual(row["cold_chain"], "ice_unverified")
            else:
                self.assertEqual(row["cold_chain"], "unverified")
        self.assertEqual(self.locations["ST-0739"]["water"], "rain-storage")
        self.assertEqual(self.locations["ST-0737"]["power"], "local-solar")

    def test_each_receiver_and_session_reconciles(self):
        by_site = {r["site_id"]: r for r in self.sites}
        self.assertEqual(len(self.trips), 20)
        for row in self.supply:
            if row["stage"] == "pack":
                self.assertEqual(row["receiver_id"], "AG-003")
                continue
            site = by_site[row["receiver_id"]]
            self.assertEqual(
                row["destination"],
                site["site_id"] if site["source"] == "authored" else site["place_id"],
            )
            trade = row["stage"] == "auction"
            self.assertIn(row["day"], site["auction_days" if trade else "days"])
            self.assertEqual(row["cutoff"], site["auction" if trade else "closes"])
            self.assertEqual(row["opens"], site["receive_open" if trade else "opens"])
            self.assertEqual(
                row["window"] == "in_time",
                float(row["ready_min"]) < markets.minutes(row["cutoff"]),
            )

    def test_change_in_p1_place_input_is_detected_before_writing(self):
        broken = self.out / "broken"
        broken.mkdir()
        (broken / "inventory").mkdir()
        for name in ("population.json", "SHA256SUMS", "inventory/sites.csv"):
            (broken / name).write_bytes((P1 / name).read_bytes())
        (broken / "places.csv").write_text("place_id\n")
        target = self.out / "changed"
        target.mkdir()
        with self.assertRaisesRegex(ValueError, "places.csv"):
            markets.build(G2, broken, target)
        self.assertFalse((target / "markets").exists())

    def test_replay_every_supply_path_against_raw_g2_costs(self):
        with closing(
            sqlite3.connect((G2 / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
        ) as db:
            db.row_factory = sqlite3.Row
            stops = dict(db.execute("SELECT id,node_id FROM net_stops"))
            edges = {r["id"]: r for r in db.execute("SELECT * FROM net_edges")}
        self.assertEqual(len(self.trips), len(self.supply))
        for r in self.supply:
            node = stops[r["origin"]]
            total = wait = metres = walked = 0
            s = r["season"]
            for key in r["edge_ids"].split("|"):
                e = edges[key]
                ends = {e["from_node"], e["to_node"]}
                self.assertIn(node, ends)
                (node,) = ends - {node}
                total += e[s + "_mixed_min"]
                wait += e[s + "_wait_min"]
                metres += e["length_m"]
                if not e["ferry_id"] and not e[s + "_vehicle"]:
                    walked += e["length_m"]
            self.assertEqual(node, stops[r["destination"]])
            for key, value in (
                ("minutes", total),
                ("metres", metres),
                ("walk_m", walked),
                ("wait_min", wait),
            ):
                self.assertAlmostEqual(float(r[key]), value, delta=0.001)

    def test_standalone_build_replays_and_refuses_overwrite(self):
        replay = self.out / "replay"
        replay.mkdir()
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "scripts/infrastructure_markets.py"),
                str(G2),
                str(P1),
                str(replay),
            ],
            check=True,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.stderr, "")
        for path in self.folder.iterdir():
            self.assertEqual(
                path.read_bytes(), (replay / "markets" / path.name).read_bytes()
            )
        with self.assertRaises(FileExistsError):
            markets.build(G2, P1, self.out)
        for source in (G2, P1):
            with self.assertRaises(FileExistsError):
                markets.build(G2, P1, source)


if __name__ == "__main__":
    unittest.main()
