"""The same shock can remove a regional path or leave an entrance barrier."""

import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import emergency_access as access  # noqa: E402


class Access(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = access.examples()

    def test_event_connection_and_one_change(self):
        self.assertEqual(set(self.examples), {"cyclone", "drought", "ash", "slope"})
        for key, ex in self.examples.items():
            folder = ROOT / "data/emergency" / ("" if key == "cyclone" else key)
            incident = json.loads((folder / "incident.json").read_text())
            self.assertIn(ex["metric"], incident["metrics"])
            stages = ex["stages"]
            self.assertEqual(list(stages), ["before", "shock", "works", "response"])
            for stage in stages.values():
                self.assertEqual(stage["query"]["site"], ex["site"])
                self.assertEqual(stage["query"]["door"], ex["door"])
            shock = stages["shock"]["query"]
            self.assertEqual(stages["works"]["query"], dict(shock, proposal=True))
            self.assertFalse(stages["response"]["query"]["proposal"])
            for profile in ("walk", "chair"):
                for counts in ex["weights"][profile].values():
                    self.assertEqual(sum(counts.values()), ex["residents"])

    def test_one_cleared_crossing_restores_a_detour(self):
        a, b, c, d = self.examples["cyclone"]["stages"].values()
        self.assertEqual(
            [len(v["query"]["closed"]) for v in [a, b, c, d]], [14, 22, 22, 20]
        )
        self.assertEqual(
            set(b["query"]["closed"]) - set(d["query"]["closed"]),
            {"NE-039c5440f0336f3a", "NE-8eeb0b7aa7817537"},
        )
        self.assertAlmostEqual(a["regional"]["seconds"], 5620.28, places=1)
        self.assertEqual(b["regional"], c["regional"])
        self.assertIsNone(b["regional"]["seconds"])
        self.assertAlmostEqual(d["regional"]["seconds"], 5880.15, places=1)

    def test_drought_changes_transport_not_weather(self):
        demo = self.examples["drought"]
        a, b, c, d = demo["stages"].values()
        self.assertEqual(
            [s["query"]["mode"] for s in (a, b, c, d)],
            ["public", "walk", "walk", "public"],
        )
        self.assertTrue(all(s["query"]["weather"] == "dry" for s in (a, b, c, d)))
        self.assertEqual(demo["entrance"], "D-0516-10948")
        self.assertEqual(demo["weights"]["chair"]["today"]["blocked"], 866)
        self.assertEqual(demo["weights"]["chair"]["proposal"]["unknown"], 771)

    def test_ferry_closure_is_specific(self):
        a, b, c, d = self.examples["ash"]["stages"].values()
        self.assertIn("NE-5103ecd993d25040", a["regional"]["edges"])
        self.assertEqual(b["query"]["closed"], ["FR-02"])
        self.assertIsNone(c["regional"]["seconds"])
        self.assertEqual(a["regional"], d["regional"])

    def test_host_is_not_origin_or_main_school_entrance(self):
        slope = self.examples["slope"]
        a, b, c, d = slope["stages"].values()
        self.assertEqual(slope["entrance"], "D-0271-07654X")
        self.assertEqual(b["query"]["closed"], ["NE-1ff0c6efe6cacdcb"])
        self.assertTrue(a["regional"]["seconds"] > 30000)
        self.assertIsNone(b["regional"]["seconds"])
        self.assertEqual(slope["place"], "ST-0904")
        self.assertEqual(slope["weight_place"], "ST-0271")
        self.assertEqual(slope["weights"]["chair"]["today"]["blocked"], 3564)

    def test_never_publish_a_time_for_a_failed_journey(self):
        for reason in ("disconnected", "blocked", "no_service"):
            with self.assertRaisesRegex(ValueError, "duration"):
                access.validate_trip(dict(status=reason, seconds=0))
        with self.assertRaisesRegex(ValueError, "duration"):
            access.validate_trip(dict(status="unknown", seconds=None))
        with self.assertRaisesRegex(ValueError, "status"):
            access.validate_trip(dict(status="invented", seconds=None))

    def test_wrong_manifest_stops_before_reading_routes(self):
        with self.assertRaisesRegex(ValueError, "manifest"):
            access.verified(ROOT / "data/service-journeys", "invalid", [])

    def test_time_remaining_is_distinct_from_being_open(self):
        self.assertEqual(access.visit_window("in_session", 55800, "16:00", 30), "fits")
        self.assertEqual(access.visit_window("in_session", 55801, "16:00", 30), "short")
        for state in ("outside_session", "no_arrival", "activation_unknown"):
            self.assertEqual(access.visit_window(state, None, "", 30), state)


class Combined(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads((ROOT / "data/emergency/access.json").read_text())
        cls.cases = cls.payload["cases"]

    def test_compared_trips(self):
        cases = self.cases
        rows = list(access.rows(self.payload))
        self.assertEqual(len(rows), 64)
        self.assertEqual(sum(r["stop_window"] == "short" for r in rows), 4)
        for r in rows:
            key = r["profile"] + ("_alt" if r["variant"] == "alt" else "")
            trip = cases[r["exercise"]]["stages"][r["stage"]]["trips"][key]
            self.assertEqual(r["stop_window"], trip["stop_window"])
        self.assertEqual(
            len(
                {(r["exercise"], r["stage"], r["profile"], r["variant"]) for r in rows}
            ),
            64,
        )
        for ex in cases.values():
            for stage in ex["stages"].values():
                for trip in stage["trips"].values():
                    access.validate_trip(trip)
                    if trip["seconds"] is not None:
                        self.assertAlmostEqual(
                            sum(leg["seconds"] for leg in trip["legs"]),
                            trip["seconds"],
                            places=2,
                        )
                    else:
                        self.assertIsNone(trip["arrival"])
                        self.assertIsNone(trip["home"])
        storm = cases["cyclone"]["stages"]
        self.assertEqual(storm["before"]["trips"]["walk"]["window"], "in_session")
        self.assertEqual(
            storm["response"]["trips"]["walk"]["window"], "outside_session"
        )
        self.assertEqual(storm["response"]["trips"]["walk_alt"]["window"], "in_session")
        market = cases["drought"]["stages"]
        self.assertEqual(market["response"]["trips"]["chair"]["status"], "blocked")
        self.assertEqual(market["works"]["trips"]["chair"]["status"], "unknown")
        ferry = cases["ash"]["stages"]
        self.assertEqual(ferry["shock"]["trips"]["walk"]["status"], "disconnected")
        self.assertEqual(
            ferry["response"]["trips"]["walk_alt"]["home"]["status"], "no_service"
        )
        late = ferry["response"]["trips"]["walk_alt"]
        gate = late["home"]["lastFerries"][0]
        self.assertEqual(gate["line"], "FR-02")
        self.assertLess(gate["cutoff"], late["arrival"])
        self.assertEqual(ferry["response"]["trips"]["chair"]["status"], "blocked")
        hill = cases["slope"]
        self.assertEqual(
            hill["stages"]["response"]["trips"]["walk"]["status"], "no_service"
        )
        self.assertEqual(
            hill["stages"]["response"]["trips"]["walk_alt"]["window"],
            "activation_unknown",
        )
        self.assertEqual(hill["host"]["chair"]["today"]["status"], "blocked")
        self.assertEqual(hill["host"]["chair"]["proposal"]["status"], "accessible")

    def test_viewer_embeds_inputs_and_export_catalogue(self):
        for digest in self.payload["parents"].values():
            self.assertRegex(digest, "^[0-9a-f]{64}$")
        data = ROOT / "data/emergency"
        catalog = json.loads((data / "catalog.json").read_text())
        self.assertEqual(
            catalog["access"], {"cases": "access.json", "journeys": "access.csv"}
        )
        with (data / "access.csv").open() as f:
            self.assertEqual(len(list(csv.DictReader(f))), 64)
        html = (ROOT / "emergency/index.html").read_text()
        self.assertIn('id="accessPanel"', html)
        self.assertNotIn("__ACCESS_SCRIPT__", html)
        self.assertIn(self.payload["parents"]["regional-access"], html)
