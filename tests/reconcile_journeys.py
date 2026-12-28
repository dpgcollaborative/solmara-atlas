"""Exercise the J2 companion from a staged directory and population."""

import csv
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_journeys as j2  # noqa: E402
import service_journey as j1  # noqa: E402

DATA = ROOT / "data"
PARENT = DATA / "service-journeys"
STAGE = DATA / "reconciled"


def rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Companion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for part in ("directory", "population"):
            (root / part).symlink_to((STAGE / part).resolve(), target_is_directory=True)
        cls.report = j2.build(DATA, root)
        cls.out = root / "journeys"
        cls.study = json.loads(
            (cls.out / "journeys.js")
            .read_text()
            .strip()
            .removeprefix("const study=")
            .removesuffix(";")
        )
        cls.sites = {r["site_id"]: r for r in cls.study["sites"]}
        cls.before = j1.load(PARENT)
        cls.register = {
            r["site_id"]: r
            for r in rows(root / "directory/sites.csv")
            if r["service"] == "healthCentres"
        }

    def test_complete_register(self):
        self.assertEqual(self.study["edition"], "2026.8-J2")
        self.assertEqual(len(self.sites), 1297)
        self.assertEqual(len(self.register), 102)
        self.assertEqual(
            {k for k, r in self.sites.items() if r["category"] == "health"},
            set(self.register),
        )
        self.assertEqual(
            Counter(s["source"] for s in self.sites.values()),
            {"authored": 14, "H3": 9, "register": 95, "I1": 1179},
        )
        for k, row in self.register.items():
            s = self.sites[k]
            self.assertEqual(
                (s["name"], s["place_id"], s["door_id"]),
                (row["name"], row["place_id"], row["door_id"]),
            )
            if s["source"] == "register":
                self.assertFalse(
                    s["days"]
                    or s["opens"]
                    or s["closes"]
                    or s["door_id"]
                    or s["building_id"]
                )
                self.assertEqual(s["position"], "centre")
                self.assertEqual(s["stop_id"], row["place_id"])
                self.assertEqual(
                    s["register_point"],
                    [float(row["longitude"]), float(row["latitude"])],
                )
        self.assertEqual(self.sites["HF-079"]["place_id"], "ST-0384")
        self.assertNotIn("I1-P-0202-HC-12", self.sites)
        self.assertEqual(self.sites["HF-080"]["node"], self.sites["HF-083"]["node"])
        self.assertNotEqual(
            self.sites["HF-080"]["register_point"],
            self.sites["HF-083"]["register_point"],
        )

    def test_comparisons_and_remaining_offers_identical(self):
        for old in self.before["sites"]:
            if old["source"] == "I1" and old["category"] == "health":
                self.assertNotIn(old["site_id"], self.sites)
            else:
                self.assertEqual(old, self.sites[old["site_id"]])
        for name in ("national.csv", "local.csv", "places.csv.gz", "reach.js"):
            self.assertEqual(
                (self.out / name).read_bytes(), (PARENT / name).read_bytes()
            )
        self.assertEqual(self.study["network"], self.before["network"])
        self.assertEqual(len(rows(self.out / "national.csv")), 1344)
        self.assertEqual(len(rows(self.out / "health_access.csv")), 4)
        self.assertEqual(self.report["occupied_doors"], 251817)
        self.assertEqual(self.report["residents"], 1318200)

    def test_geometries_are_explicit(self):
        for file in (
            "destinations.csv",
            "destinations.geojson",
            "journeys.js",
            "view.js",
            "index.html",
        ):
            self.assertNotIn("I1-P-0202-HC-12", (self.out / file).read_text())
        features = json.loads((self.out / "destinations.geojson").read_text())[
            "features"
        ]
        self.assertEqual(len(features), 1297)
        locations = {
            f["properties"]["site_id"]: f["geometry"]["coordinates"] for f in features
        }
        for k, s in self.sites.items():
            if s["source"] == "register":
                r = self.register[k]
                self.assertAlmostEqual(locations[k][0], float(r["stop_lon"]), places=5)
                self.assertAlmostEqual(locations[k][1], float(r["stop_lat"]), places=5)
        register = json.loads((self.out / "health_register.geojson").read_text())[
            "features"
        ]
        self.assertEqual(len(register), 102)
        for f in register:
            r = self.register[f["properties"]["site_id"]]
            self.assertEqual(
                f["geometry"]["coordinates"],
                [float(r["longitude"]), float(r["latitude"])],
            )

    def test_partial_and_complete_routes(self):
        def run(study, site, back=False):
            return j1.journey(
                PARENT,
                study["network"],
                study["sites"],
                "ST-0516",
                "D-0516-10584",
                site,
                back=back,
            )

        for k in ("HC-001", "MK-001", "SC-006", "AT-002", "SITE-ST-0904"):
            self.assertEqual(run(self.study, k), run(self.before, k))
        for k in ("HF-080", "HF-079"):
            for back in (False, True):
                trip = run(self.study, k, back)
                self.assertIsNone(trip["seconds"])
                self.assertGreater(trip["mapped_seconds"], 0)
                self.assertEqual(trip["status"], "unknown")
                self.assertFalse(trip["destination_door"])
                self.assertIsNone(j1.feature(trip)["geometry"])

    def test_mismatched_weights_fail(self):
        with self.assertRaisesRegex(ValueError, "weight"):
            j2.check_weights(
                iter([("A", "door", "B", 5, 1)]), iter([("A", "door", "B", 4, 1)])
            )


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        STAGE = Path(sys.argv.pop(1))
    unittest.main()
