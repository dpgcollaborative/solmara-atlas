"""Run with QGIS Python and optional data root, using a temporary output folder."""

from collections import Counter
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_sites as rs  # noqa: E402
from national_transport import Router  # noqa: E402

DATA = ROOT / "data"
SOURCE = DATA


class Directory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.out = Path(scratch.name) / "sites"
        cls.summary = rs.build(
            SOURCE, DATA / "reference", DATA / "infrastructure", cls.out
        )
        cls.sites = {r["site_id"]: r for r in rs.read_csv(cls.out / "sites.csv")}
        cls.places = list(rs.read_csv(cls.out / "access/places.csv"))

    def test_permanent_and_visiting(self):
        self.assertEqual(len(self.sites), 283)
        self.assertEqual(
            Counter(r["service"] for r in self.sites.values()),
            {
                "hospitals": 14,
                "healthCentres": 102,
                "nursingStations": 145,
                "civilOffices": 22,
            },
        )
        extras = {r["site_id"]: r for r in rs.read_csv(self.out / "supplementary.csv")}
        self.assertEqual(
            set(extras),
            {"PS-008", "PS-009", "HC-003", "CR-001"}
            | {f"CR-{n:03}" for n in range(17, 23)},
        )
        self.assertFalse(self.sites.keys() & extras.keys())
        self.assertFalse(extras["CR-022"]["longitude"] or extras["CR-022"]["stop_id"])
        self.assertEqual(extras["HC-003"]["place_id"], "ST-0905")
        self.assertEqual(extras["PS-008"]["link"], "PS-004")
        self.assertEqual(len([r for r in self.sites.values() if r["door_id"]]), 26)
        self.assertEqual(self.sites["HF-002"]["door_id"], "D-0516-11455")
        self.assertEqual(self.sites["PS-002"]["host_building_id"], "B-0516-11133")
        self.assertAlmostEqual(
            float(self.sites["HF-002"]["door_offset_m"]), 25.18, delta=0.02
        )
        self.assertFalse(self.sites["CR-012"]["label"])
        self.assertEqual(self.sites["HF-005"]["refers_to"], "HF-001")
        self.assertEqual(self.sites["HC-001"]["refers_to"], "HF-002")
        self.assertEqual(self.sites["HF-012"]["connection"], "offline-radio")
        self.assertEqual(sum(int(r["beds"] or 0) for r in self.sites.values()), 938)
        self.assertEqual(self.sites["PS-002"]["registrar_id"], "STF-24")
        staff = {r["staff_id"]: r for r in rs.read_csv(self.out / "staff.csv")}
        self.assertEqual(staff["STF-24"]["person_id"], "P-021")
        self.assertEqual(staff["STF-69"]["site_id"], "HC-001")
        self.assertFalse(staff["STF-201"]["site_id"])

    def test_no_movement_or_spurious_addresses(self):
        features = json.loads((self.out / "sites.geojson").read_text())["features"]
        points = {
            f["properties"]["site_id"]: f["geometry"]["coordinates"] for f in features
        }
        self.assertEqual(set(points), set(self.sites))
        for r in rs.read_csv(SOURCE / "health/facilities.csv"):
            self.assertEqual(
                points[r["id"]], [float(r["longitude"]), float(r["latitude"])]
            )
        for r in self.sites.values():
            self.assertEqual(
                r["in_commune"] == "1",
                r["commune_code"] in r["point_commune"].split("|"),
            )
            if r["position"] == "centre":
                self.assertEqual(r["place_id"], r["stop_id"])
                self.assertFalse(r["door_id"] or r["label"] or r["door_lon"])
            else:
                self.assertEqual(r["site_id"], r["stop_id"])

    def test_i1_is_replaced_once_per_district_slot(self):
        rows = list(rs.read_csv(self.out / "i1_crosswalk.csv"))
        self.assertEqual(len(rows), 283)
        self.assertEqual({r["site_id"] for r in rows}, set(self.sites))
        self.assertEqual(len({r["i1_site_id"] for r in rows}), 283)
        self.assertEqual(sum(r["relation"] == "retained" for r in rows), 26)
        self.assertEqual(sum(r["relation"] == "different-place" for r in rows), 78)
        for r in rows:
            self.assertEqual(
                r["i1_place_id"] == r["place_id"], r["relation"] != "different-place"
            )

    def test_assigned_separately_from_nearest(self):
        assigned = Counter()
        for r in rs.read_csv(self.out / "assignments.csv"):
            assigned[r["site_id"]] += int(r["residents"])
        self.assertEqual(assigned.total(), 1318200)
        for k, r in self.sites.items():
            self.assertEqual(assigned[k], int(r["assigned_residents"] or 0))
        runs = list(rs.read_csv(self.out / "access/national.csv"))
        self.assertEqual(len(runs), 16)
        self.assertEqual(len(self.places), 415 * len(runs))
        for run in runs:
            batch = [
                r
                for r in self.places
                if all(r[k] == run[k] for k in ("case", "service", "season"))
            ]
            self.assertEqual(len({r["place_id"] for r in batch}), 415)
            self.assertEqual(int(run["residents"]), 1318200)
            for key in (
                "residents",
                "unreachable",
                "within15",
                "within30",
                "within60",
                "within120",
            ):
                self.assertEqual(int(run[key]), sum(int(r[key]) for r in batch))
        navaro = next(
            r
            for r in self.places
            if r["place_id"] == "ST-0649"
            and r["service"] == "healthCentres"
            and r["case"] == "official"
        )
        self.assertEqual(len(navaro["centre_tied_sites"].split("|")), 17)
        self.assertEqual(float(navaro["centre_min"]), 0)
        self.assertGreater(float(navaro["p50_min"]), 0)
        self.assertEqual(
            self.summary, json.loads((self.out / "summary.json").read_text())
        )

    def test_routes_match_independent_g2_router(self):
        rows = list(rs.read_csv(self.out / "access/centres.csv"))
        self.assertEqual(len(rows), 415 * 4 * 2 * 2)
        router = Router(DATA / "reference/solmara.gpkg")
        cases = {(r["service"], r["mode"], r["season"]) for r in rows}
        self.assertEqual(len(cases), 16)
        for service, mode, season in cases:
            targets = [
                r["stop_id"] for r in self.sites.values() if r["service"] == service
            ]
            lookup = router.targets(targets, mode, season)
            for r in rows:
                if (r["service"], r["mode"], r["season"]) == (service, mode, season):
                    if r["place_id"] in lookup:
                        self.assertAlmostEqual(
                            float(r["centre_min"]), lookup[r["place_id"]][0], places=3
                        )
                    else:
                        self.assertFalse(r["centre_min"] or r["centre_site"])

    def test_adding_time_only_to_proxies(self):
        runs = {
            (r["service"], r["case"], r["season"]): r
            for r in rs.read_csv(self.out / "access/national.csv")
        }
        for (service, case, season), r in runs.items():
            if case == "plus15":
                baseline = runs[service, "official", season]
                self.assertLessEqual(int(r["within60"]), int(baseline["within60"]))
                self.assertLessEqual(
                    int(r["proxy_residents"]), int(baseline["proxy_residents"])
                )
        self.assertEqual(runs["hospitals", "official", "rainy"]["within60"], "845416")
        self.assertEqual(runs["hospitals", "plus15", "rainy"]["within60"], "773729")
        self.assertEqual(runs["civilOffices", "official", "dry"]["within60"], "1096224")
        self.assertEqual(runs["hospitals", "official", "dry"]["distinct_stops"], "13")

    def test_unknown_and_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            rs.index([{"id": "CR-001"}, {"id": "CR-001"}])
        with self.assertRaisesRegex(ValueError, "referral"):
            rs.validate_referrals({"HF-001": {"refers_to": "HF-002"}})
        with self.assertRaisesRegex(ValueError, "referral"):
            rs.validate_referrals({"HF-001": {"refers_to": "HF-001"}})


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        SOURCE = Path(sys.argv.pop(1))
    unittest.main()
