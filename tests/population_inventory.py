"""Reconcile P1's service inventory against the sealed G2 data and story fixtures."""

from collections import Counter
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import population_inventory as model  # noqa: E402

REFERENCE = ROOT / "data/reference"
COUNTRY = ROOT / "data/country"


def read(path):
    with path.open(encoding="utf-8", newline="") as fp:
        return list(csv.DictReader(fp))


class Classification(unittest.TestCase):
    def test_examples_are_offerings_and_unknown_kinds_require_review(self):
        self.assertEqual(model.classify("cr-office"), ("counted", "civilOffices"))
        self.assertEqual(model.classify("outreach"), ("outreach", ""))
        self.assertEqual(model.classify("post-office"), ("other", ""))
        self.assertEqual(
            model.classify("combined-school"),
            ("counted", "primarySchools|secondarySchools"),
        )
        with self.assertRaisesRegex(ValueError, "mobile-bank"):
            model.classify("mobile-bank")


class Inventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.out = Path(temp.name)
        cls.summary = model.build(REFERENCE, cls.out)
        cls.folder = cls.out / "inventory"
        cls.rows = read(cls.folder / "district_supply.csv")
        cls.sites = {r["site_id"]: r for r in read(cls.folder / "sites.csv")}

    def test_each_control_and_the_reverse_site_index(self):
        expected = {
            (r["districtCode"], key): int(value)
            for r in read(COUNTRY / "districts.csv")
            for key, value in r.items()
            if key
            not in {
                "districtCode",
                "district",
                "residents",
                "households",
                "urbanResidents",
            }
        }
        self.assertEqual(len(self.rows), len(expected))
        ids = []
        for r in self.rows:
            district, key = r["district_code"], r["service"]
            n = expected.pop((district, key))
            matching = [
                i
                for i, site in self.sites.items()
                if site["district_code"] == district
                and key in site["supply_keys"].split("|")
            ]
            self.assertEqual(r["site_ids"], "|".join(sorted(matching)))
            ids.extend(matching)
            self.assertEqual(int(r["authored"]), len(matching))
            self.assertEqual(int(r["planned"]), n)
            self.assertEqual(int(r["unplaced"]), n - len(matching))
        self.assertFalse(expected)
        self.assertEqual(len(set(ids)), 53)
        self.assertEqual(Counter(ids).most_common(1), [("SC-005", 2)])
        self.assertEqual(
            {k for k, s in self.sites.items() if s["scope"] == "outreach"},
            {"CR-001", "PS-008", "PS-009", "SW-003", "HC-003", "ID-004"},
        )
        self.assertEqual(self.sites["PS-008"]["link"], "PS-004")
        self.assertEqual(self.sites["ID-004"]["link"], "")
        self.assertEqual(self.sites["ID-004"]["supply_keys"], "")

    def test_mobile_stop_cannot_fill_a_zero_control(self):
        examples = [dict(site) for site in self.sites.values()]
        ketterin = next(r for r in examples if r["site_id"] == "CR-001")
        ketterin.update(scope="counted", supply_keys="civilOffices")
        with closing(model.ph.open_db(REFERENCE / "solmara.gpkg")) as db:
            db.row_factory = sqlite3.Row
            with self.assertRaisesRegex(ValueError, "XS-0101/civilOffices"):
                model.reconcile(db, examples)

    def test_three_district_collection_questions(self):
        keys = ("civilOffices", "idCentres", "welfareOffices")
        by_district = {
            (r["district"], r["service"]): int(r["unplaced"]) for r in self.rows
        }
        for district, gaps in (
            ("Carrowen", [1, 1, 1]),
            ("Salvet", [0, 2, 1]),
            ("Ketterin", [0, 1, 1]),
        ):
            self.assertEqual([by_district[district, k] for k in keys], gaps)
        self.assertEqual(
            sum(v for (_, key), v in by_district.items() if key in keys), 46
        )

    def test_totals_do_not_confuse_examples_with_buildings_or_staffing(self):
        expected = dict(
            edition="2026.8-G2",
            as_of="2026-01-01",
            planned=2334,
            authored=54,
            unplaced=2280,
            mapped_sites=70,
            counted_sites=53,
            outreach_sites=6,
            other_sites=11,
            facility_profiles=23,
            place_profiles=47,
            buildings=69,
            entrances=71,
            staff_examples=11,
            staff_linked_to_sites=5,
            cells_with_gap=118,
            cells_without_example=78,
        )
        for k, v in expected.items():
            self.assertEqual(self.summary[k], v, k)
        self.assertEqual(
            self.summary["services"]["civilOffices"],
            dict(
                planned=22,
                authored=11,
                unplaced=11,
                districts_with_gap=6,
                districts_without_example=0,
            ),
        )
        self.assertEqual(
            self.summary["services"]["idCentres"]["districts_without_example"], 8
        )
        self.assertEqual(
            self.summary["services"]["hospitals"]["districts_without_example"], 5
        )
        self.assertEqual(
            json.loads((self.folder / "summary.json").read_text()), self.summary
        )

    def test_all_entrances_survive_the_site_join(self):
        self.assertEqual(len(read(self.folder / "sites.csv")), len(self.sites))
        self.assertEqual(
            set(self.sites), {s["id"] for s in read(COUNTRY / "services.csv")}
        )
        uri = (REFERENCE / "solmara.gpkg").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            actual = {
                (r["site_id"], r["building_id"], r[field])
                for r in self.sites.values()
                for field in ("address_id", "shelter_address_id")
                if r[field]
            }
            self.assertEqual(
                actual,
                set(
                    db.execute(
                        "select site_id,building_id,id from addresses where site_id is not null"
                    )
                ),
            )
        self.assertEqual(
            self.sites["AT-002"]["building_id"], self.sites["MK-001"]["building_id"]
        )
        self.assertNotEqual(
            self.sites["AT-002"]["address_id"], self.sites["MK-001"]["address_id"]
        )
        self.assertTrue(self.sites["SC-006"]["shelter_address_id"])
        self.assertEqual(self.sites["ID-004"]["basis"], "place scenario")
        self.assertEqual(self.sites["HF-012"]["basis"], "facility")
        self.assertEqual(self.sites["HF-012"]["connection"], "offline-radio")
        self.assertEqual(self.sites["HF-012"]["paired_outdoor"], "below")

    def test_story_roles_follow_only_explicit_workplace_links(self):
        staff = read(self.folder / "staff.csv")
        by_workplace = {r["id"]: r["siteId"] for r in read(COUNTRY / "premises.csv")}
        expected = {
            r["id"]: by_workplace[r["workplaceId"]] for r in read(COUNTRY / "staff.csv")
        }
        self.assertEqual({r["staff_id"]: r["site_id"] for r in staff}, expected)
        self.assertEqual(self.sites["MK-001"]["staff_ids"], "STF-02|STF-03")
        self.assertEqual(self.sites["ID-003"]["staff_ids"], "STF-11")
        self.assertEqual(self.sites["ID-004"]["staff_ids"], "")
        for r in staff:
            self.assertTrue(r["address_id"])
            if r["site_id"]:
                self.assertEqual(
                    r["address_id"], self.sites[r["site_id"]]["address_id"]
                )

    def test_invalid_story_inputs_do_not_leave_partial_products(self):
        header, row, *_ = (COUNTRY / "staff.csv").read_text().splitlines()
        stage = self.out / "story"
        stage.mkdir()
        for records in ("", row + "\n" + row, row.replace("PR-008", "PR-unknown")):
            (stage / "staff.csv").write_text(header + "\n" + records + "\n")
            with patch.object(model.ph, "COUNTRY", stage):
                with self.assertRaisesRegex(ValueError, "staff"):
                    model.build(REFERENCE, stage)
            self.assertFalse((stage / "inventory").exists())

    def test_refuse_mixed_or_existing_output_before_writing(self):
        with self.assertRaises(FileExistsError):
            model.build(REFERENCE, self.out)
        with self.assertRaises(FileExistsError):
            model.build(REFERENCE, REFERENCE)
        bad = self.out / "bad"
        bad.mkdir()
        (bad / "SHA256SUMS").write_text("wrong edition")
        with self.assertRaisesRegex(ValueError, "G2"):
            model.build(bad, self.out / "retry")
        (bad / "SHA256SUMS").write_bytes((REFERENCE / "SHA256SUMS").read_bytes())
        (bad / "reference.json").write_bytes(
            (REFERENCE / "reference.json").read_bytes()
        )
        (bad / "solmara.gpkg").write_bytes(b"wrong edition")
        with self.assertRaisesRegex(ValueError, "solmara.gpkg"):
            model.build(bad, self.out / "retry")
        self.assertFalse((self.out / "retry" / "inventory").exists())

    def test_cli_build_is_byte_stable_with_no_other_products(self):
        stage = self.out / "second"
        stage.mkdir()
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "scripts/population_inventory.py"),
                str(stage),
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(result.stderr, "")
        self.assertEqual(list(stage.iterdir()), [stage / "inventory"])
        files = {"district_supply.csv", "sites.csv", "staff.csv", "summary.json"}
        self.assertEqual({p.name for p in (stage / "inventory").iterdir()}, files)
        for name in files:
            self.assertEqual(
                (self.folder / name).read_bytes(),
                (stage / "inventory" / name).read_bytes(),
            )


if __name__ == "__main__":
    unittest.main()
