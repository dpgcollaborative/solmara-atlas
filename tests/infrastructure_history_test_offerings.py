"""Reconcile the case-site extract directly against the opening directory."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history_offerings as offerings  # noqa: E402
from infrastructure_history_model import inputs, read  # noqa: E402

CHOSEN = """
AT-002 BK-001 HC-001 HF-002 HF-012 HF-169 HF-171 HF-172 HF-173 HF-174 HF-175
ID-003 ID-004 MK-001 PS-002 PS-004 PS-008 SC-001 SC-005 SC-006 TR-001
""".split()


class Offerings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, _ = inputs(ROOT / "data")
        cls.root = ROOT / "data/reconciled"
        cls.rows = offerings.build(cls.root, cls.sites, CHOSEN)

    def test_exact_offerings_and_current_operators(self):
        expected = [
            (r["site_id"], r["service"], r["band"], r["place_id"], r["district_code"])
            for r in read(self.root / "directory/offerings.csv")
            if r["site_id"] in CHOSEN
        ]
        self.assertEqual(len(self.rows), 22)
        self.assertEqual(
            [
                (
                    r["site_id"],
                    r["service"],
                    r["band"],
                    r["place_id"],
                    r["district_code"],
                )
                for r in self.rows
            ],
            sorted(expected),
        )
        names = {
            r["code"]: r["name"]
            for r in read(self.root / "registers/country/institutions.csv")
        }
        for r in self.rows:
            s = self.sites[r["site_id"]]
            self.assertEqual(r["as_of"], "2026-01-01")
            self.assertEqual(r["operator"], s["operator"])
            self.assertEqual(r["operator_name"], names[s["operator"]])
            self.assertEqual(r["site_services"], s["services"])
        self.assertEqual(
            [(r["service"], r["band"]) for r in self.rows if r["site_id"] == "SC-005"],
            [("primarySchools", "primary"), ("secondarySchools", "lower")],
        )

    def test_distinct_operators_and_links(self):
        by_site = {r["site_id"]: r for r in self.rows}
        for key, service, operator in (
            ("PS-008", "outreach", "CRPD"),
            ("PS-004", "civilOffices", "CRPD"),
            ("ID-004", "id-outreach", "NIA"),
            ("HF-012", "nursingStations", "MOH"),
            ("MK-001", "markets", "MMC"),
            ("AT-002", "atms", "MCB"),
        ):
            row = by_site[key]
            self.assertEqual((row["service"], row["operator"]), (service, operator))
        self.assertEqual(
            {
                k: r["civil_office_site_id"]
                for k, r in by_site.items()
                if r["civil_office_site_id"]
            },
            {"PS-008": "PS-004"},
        )
        referrals = {
            r["id"]: r["refersTo"]
            for r in read(self.root / "registers/health/facilities.csv")
            if r["id"] in CHOSEN
        }
        self.assertEqual(
            {
                k: r["referral_site_id"]
                for k, r in by_site.items()
                if r["referral_site_id"]
            },
            referrals,
        )
        self.assertEqual(
            set(referrals.values()) - set(CHOSEN), {"HF-001", "HF-004", "HF-170"}
        )

    def test_rejects_site_or_link_drift(self):
        for key, edit in (
            ("SC-005", dict(service="primarySchools")),
            ("AT-002", dict(operator="MMC")),
            ("PS-008", dict(link="PS-002")),
            ("HF-012", dict(refers_to="HF-001")),
            ("PS-004", dict(place_id="ST-0739")),
            ("HF-170", dict(service="civilOffices")),
            ("HF-004", dict(service="healthCentres")),
        ):
            changed = self.sites | {key: self.sites[key] | edit}
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                offerings.build(self.root, changed, CHOSEN)

    def test_operator_name_must_resolve_once(self):
        def altered(path):
            rows = read(path)
            if path.name == "institutions.csv":
                bank = next(r for r in rows if r["code"] == "MCB")
                rows.remove(bank)
                rows.extend([bank] * copies)
            return rows

        with patch.object(offerings, "read", altered):
            for copies in (0, 2):
                with (
                    self.subTest(copies=copies),
                    self.assertRaisesRegex(ValueError, "MCB"),
                ):
                    offerings.build(self.root, self.sites, CHOSEN)

    def test_rejects_duplicate_or_missing_school_offering(self):
        def altered(path):
            rows = read(path)
            if path.name == "offerings.csv":
                school = next(r for r in rows if r["site_id"] == "SC-005")
                rows.remove(school)
                rows.extend([school] * copies)
            return rows

        with patch.object(offerings, "read", altered):
            for copies in (0, 2):
                with (
                    self.subTest(copies=copies),
                    self.assertRaisesRegex(ValueError, "SC-005"),
                ):
                    offerings.build(self.root, self.sites, CHOSEN)


if __name__ == "__main__":
    unittest.main()
