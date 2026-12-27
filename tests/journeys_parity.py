"""Exercise the published-data comparison offline, including its command line."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import journeys_parity as parity  # noqa: E402


class Records(unittest.TestCase):
    def test_ids_ignore_order_and_keep_all_parts_of_a_key(self):
        data = b"areaCode,sex,ageBand,residents\nXS,F,0-4,5\nXS,M,0-4,6\n"
        rows = parity.records("country/population-by-age", data)
        self.assertEqual(rows["XS", "M", "0-4"]["residents"], "6")
        self.assertEqual(len(rows), 2)

    def test_ambiguous_or_incomplete_input_is_rejected(self):
        for data in (
            b"id,name\n,Joe\n",
            b"id,name\nP,Joe\nP,Jane\n",
            b"id,id\nP,Q\n",
            b"id,name\nP\n",
            b"id,name\nP,Jo,Jane\n",
            b"id,name\n",
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parity.records("country/people", data)


class PublishedComparison(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.archive = self.root / "atlas.zip"
        self.tables = {}
        for name, keys in parity.KEYS.items():
            row = ",".join(keys)
            self.tables[name] = f"{row},value\n{row},1\n"
        self.tables.update(
            {
                "country/people": "id,name\nP-001,Elvessa\nP-010,Halvi\n",
                "country/services": "id,kind\nPS-002,cr-office\n",
                "country/registration-offices": "id,kind\nCR-006,civil-registration-office\n",
                "health/facilities": "id,settlementId,longitude,latitude\nHF-014,ST-1,79,-10\n",
                "health/hospital-access": "settlementId,season,mode,minutes,hospitalId\nST-1,dry,foot,20,HF-014\n",
            }
        )
        for name, data in self.tables.items():
            self.write(name, data)
        for name in (
            "health/facilities",
            "health/hospital-access",
            "context/travel-times",
        ):
            self.write("source/services/" + name.split("/")[1], self.tables[name])
        self.pack()

    def write(self, name, data):
        path = self.root / f"data/{name}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")

    def pack(self):
        with ZipFile(self.archive, "w") as archive:
            for name, data in self.tables.items():
                archive.writestr(f"atlas/data/{name}.csv", data)

    def run_cli(self, expected, *options):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "scripts/journeys_parity.py"),
                str(self.archive),
                "--root",
                str(self.root),
                *options,
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        if expected:
            self.assertEqual(result.stdout, "")
            return result.stderr
        self.assertEqual(result.stderr, "")
        return result.stdout

    def stage_population(self):
        ages = (
            "areaCode,admLevel,sex,ageBand,residents\n"
            "XS-040204,3,male,0-4,10181\nXS-040204,3,female,0-4,9703\n"
            "XS-040205,3,male,0-4,280\nXS-040205,3,female,0-4,266\n"
        )
        self.tables["country/population-by-age"] = ages
        self.tables["country/registration-coverage"] = (
            "areaCode,admLevel,estimatedBirths,registeredWithinOneYear,under5,under5Registered\n"
            "XS-040204,3,3927,3809,19884,19329\nXS-040205,3,110,102,546,510\n"
        )
        self.tables["administrative/solmara-gazetteer"] = (
            "place_id,commune_code,district_code,province_code,residents,households\n"
            "ST-1,XS-040204,XS-0402,XS-04,50000,10100\n"
        )
        for name, data in self.tables.items():
            self.write(name, data)
        self.pack()
        self.services = (
            "code,level,births,registered_by_one,missed_by_one,age0_4,under5_registered,under5_unregistered\n"
            "XS-040205,commune,110,102,8,546,510,36\n"
            "XS-040204,commune,3927,3809,118,19884,19329,555\n"
        )
        self.write("reconciled/population/area_age_sex", ages)
        self.write("reconciled/population/area_services", self.services)
        self.write(
            "reconciled/population/places",
            self.tables["administrative/solmara-gazetteer"]
            .replace("households", "households,age0_4")
            .replace("10100", "10100,4500"),
        )
        return "--reconciled", str(self.root / "data/reconciled")

    def test_population_tables_match_by_key_with_extra_service_columns(self):
        output = self.run_cli(0, *self.stage_population())
        for name in ("area_age_sex", "area_services", "places"):
            self.assertIn(name, output)

    def test_mixed_denominator_is_explained(self):
        options = self.stage_population()
        self.write(
            "reconciled/population/area_services",
            self.services.replace("19884", "19143"),
        )
        errors = self.run_cli(1, *options)
        for text in ("XS-040204", "19329", "19143", "19884", "under5_registered"):
            self.assertIn(text, errors)

    def test_population_id_swaps_and_wrong_level_are_detected(self):
        options = self.stage_population()
        self.write(
            "reconciled/population/area_services",
            self.services.replace("XS-040205", "other")
            .replace("XS-040204", "XS-040205")
            .replace("other", "XS-040204")
            .replace("commune", "district"),
        )
        self.write(
            "reconciled/population/area_age_sex",
            self.tables["country/population-by-age"]
            .replace("10181", "9703")
            .replace("female,0-4,9703", "female,0-4,10181"),
        )
        self.write(
            "reconciled/population/places",
            self.tables["administrative/solmara-gazetteer"].replace("10100", "10099"),
        )
        errors = self.run_cli(1, *options)
        for text in (
            "XS-040204/male/0-4",
            "XS-040205",
            "level",
            "registered_by_one",
            "births",
            "ST-1",
            "households",
        ):
            self.assertIn(text, errors)

    def test_missing_reconciled_inputs_cannot_fall_back_to_country(self):
        errors = self.run_cli(1, "--reconciled", str(self.root / "missing"))
        for name in ("area_age_sex.csv", "area_services.csv", "places.csv"):
            self.assertIn(name, errors)

    def test_reordered_rows_and_new_travel_times_are_valid(self):
        self.write("country/people", "id,name\r\nP-010,Halvi\r\nP-001,Elvessa\r\n")
        self.write(
            "health/hospital-access",
            self.tables["health/hospital-access"].replace("20", "32"),
        )
        self.assertIn("health/facilities", self.run_cli(0))

    def test_drift_omission_and_extra_ids_are_visible_together(self):
        self.write("country/people", "id,name\nP-001,Halvi\nP-999,Elvessa\n")
        for table in (
            "country/services",
            "country/registration-offices",
            "country/registration-staff",
            "country/timeline",
            "country/registration-coverage",
            "country/population-by-age",
            "health/timeline",
            "health/staff",
            "health/staffing",
        ):
            self.write(table, self.tables[table].rstrip() + "changed\n")
        self.write(
            "health/hospital-access",
            self.tables["health/hospital-access"].replace("dry", "rainy"),
        )
        errors = self.run_cli(1)
        for item in (
            "P-001",
            "name",
            "P-010",
            "P-999",
            "PS-002",
            "CR-006",
            "registration-staff",
            "country/timeline",
            "registration-coverage",
            "population-by-age",
            "health/timeline",
            "health/staff.csv",
            "health/staffing",
            "hospital-access",
        ):
            self.assertIn(item, errors)

    def test_unexplained_coordinates_and_changed_schema_fail(self):
        self.write(
            "health/facilities", self.tables["health/facilities"].replace("79", "78")
        )
        self.write("country/people", "id,title\nP-001,Elvessa\nP-010,Halvi\n")
        errors = self.run_cli(1)
        self.assertIn("HF-014", errors)
        self.assertIn("country/people", errors)

    def test_a_move_must_match_the_published_point_and_local_point(self):
        self.write(
            "health/facilities",
            self.tables["health/facilities"].replace("79", "79.001"),
        )
        audit = (
            "id,settlementId,original_longitude,original_latitude,longitude,latitude,offset_m,reason\n"
            "HF-014,ST-1,79,-10,79.001,-10,110,built-up area\n"
        )
        self.write("source/services/placements", audit)
        self.assertIn("1 placement", self.run_cli(0))
        for old, new in (
            ("ST-1", "ST-2"),
            ("79,", "78,"),
            ("79.001", "79.002"),
            ("110", "0"),
        ):
            with self.subTest(old=old):
                self.write("source/services/placements", audit.replace(old, new))
                self.assertIn("HF-014", self.run_cli(1))

        self.write("source/services/placements", audit)
        self.write("health/facilities", self.tables["health/facilities"])
        self.assertIn("HF-014 placement disagrees on longitude", self.run_cli(1))
        self.write(
            "health/facilities",
            self.tables["health/facilities"].replace("79", "79.001"),
        )
        self.tables["country/services"] += "HF-014,health-centre\n"
        self.write("country/services", self.tables["country/services"])
        self.pack()
        self.assertIn("HF-014", self.run_cli(1))

    def test_tables_must_come_from_one_published_edition(self):
        with ZipFile(self.archive, "w") as archive:
            for name, data in self.tables.items():
                folder = "other" if name == "health/timeline" else "atlas"
                archive.writestr(f"{folder}/data/{name}.csv", data)
        self.assertIn("health/timeline", self.run_cli(1))

    def test_archived_inputs_to_new_routes_are_preserved(self):
        self.write("source/services/hospital-access", "changed\n")
        self.assertIn("source/services/hospital-access", self.run_cli(1))

    def test_missing_source_and_local_input_both_fail(self):
        del self.tables["health/coverage"]
        self.pack()
        (self.root / "data/country/age-bands.csv").unlink()
        errors = self.run_cli(1)
        self.assertIn("health/coverage", errors)
        self.assertIn("country/age-bands", errors)


if __name__ == "__main__":
    unittest.main()
