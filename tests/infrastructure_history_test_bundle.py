"""Integrated histories, portable package and command line."""

import csv
from io import StringIO
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history as bundle  # noqa: E402
import infrastructure_history_model as model  # noqa: E402


class Extracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = bundle.collect(ROOT / "data")
        cls.facts = {row["key"]: row for row in cls.tables["changes"]}

    def test_scoped_sites_and_events(self):
        sites = {s["site_id"] for s in self.tables["sites"]}
        self.assertEqual(len(sites), 21)
        self.assertEqual(len(self.facts), 100)
        self.assertEqual(
            {
                self.facts[k]["site_id"]
                for k in ("HA-005", "HA-011", "MH-001", "MH-002")
            },
            {"TR-001", "PS-004", "MK-001", "AT-002"},
        )
        self.assertEqual({r["site_id"] for r in self.facts.values()} - {""}, sites)
        self.assertEqual(len(self.facts), len(self.tables["changes"]))
        self.assertEqual(
            {r["case"] for r in self.facts.values()}, {"marindi", "pyr", "cyclone"}
        )
        self.assertEqual(self.facts["CY-001"]["source"], "E-005")
        self.assertEqual(self.facts["PY-008"]["phase"], "scenario")
        self.assertEqual(self.facts["PY-008"]["source"], "E-157")
        self.assertEqual(self.facts["MA-011"]["replaces"], "MA-010")
        for table in self.tables.values():
            for record in table:
                self.assertFalse(
                    {"person", "person_id", "household_id", "staff_id"} & record.keys()
                )
                for field, value in record.items():
                    if (field == "key" or field.endswith("_key")) and value:
                        self.assertIn(value, self.facts)
                        if "site_id" in record:
                            self.assertEqual(
                                self.facts[value]["site_id"], record["site_id"]
                            )

    def test_opening_references_cover_services_without_duplicating_changes(self):
        self.assertIn("registers/country/institutions.csv", model.FILES)
        offers = self.tables["case_offerings"]
        refs = {s["site_id"]: s for s in self.tables["sites"]}
        self.assertEqual(len(offers), 22)
        self.assertEqual(len({o["operator"] for o in offers}), 7)
        self.assertEqual({o["site_id"] for o in offers}, set(refs))
        for o in offers:
            self.assertEqual(o["as_of"], model.DAY)
            self.assertEqual(o["operator"], refs[o["site_id"]]["operator"])
            self.assertTrue(o["operator_name"])
        targets = {s["site_id"] for s in self.tables["facilities"]}
        self.assertTrue(
            {o["referral_site_id"] for o in offers if o["referral_site_id"]} <= targets
        )
        pairs = {(o["site_id"], o["service"]) for o in offers}
        for visit in self.tables["pyr_visits"]:
            self.assertIn((visit["site_id"], visit["service"]), pairs)
            self.assertEqual(
                self.facts[visit["report_key"]]["aspect"], visit["activity"]
            )

    def test_cancellation_rehearsal_cannot_replace_the_history(self):
        sessions = self.tables["counter_exercise"]
        rows = [r for r in self.tables["pyr_visits"] if r["site_id"] == "PS-008"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(self.facts["PY-013"]["value"], "held")
        self.assertEqual({s["branch"] for s in sessions}, {"resumed", "refused"})
        self.assertEqual({s["original_status"] for s in sessions}, {"cancelled"})
        self.assertEqual({s["original_date"] for s in sessions}, {rows[0]["effective"]})
        self.assertEqual(
            {str(s["capacity"]) for s in sessions}, {rows[0]["offered_slots"]}
        )
        for name, table in self.tables.items():
            if name != "counter_exercise":
                self.assertFalse(
                    any("branch" in row or "trace" in row for row in table)
                )

    def test_month_end_explicit_uncertainty(self):
        december = next(
            r
            for r in self.tables["months"]
            if r["aspect"] == "appointment_slots"
            and r["site_id"] == "PS-002"
            and r["month"] == "2023-12"
        )
        self.assertEqual(
            (december["as_reported"], december["revised"], december["comparison"]),
            ("9", "12", "changed"),
        )
        may = next(
            r
            for r in self.tables["months"]
            if r["aspect"] == "task_light" and r["month"] == "2025-05"
        )
        self.assertEqual(
            (may["as_reported"], may["revised"], may["comparison"]),
            ("", "working", "late"),
        )
        self.assertEqual(self.facts[may["revised_key"]]["recorded"], "2025-06-02")

    def test_reject_edited_directory(self):
        def changed(path):
            return "altered" if path.name == "sites.csv" else sha(path)

        sha = model.sha
        with (
            patch.object(model, "sha", changed),
            self.assertRaisesRegex(ValueError, "directory/sites.csv"),
        ):
            bundle.collect(ROOT / "data")

    def test_opening_position_and_boundary(self):
        openings = {r["site_id"]: r for r in self.tables["facilities"]}
        self.assertEqual(openings["HF-002"]["location_as_of"], "2026-01-01")
        doors = self.tables["premises"]
        self.assertEqual(
            [r["site_id"] for r in doors if r["entrance"] == "atm"], ["AT-002"]
        )
        self.assertEqual((len(doors), len({r["site_id"] for r in doors})), (71, 70))
        main = {r["site_id"]: r for r in doors if r["entrance"] == "main"}
        self.assertEqual(main["HF-002"]["built_year"], 1988)
        self.assertEqual(main["HF-002"]["opening_year"], "1967")
        self.assertEqual(
            sum(
                r["opening_year"] != "" and int(r["opening_year"]) < r["built_year"]
                for r in main.values()
            ),
            8,
        )
        self.assertEqual(self.facts["CY-001"]["access_point"], "shelter")
        self.assertEqual(self.facts["CY-001"]["door_id"], "D-0271-07654X")
        self.assertEqual(
            [r["site_id"] for r in doors if r["entrance"] == "shelter"], ["SC-006"]
        )
        self.assertTrue(
            all(
                not r["door_id"]
                for r in self.facts.values()
                if r["site_id"] == "HF-169"
            )
        )
        by_id = {s["site_id"]: s for s in self.tables["sites"]}
        self.assertEqual(by_id["SC-006"]["position"], "entrance")
        self.assertEqual(by_id["HF-169"]["position"], "register point")
        self.assertEqual(by_id["HF-169"]["door_id"], "")
        self.assertNotEqual(
            by_id["SC-006"]["shelter_address_id"], by_id["SC-006"]["address_id"]
        )
        self.assertEqual(
            set(r["source"] for r in self.tables["changes"] if r["source"]),
            {r["source"] for r in self.tables["sources"]},
        )

    def test_cross_case_baseline(self):
        periods = self.tables["intervals"]
        keys = {r["key"]: r for r in periods}
        self.assertNotIn("CY-012", keys)
        self.assertNotIn("MA-010", keys)
        self.assertNotIn("PY-007", keys)
        self.assertEqual(keys["HA-003"]["calendar_days"], 2)
        self.assertEqual(keys["HA-005"]["calendar_days"], 17)
        self.assertEqual(keys["MA-021"]["calendar_days"], 14)
        self.assertEqual(keys["AS-012"]["until"], "2025-07-01")
        for day in {
            r[k]
            for r in periods
            for k in ("effective", "until")
            if r[k] <= "2026-04-30"
        }:
            statuses = model.visible(
                [model.restore(r) for r in self.facts.values()], day, "2026-04-30"
            )
            self.assertEqual(
                {r["key"] for r in statuses if r["kind"] == "state"},
                {r["key"] for r in periods if r["effective"] <= day < r["until"]},
                day,
            )
        all_rows = self.tables["changes"]
        for r in all_rows:
            if r["phase"] == "scenario":
                self.assertGreater(r["effective"], model.DAY)
            elif r["phase"] == "opening":
                self.assertEqual(r["effective"], model.DAY)
            else:
                self.assertLess(r["effective"], model.DAY)
        self.assertEqual(len(self.tables["opening_state"]), 15)
        self.assertEqual(
            {r["case"] for r in self.tables["opening_state"]}, {"pyr", "marindi"}
        )


class Portable(unittest.TestCase):
    def test_rebuild_compare_and_query(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "demo"
            bundle.install(folder)
            with self.assertRaises(FileExistsError):
                bundle.install(folder)
            bundle.check(folder)
            for link in re.findall(
                r"\]\(([^)]+)\)", (folder / "INFRASTRUCTURE-HISTORY.md").read_text()
            ):
                self.assertTrue((folder / link.split("#")[0]).is_file(), link)
            html = (folder / "index.html").read_text()
            payload = json.loads(
                html.split('<script id="data" type="application/json">')[1].split(
                    "</script>"
                )[0]
            )
            self.assertEqual(len(payload["downloads"]), 15)
            self.assertEqual(len(payload["offerings"]), 22)
            self.assertIn("case_offerings.csv", payload["downloads"])
            self.assertNotIn("counter_exercise.csv", payload["downloads"])
            self.assertEqual(
                bundle.tabulate(payload["counter"]),
                (folder / "counter_exercise.csv").read_bytes(),
            )
            self.assertEqual(len(payload["buildings"]), 69)
            for filename, table in payload["downloads"].items():
                self.assertEqual(table, (folder / filename).read_text())
            self.assertFalse(
                any(
                    s in html
                    for s in ("@@SCRIPT@@", "@@DATA@@", "/Users/", "/Volumes/")
                )
            )

            def run(*args, code=0):
                result = subprocess.run(
                    [sys.executable, "-B", str(folder / "query.py"), *args],
                    cwd=work,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, code, result.stderr)
                if not code:
                    self.assertEqual(result.stderr, "")
                    return result.stdout
                return result.stderr

            self.assertIn("verified", run("--verify"))
            # A redirected export may be opened on a different operating system.
            legacy = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(folder / "query.py"),
                    "--on",
                    "2022-03-14",
                    "--known",
                    "2022-03-16",
                    "--case",
                    "marindi",
                ],
                env=dict(os.environ, PYTHONIOENCODING="cp1252"),
                cwd=work,
                capture_output=True,
                check=True,
            )
            self.assertEqual(legacy.stderr, b"")
            self.assertEqual(
                legacy.stdout.decode("utf-8"),
                run("--on", "2022-03-14", "--known", "2022-03-16", "--case", "marindi"),
            )
            intervals = list(
                csv.DictReader(
                    StringIO(
                        run(
                            "--on",
                            "2025-08-18",
                            "--known",
                            "2025-08-18",
                            "--intervals",
                            "--site",
                            "HF-002",
                        )
                    )
                )
            )
            self.assertEqual(
                next(r["calendar_days"] for r in intervals if r["key"] == "MA-021"),
                "15",
            )
            later = list(
                csv.DictReader(
                    StringIO(
                        run(
                            "--on",
                            "2025-08-18",
                            "--known",
                            "2025-08-19",
                            "--intervals",
                            "--site",
                            "HF-002",
                        )
                    )
                )
            )
            self.assertEqual(
                next(r["calendar_days"] for r in later if r["key"] == "MA-021"), "14"
            )
            # Maps can travel separately, but a stale companion must be visible.
            maps = folder / "gis"
            maps.mkdir()
            for name in ("History.gpkg", "History.qgz"):
                (maps / name).write_bytes(b"example only")
            self.assertIn("GIS", run("--verify", code=2))
            bundle.seal_maps(folder)
            self.assertIn("GIS", run("--verify"))
            bundle.check(folder)
            (maps / "History.gpkg").write_bytes(b"stale")
            self.assertIn("GIS", run("--verify", code=2))
            with self.assertRaisesRegex(ValueError, "GIS"):
                bundle.check(folder)
            (maps / "History.gpkg").write_bytes(b"example only")
            for known, value in [
                ("2024-01-01", "9"),
                ("2024-01-09", "15"),
                ("2024-01-16", "12"),
            ]:
                result = run("--on", "2024-01-01", "--known", known, "--site", "PS-002")
                self.assertEqual(
                    [r["value"] for r in csv.DictReader(StringIO(result))], [value]
                )
            self.assertIn("CY-001", run("--case", "cyclone", "--on", "2025-02-11"))
            self.assertNotIn("CY-001", run("--case", "cyclone", "--on", "2025-02-12"))
            self.assertIn(
                "CY-001", run("--case", "cyclone", "--on", "2025-02-12", "--ledger")
            )
            self.assertIn(
                "Unknown site", run("--site", "HF-999", "--on", "2025-03-01", code=2)
            )
            self.assertIn("date", run("--on", "2025-02-29", code=2))
            self.assertIn("outside", run("--on", "2027-01-01", code=2))
            manifest = json.loads((folder / "history.json").read_text())
            self.assertIn("addresses/addresses.gpkg", manifest["inputs"]["G2_files"])
            self.assertEqual(manifest["inputs"]["P2"], model.P2)
            self.assertEqual(manifest["alternatives"], ["counter_exercise.csv"])
            self.assertEqual(manifest["inputs"]["G2"], model.G2)
            (folder / "changes.csv").write_bytes(b"edited")
            self.assertIn("changes.csv", run("--verify", code=2))
            with self.assertRaisesRegex(ValueError, "changes.csv"):
                bundle.check(folder)


if __name__ == "__main__":
    unittest.main()
