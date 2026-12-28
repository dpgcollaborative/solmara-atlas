"""Cross-check the I1 public-service options against G2 routes and P1 controls."""

from collections import Counter
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_public as model  # noqa: E402

G2 = ROOT / "data/reference"
P1 = ROOT / "data/population"
SERVICES = {
    "hospitals": 14,
    "healthCentres": 102,
    "nursingStations": 145,
    "civilOffices": 22,
    "idCentres": 30,
    "welfareOffices": 12,
}
CATEGORIES = {
    "health": "health",
    "hospital": "hospitals",
    "civil": "civilOffices",
    "identity": "idCentres",
    "welfare": "welfareOffices",
}


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class Routing(unittest.TestCase):
    def test_isolated_villages_before_duplicating_nearby_clinics(self):
        residents = {"a": 3000, "b": 700, "c": 900}
        wet = {
            "a": {"a": 0, "centre": 1},
            "b": {"b": 0, "centre": 180, "c": 65},
            "c": {"c": 0, "centre": 100, "b": 65},
        }
        self.assertEqual(
            list(model.posts(residents, wet, {"a", "b", "c"}, ["centre"], 2)),
            ["b", "c"],
        )

    def test_reassign_at_same_settlement_before_sending_people_elsewhere(self):
        times = {"a": {"A": 0, "B": 4, "C": 1}}
        result = model.book(
            times,
            {"a": 3},
            {"A": 1, "B": 1, "C": 1},
            {"A": "town", "B": "town", "C": "village"},
        )
        self.assertEqual((result["a"]["first_choice"], result["a"]["fallback"]), (2, 1))

    def test_loss_of_sailing_never_becomes_a_zero_minute_trip(self):
        graph = {"a": [("b", 35)], "b": [("a", 35), ("c", 2)], "c": [("b", 2)]}
        self.assertEqual(model.shortest(graph, "c"), {"c": 0, "b": 2, "a": 37})
        self.assertEqual(model.shortest(graph, "d"), {"d": 0})

    def test_rebook_only_after_the_first_round_and_keep_unreachable_separate(self):
        times = {"a": {"A": 1, "B": 60}, "b": {"B": 30}, "c": {"B": 60.01}, "d": {}}
        births = {"a": 4, "b": 1, "c": 3, "d": 5}
        result = model.book(times, births, {"A": 2, "B": 2})
        self.assertEqual(
            result["a"],
            dict(first_choice=2, fallback=1, no_slot=1, beyond_hour=0, unreachable=0),
        )
        self.assertEqual(result["b"]["first_choice"], 1)
        self.assertEqual(result["c"]["beyond_hour"], 3)
        self.assertEqual(result["d"]["unreachable"], 5)


