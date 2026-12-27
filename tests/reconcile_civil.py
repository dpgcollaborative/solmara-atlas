"""Cross-check the P2 registration replay with public coverage and the sealed P1 scenario."""

from collections import Counter
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_civil as civil  # noqa: E402
from population_operations import calendars  # noqa: E402

COUNTRY = Path(os.getenv("SOLMARA_COUNTRY", ROOT / "data/country"))
REFERENCE = ROOT / "data/reference"
PARENT = ROOT / "data/population"
P2 = Path(os.getenv("SOLMARA_P2", ROOT / "data/reconciled/population"))


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def stage(folder, source):
    for name in ("places.csv", "areas.csv"):
        shutil.copyfile(source / name, folder / name)


class Boundaries(unittest.TestCase):
    def test_proportional_gap_uses_local_denominators(self):
        self.assertEqual(civil.gaps(2, [0, 1, 3], [20, 20, 20]), [0, 1, 1])
        self.assertEqual(civil.gaps(2, [5, 5], [0, 30]), [0, 2])
        with self.assertRaisesRegex(ValueError, "denominator"):
            civil.gaps(2, [1, 2], [99, 0])

    def test_mixed_registration_and_p1_denominators_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root)
            stage(out, PARENT)
            with self.assertRaisesRegex(ValueError, "under-five"):
                civil.build(COUNTRY, REFERENCE, PARENT, out)
            self.assertFalse((out / "registration").exists())


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.out = Path(temp.name)
        stage(cls.out, P2)
        cls.summary = civil.build(COUNTRY, REFERENCE, PARENT, cls.out)
        cls.folder = cls.out / "registration"

    def test_all_places_and_levels_reproduce_published_counts(self):
        places = read(self.folder / "places.csv")
        self.assertEqual(len(places), 415)
        self.assertEqual(
            {p["place_id"] for p in places},
            {p["place_id"] for p in read(P2 / "places.csv")},
        )
        groups = {}
        for p in places:
            for denominator, yes, no in (
                ("births", "registered_by_one", "missed_by_one"),
                ("age0_4", "under5_registered", "under5_unregistered"),
                ("age18_plus", "adult_cardholders", "adults_without_card"),
            ):
                self.assertGreaterEqual(min(int(p[yes]), int(p[no])), 0)
                self.assertEqual(int(p[denominator]), int(p[yes]) + int(p[no]))
            for code in (
                "XS",
                p["province_code"],
                p["district_code"],
                p["commune_code"],
            ):
                groups.setdefault(code, Counter()).update(
                    {k: int(p[k]) for k in civil.COUNTS}
                )
        areas = {a["code"]: a for a in read(self.folder / "areas.csv")}
        self.assertEqual(len(areas), 83)
        self.assertEqual(groups.keys(), areas.keys())
        for c in read(COUNTRY / "registration-coverage.csv"):
            key = c["areaCode"]
            for field in civil.COUNTS:
                self.assertEqual(
                    int(areas[key][field]), groups[key][field], (key, field)
                )
            for field, public in civil.PUBLISHED.items():
                self.assertEqual(groups[key][field], int(c[public]), (key, field))
        self.assertEqual(groups["XS"]["adult_cardholders"], 767811)
        self.assertEqual(groups["XS"]["adults_without_card"], 124992)

    def test_compare_like_for_like_and_flag_impossible_joins(self):
        rows = read(self.folder / "denominators.csv")
        self.assertEqual(len(rows), (415 + 83) * 3)
        navaro = next(
            r
            for r in rows
            if r["code"] == "XS-040204" and r["measure"] == "under5_registered"
        )
        self.assertEqual(
            (navaro["p1_denominator"], navaro["p1_numerator"]), ("19143", "18612")
        )
        self.assertEqual(
            (navaro["p2_denominator"], navaro["p2_numerator"]), ("19884", "19329")
        )
        self.assertEqual(navaro["p2_percent"], "97.2")
        self.assertEqual(navaro["excess_over_p1_denominator"], "186")
        self.assertEqual(
            {
                r["code"]: int(r["excess_over_p1_denominator"])
                for r in rows
                if r["level"] != "settlement"
                and r["measure"] == "under5_registered"
                and int(r["excess_over_p1_denominator"])
            },
            {"XS-0402": 53, "XS-040202": 15, "XS-040204": 186},
        )
        self.assertTrue(
            all(0 <= float(r["p2_percent"]) <= 100 for r in rows if r["p2_percent"])
        )

    def test_staff_office_and_visiting_roles(self):
        offices = {r["site_id"]: r for r in read(self.folder / "offices.csv")}
        staff = read(self.folder / "staff.csv")
        self.assertEqual(len(staff), 58)
        self.assertEqual(staff, read(COUNTRY / "registration-staff.csv"))
        permanent = {key for key, row in offices.items() if row["role"] == "counter"}
        self.assertEqual(len(permanent), 22)
        self.assertEqual(
            permanent, {r["siteId"] for r in staff if r["role"] == "Registrar"}
        )
        self.assertEqual(
            {key for key, row in offices.items() if row["role"] == "visiting"},
            {"PS-008", "PS-009", "CR-001"},
        )
        self.assertEqual(offices["CR-022"]["place_id"], "")
        self.assertEqual(offices["CR-017"]["role"], "headquarters")
        self.assertEqual(self.summary["mapped_civil_offices"], 22)
        self.assertEqual(self.summary["g2_civil_offices"], 11)
        self.assertEqual(self.summary["visiting_sites"], 3)
        self.assertEqual(len(offices), 31)
        self.assertEqual(sum(int(r["staff"]) for r in offices.values()), 47)
        published = json.loads((COUNTRY / "registration-offices.geojson").read_text())
        self.assertEqual(
            {key: offices[key]["place_id"] for key in permanent},
            {
                r["properties"]["id"]: r["properties"]["settlementId"]
                for r in published["features"]
            },
        )
        self.assertEqual(sum(r["officeCode"] == "MOH" for r in staff), 11)
        self.assertEqual(
            next(r["personId"] for r in staff if r["id"] == "STF-24"), "P-021"
        )
        self.assertEqual(
            next(r["personId"] for r in staff if r["id"] == "STF-69"), "P-022"
        )

    def test_queues_recomputed_for_all_circuits_and_calendars(self):
        queue = read(self.folder / "queue.csv")
        self.assertEqual(len(queue), 7 * 14 * 12)
        self.assertNotEqual(queue, read(PARENT / "registration/queue.csv"))
        self.assertFalse((self.folder / "totals.csv").exists())
        self.assertFalse((self.folder / "calendar.csv").exists())
        monthly, totals = calendars(self.out)
        self.assertEqual(len(totals), 128)
        self.assertEqual(len(monthly), 128 * 14)
        self.assertEqual(self.summary["ferries"]["FR-02"]["births"], 224)
        self.assertEqual(self.summary["ferries"]["FR-02"]["missed_by_one"], 45)
        rebooked = [
            r
            for r in totals
            if r["plan"] == "rebook"
            and r["reach_pct"] == 50
            and r["cancel_months"] != "none"
        ]
        self.assertEqual(len(rebooked), 15)
        self.assertEqual({r["completed"] for r in rebooked}, {329})
        self.assertEqual(max(r["attempts"] for r in rebooked), 60)
        for row in totals:
            self.assertEqual(int(row["completed"]) + int(row["missing_by_one"]), 2326)
            self.assertEqual(
                int(row["completed"]) + int(row["expired"]), int(row["contactable"])
            )
        policies = read(self.folder / "policies.csv")
        districts = read(self.folder / "districts.csv")
        self.assertEqual(len(policies), 7 * 12)
        self.assertEqual(len(districts), 12)
        public = {r["districtCode"]: r for r in read(COUNTRY / "districts.csv")}
        for d in districts:
            self.assertEqual(
                d["mapped_civil_offices"], public[d["district_code"]]["civilOffices"]
            )
        for r in policies:
            base = next(
                b for b in districts if b["district_code"] == r["district_code"]
            )
            self.assertEqual(
                int(r["additional_by_one"]) + int(r["missed_by_one"]),
                int(base["missed_by_one"]),
            )
        self.assertEqual(
            self.summary, json.loads((self.folder / "summary.json").read_text())
        )

    def test_rebuild_is_identical_and_refuses_to_replace_previous_outputs(self):
        with self.assertRaises(FileExistsError):
            civil.build(COUNTRY, REFERENCE, PARENT, self.out)
        with tempfile.TemporaryDirectory() as root:
            again = Path(root)
            stage(again, P2)
            civil.build(COUNTRY, REFERENCE, PARENT, again)
            for item in self.folder.iterdir():
                self.assertEqual(
                    item.read_bytes(),
                    (again / "registration" / item.name).read_bytes(),
                    item.name,
                )


if __name__ == "__main__":
    unittest.main()
