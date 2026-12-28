"""Read-only queries on a relocated reconciliation package, with no Atlas imports."""

import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/reconcile_query.py"
DATA = Path(os.getenv("SOLMARA_RECONCILED", ROOT / "data/reconciled"))


def read(name):
    with (DATA / name).open(encoding="utf-8", newline="") as fp:
        return list(csv.DictReader(fp))


class Query(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name) / "Copied folder"
        cls.folder.mkdir()
        cls.script = cls.folder / "query.py"
        shutil.copyfile(SOURCE, cls.script)
        for name in (
            "population/summary.json",
            "population/registration/summary.json",
            "population/places.csv",
            "population/area_services.csv",
            "population/registration/places.csv",
            "population/schools/places.csv",
            "directory/sites.csv",
            "directory/summary.json",
            "directory/supplementary.csv",
            "directory/access/places.csv",
        ):
            target = cls.folder / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(DATA / name, target)

    def query(self, *args, error=None, source=False):
        cmd = [sys.executable, "-I", "-S", "-B"]
        cmd += [str(SOURCE), "--root", str(DATA)] if source else [str(self.script)]
        p = subprocess.run(cmd + list(args), capture_output=True, text=True)
        if error:
            self.assertEqual(p.returncode, 2, p.stderr)
            self.assertIn(error, p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertEqual(p.stdout, "")
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, "")
        return json.loads(p.stdout)

    def test_country_compares_all_16_cases_to_independent_national_totals(self):
        result = self.query("area", "XS")
        self.assertEqual(result["edition"], "2026.8-P2")
        self.assertEqual(result["as_of"], "2026-01-01")
        self.assertEqual(result["population"]["residents"], 1318200)
        self.assertEqual(result["schools"]["primary_offerings"], 620)
        self.assertEqual(result["registration"]["registered_by_one"], 21402)
        self.assertEqual(len(result["access"]), 16)

        def key(r):
            return r["service"], r["season"], r["case"]

        national = {key(r): r for r in read("directory/access/national.csv")}
        for item in result["access"]:
            for field in (
                "residents",
                "unreachable",
                "within15",
                "within30",
                "within60",
                "within120",
            ):
                self.assertEqual(item[field], int(national[key(item)][field]))

    def test_navaro_is_not_the_district_and_never_uses_p1(self):
        args = (
            "area",
            "XS-040204",
            "--season",
            "rainy",
            "--service",
            "civilOffices",
            "--case",
            "plus15",
        )
        result = self.query(*args, source=True)
        self.assertEqual(result, self.query(*args))
        self.assertEqual(result["level"], "commune")
        self.assertEqual(result["population"]["age0_4"], 19884)
        self.assertEqual(result["registration"]["under5_registered"], 19329)
        self.assertEqual(result["schools"]["secondary_offerings"], 40)
        self.assertEqual(len(result["access"]), 1)
        access = result["access"][0]
        self.assertEqual(
            (access["service"], access["season"], access["case"]),
            ("civilOffices", "rainy", "plus15"),
        )
        self.assertEqual(access["residents"], 262200)
        self.assertNotIn("p50_min", access)
        self.assertEqual(
            self.query("area", "XS-0402")["population"]["residents"], 307800
        )
        self.assertEqual(self.query("area", "XS-04")["population"]["age0_4"], 48323)

    def test_single_settlement_uses_local_counts(self):
        result = self.query("area", "ST-0739", "--service", "civilOffices")
        self.assertEqual(result["level"], "settlement")
        self.assertEqual(result["population"]["residents"], 3780)
        self.assertEqual(result["schools"]["upper_offerings"], 1)
        self.assertEqual(result["registration"]["under5_registered"], 317)
        self.assertEqual(result["registration"]["births"], 83)
        self.assertEqual(len(result["access"]), 4)
        self.assertTrue(all(r["residents"] == 3780 for r in result["access"]))

    def test_combined_inventory_and_separate_market_entrances(self):
        path = self.folder / "directory/combined.csv"
        source = DATA / "directory/combined.csv"
        if source.exists():
            shutil.copyfile(source, path)
        else:
            # These two authored records survive I1 unchanged in the combined inventory.
            with (ROOT / "data/infrastructure/sites.csv").open(encoding="utf-8") as fp:
                records = [
                    r
                    for r in csv.DictReader(fp)
                    if r["site_id"] in {"MK-001", "AT-002"}
                ]
            with path.open("w", encoding="utf-8", newline="") as fp:
                writer = csv.DictWriter(fp, fieldnames=records[0].keys())
                writer.writeheader()
                writer.writerows(records)
        hall = self.query("site", "MK-001")
        atm = self.query("site", "AT-002")
        self.assertEqual(hall["directory"], "combined")
        self.assertEqual(hall["site"]["stalls"], 48)
        self.assertEqual(
            hall["site"]["host_building_id"], atm["site"]["host_building_id"]
        )
        self.assertNotEqual(hall["site"]["door_id"], atm["site"]["door_id"])

    def test_mixed_child_counts_do_not_produce_a_result(self):
        path = self.folder / "population/area_services.csv"
        original = path.read_bytes()
        self.addCleanup(path.write_bytes, original)
        path.write_bytes(original.replace(b",19884,", b",19143,", 1))
        self.query("area", "XS-040204", error="Registration counts")

    def test_entrance_settlement_only_and_unlocated_are_distinct(self):
        hospital = self.query("site", "HF-002")
        self.assertEqual(hospital["directory"], "permanent")
        self.assertEqual(hospital["site"]["beds"], 115)
        self.assertEqual(hospital["site"]["door_id"], "D-0516-11455")
        self.assertEqual(hospital["site"]["assigned_residents"], 0)
        self.assertEqual(hospital["entrance"], "mapped")
        falyr = self.query("site", "HF-014")
        self.assertIsNone(falyr["site"]["door_id"])
        self.assertEqual(falyr["site"]["stop_id"], "ST-0911")
        self.assertEqual(falyr["entrance"], "unmapped")
        desk = self.query("site", "CR-022")
        self.assertEqual(desk["entrance"], "unlocated")
        self.assertEqual(desk["directory"], "supplementary")
        self.assertIsNone(desk["site"]["place_id"])
        self.assertIsNone(desk["site"]["beds"])
        self.assertEqual(self.query("site", "PS-002")["site"]["registrar_id"], "STF-24")

    def test_unknown_identifier_or_parameter_fails_without_a_partial_answer(self):
        self.query("site", "I1-P-0101-HC-01", error="Unknown site")
        self.query("area", "Navaro", error="Unknown area")
        self.query("area", "XS", "--case", "bogus", error="invalid choice")

    def test_missing_settlement_cannot_silently_understate_a_total(self):
        path = self.folder / "directory/access/places.csv"
        original = path.read_bytes()
        self.addCleanup(path.write_bytes, original)
        path.write_bytes(b"\n".join(original.splitlines()[:-1]))
        self.query("area", "XS", error="Incomplete access")

    def test_stale_edition_rejected(self):
        path = self.folder / "population/summary.json"
        original = path.read_bytes()
        self.addCleanup(path.write_bytes, original)
        path.write_bytes(original.replace(b"2026.8-P2", b"2026.8-P1"))
        self.query("area", "XS", error="edition")


if __name__ == "__main__":
    unittest.main()