class Public(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.folder = cls.root / "public"
        model.build(G2, P1, cls.root)
        cls.summary = json.loads((cls.folder / "summary.json").read_text())
        cls.layouts = {
            k: rows(cls.folder / file)
            for k, file in [
                ("geography", "sites.csv"),
                ("concentrated", "concentrated.csv"),
            ]
        }
        cls.access = rows(cls.folder / "access.csv")
        cls.lookup = {
            (r["layout"], r["scenario"], r["place_id"], r["service"]): r
            for r in cls.access
        }
        cls.originals = {
            r["site_id"]: r
            for r in rows(P1 / "inventory/sites.csv")
            if r["supply_keys"] in SERVICES
        }
        cls.areas = {r["place_id"]: r for r in rows(P1 / "places.csv")}

    def test_every_fixed_offering_stays_in_the_right_district(self):
        controls = {
            (r["district_code"], r["service"]): int(r["planned"])
            for r in rows(P1 / "inventory/district_supply.csv")
            if r["service"] in SERVICES
        }
        self.assertEqual(len(controls), 72)
        for sites in self.layouts.values():
            self.assertEqual(
                Counter((s["district_code"], s["service"]) for s in sites),
                Counter(controls),
            )
            self.assertEqual(Counter(s["service"] for s in sites), SERVICES)
            self.assertEqual(len({s["site_id"] for s in sites}), 325)
            self.assertEqual(
                {s["site_id"] for s in sites if s["source"] == "authored"},
                set(self.originals),
            )
            self.assertEqual(len(self.originals), 33)
            for s in sites:
                self.assertEqual(
                    s["district_code"], self.areas[s["place_id"]]["district_code"]
                )
                self.assertEqual(s["place"], self.areas[s["place_id"]]["name"])
                self.assertLess(s["opens"], s["closes"])
                self.assertRegex(s["days"], r"^[1-7]+$")
                self.assertGreater(int(s["appointment_slots"]), 0)
                if s["source"] == "authored":
                    for k in (
                        "place_id",
                        "name",
                        "kind",
                        "operator",
                        "services",
                        "access",
                        "address_id",
                        "link",
                    ):
                        self.assertEqual(s[k], self.originals[s["site_id"]][k])
                else:
                    self.assertEqual(s["source"], "scenario")
                    self.assertFalse(s["address_id"])
                    if s["service"] == "nursingStations":
                        self.assertIn(
                            self.areas[s["place_id"]]["place_type"],
                            {"village", "highland-village"},
                        )
                        self.assertNotEqual(s["place_id"], "ST-0905")
                    else:
                        self.assertEqual(
                            (s["road"], s["power"], s["water"]), ("1", "grid", "piped")
                        )
            self.assertEqual(
                len(
                    {s["place_id"] for s in sites if s["service"] == "nursingStations"}
                ),
                145,
            )

    def test_maps_do_not_count_visiting_teams_or_change_their_parents(self):
        outreach = {r["site_id"]: r for r in rows(self.folder / "outreach.csv")}
        self.assertEqual(
            set(outreach), {"PS-008", "PS-009", "CR-001", "ID-004", "SW-003", "HC-003"}
        )
        self.assertEqual(outreach["ID-004"]["link"], "")
        self.assertEqual(outreach["PS-008"]["link"], "PS-004")
        links = rows(self.folder / "links.csv")
        for layout, sites in self.layouts.items():
            fixed = {s["site_id"]: s for s in sites}
            self.assertFalse(set(fixed) & set(outreach))
            by_site = {r["site_id"]: r for r in links if r["layout"] == layout}
            self.assertEqual(len(by_site), 260 + len(outreach))
            self.assertEqual(by_site["ID-004"]["target_id"], "ID-003")
            self.assertEqual(by_site["CR-001"]["target_id"], "PS-003")
            self.assertEqual(by_site["CR-001"]["rainy_mixed_day"], "1")
            self.assertEqual(by_site["ID-004"]["dry_mixed_day"], "0")
            self.assertEqual(by_site["ID-004"]["no_ferry_day"], "0")
            self.assertEqual(by_site["HF-012"]["dry_mixed_day"], "")
            self.assertEqual(by_site["HF-012"]["target_id"], "HF-004")
            self.assertEqual(by_site["HC-001"]["target_id"], "HF-002")
            self.assertEqual(by_site["HF-012"]["no_ferry_min"], "")
            self.assertGreater(float(by_site["HF-012"]["rainy_mixed_min"]), 300)
            for key, row in by_site.items():
                target = row["target_id"]
                self.assertIn(target, fixed)
                self.assertNotEqual(key, target)
                if key in fixed:
                    seen = set()
                    while key != "HF-001":
                        self.assertNotIn(key, seen)
                        seen.add(key)
                        key = by_site[key]["target_id"]

    def test_registration_handoff_is_distinct_from_hospital_notification(self):
        notifications = rows(self.folder / "notifications.csv")
        self.assertEqual(len(notifications), 28)
        for layout, sites in self.layouts.items():
            fixed = {s["site_id"]: s for s in sites}
            examples = [r for r in notifications if r["layout"] == layout]
            self.assertEqual(len({r["hospital_id"] for r in examples}), 14)
            for r in examples:
                self.assertEqual(fixed[r["hospital_id"]]["service"], "hospitals")
                self.assertEqual(fixed[r["civil_id"]]["service"], "civilOffices")
                self.assertGreaterEqual(float(r["rainy_mixed_min"]), 0)
                self.assertNotEqual(
                    fixed[r["backup_id"]]["place_id"], fixed[r["civil_id"]]["place_id"]
                )

    def test_independent_g2_times_and_published_plans(self):
        self.assertEqual(len(self.access), 415 * 7 * 3 * 3)
        self.assertEqual(len(self.lookup), len(self.access))
        with closing(
            sqlite3.connect((G2 / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
        ) as db:
            for p, run, category, site, minutes in db.execute(
                "SELECT place_id, scenario, category, service_id, minutes FROM service_access "
                "WHERE scenario IN ('dry_mixed','rainy_mixed')"
            ):
                if category in CATEGORIES:
                    row = self.lookup["authored", run, p, CATEGORIES[category]]
                    self.assertEqual(row["site_id"], site)
                    self.assertAlmostEqual(float(row["proxy_min"]), minutes, places=6)
            for p, run, plan, minutes in db.execute(
                "SELECT place_id,scenario,plan,minutes FROM planning_access "
                "WHERE scenario IN ('dry_mixed','rainy_mixed')"
            ):
                layout = {"max_60": "geography", "min_time": "concentrated"}[plan]
                row = self.lookup[layout, run, p, "hospitals"]
                self.assertAlmostEqual(float(row["proxy_min"]), minutes, places=6)

    def test_distinct_backups_optimism_and_ferry_suspension(self):
        for layout, sites in self.layouts.items():
            by_id = {s["site_id"]: s for s in sites}
            for service in ("civilOffices", "idCentres", "welfareOffices", "hospitals"):
                row = self.lookup[layout, "no_ferry", "ST-0739", service]
                self.assertEqual(
                    (row["site_id"], row["proxy_min"], row["plus15_min"]), ("", "", "")
                )
            for r in self.access:
                if r["layout"] != layout or not r["site_id"]:
                    continue
                t = float(r["proxy_min"])
                self.assertLessEqual(t, float(r["plus15_min"]) + 1e-8)
                self.assertLessEqual(float(r["plus15_min"]), t + 15.000001)
                s = by_id[r["site_id"]]
                if r["backup_id"]:
                    self.assertNotEqual(
                        by_id[r["backup_id"]]["place_id"], s["place_id"]
                    )
                    self.assertGreaterEqual(float(r["backup_min"]), t)
                if t == 0:
                    self.assertEqual(
                        (s["source"], s["place_id"]), ("scenario", r["place_id"])
                    )
        self.assertNotEqual(self.layouts["geography"], self.layouts["concentrated"])

    def test_staff_pressure_accounts_for_each_birth_once(self):
        demand = {
            r["place_id"]: int(r["births"])
            for r in rows(P1 / "registration/places.csv")
        }
        bookings = rows(self.folder / "appointments.csv")
        self.assertEqual(len(bookings), 415 * 3 * 3 * 2)
        totals = Counter()
        for row in bookings:
            self.assertEqual(
                sum(
                    int(row[k])
                    for k in (
                        "first_choice",
                        "fallback",
                        "no_slot",
                        "beyond_hour",
                        "unreachable",
                    )
                ),
                demand[row["place_id"]],
            )
            totals[row["layout"], row["scenario"], row["staffed_days"]] += int(
                row["first_choice"]
            ) + int(row["fallback"])
        self.assertEqual(len(totals), 18)
        for (layout, run, days), fitted in totals.items():
            self.assertLessEqual(
                fitted, (11 if layout == "authored" else 22) * 48 * int(days) * 6
            )
        self.assertGreater(
            totals["geography", "rainy_mixed", "5"],
            totals["geography", "rainy_mixed", "4"],
        )

    def test_staging_is_write_once(self):
        self.assertEqual({path.name for path in self.root.iterdir()}, {"public"})
        with self.assertRaises(FileExistsError):
            model.build(G2, P1, self.root)

    def test_summary_partitions_and_denominators(self):
        counts = Counter()
        for r in self.access:
            t = float(r["proxy_min"] or "inf")
            bucket = (
                "unreachable"
                if not r["proxy_min"]
                else ("within_60" if t <= 60 else "beyond_hour")
            )
            key = r["layout"], r["scenario"], r["service"]
            n = int(r["residents"])
            counts[key, bucket] += n
            counts[key, "within_60_plus15"] += n * (
                float(r["plus15_min"] or "inf") <= 60
            )
            counts[key, "backup_within_60"] += n * (
                float(r["backup_min"] or "inf") <= 60
            )
        for key in {k for k, _ in counts}:
            layout, run, service = key
            totals = self.summary["access"][layout][run][service]
            for bucket in (
                "within_60",
                "unreachable",
                "beyond_hour",
                "within_60_plus15",
                "backup_within_60",
            ):
                self.assertEqual(counts[key, bucket], totals[bucket])
            self.assertEqual(
                sum(totals[k] for k in ("within_60", "unreachable", "beyond_hour")),
                1318200,
            )
        self.assertEqual(self.summary["fixed"], 325)
        self.assertEqual(self.summary["authored"] + self.summary["proposed"], 325)


if __name__ == "__main__":
    unittest.main()
