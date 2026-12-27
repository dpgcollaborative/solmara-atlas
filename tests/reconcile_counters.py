"""Check birth-weighted counter alternatives and notification routes on G2."""

from collections import Counter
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
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_counters as counters  # noqa: E402

DATA = ROOT / "data"
STAGE = Path(os.getenv("SOLMARA_RECONCILED", DATA / "reconciled"))


def read(path):
    with path.open(encoding="utf-8", newline="") as fp:
        return list(csv.DictReader(fp))


def stage(folder):
    for file in (
        "directory/sites.csv",
        "directory/combined.csv",
        "directory/staff.csv",
        "population/registration/places.csv",
        "population/registration/summary.json",
    ):
        (folder / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(STAGE / file, folder / file)


class Choice(unittest.TestCase):
    def test_penalty_precedes_ranking_and_backup_must_change_place(self):
        desks = {
            k: dict(
                place_id=p, stop_id=k, position=position, hours=hours, registrar_id=""
            )
            for k, p, position, hours in (
                ("a", "P", "centre", "unknown"),
                ("b", "P", "entrance", "illustrative"),
                ("c", "Q", "entrance", "illustrative"),
            )
        }
        costs = {"a": 49, "b": 60, "c": 60.01}
        base = counters.choice(costs, desks, 0)
        self.assertEqual((base["civil_id"], base["backup_id"]), ("a", "c"))
        self.assertEqual(base["screen"], "illustrative_within60")
        slower = counters.choice(costs, desks, 15)
        self.assertEqual(slower["civil_id"], "b")
        self.assertEqual(slower["screen"], "illustrative_within60")
        self.assertEqual(
            counters.choice({"a": 49}, desks, 0)["screen"], "unknown_only_within60"
        )
        self.assertEqual(counters.choice({"a": 49}, desks, 15)["screen"], "beyond60")
        self.assertEqual(counters.choice({}, desks, 0)["screen"], "unreachable")

    def test_zero_unresolved_is_distinct_from_no_route(self):
        desks = {
            "a": dict(
                place_id="P",
                stop_id="P",
                position="centre",
                hours="unknown",
                registrar_id="",
            )
        }
        result = counters.choice({"P": 0}, desks, 0)
        self.assertEqual(result["minutes"], 0)
        self.assertIsNone(result["backup_minutes"])
        self.assertEqual(result["hours"], "unknown")


class FullReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.out = Path(folder.name)
        stage(cls.out)
        cls.summary = counters.build(DATA, cls.out)
        cls.folder = cls.out / "counters"
        cls.places = read(cls.folder / "places.csv")
        cls.notifications = read(cls.folder / "notifications.csv")
        cls.sites = {r["site_id"]: r for r in read(STAGE / "directory/sites.csv")}

    def test_never_add_scenarios_or_mix_p1_births(self):
        places = {
            r["place_id"]: r for r in read(STAGE / "population/registration/places.csv")
        }
        totals = read(self.folder / "totals.csv")
        self.assertEqual(len(totals), 6)
        self.assertEqual(len(self.places), 415 * 6)
        for total in totals:
            rows = [
                r
                for r in self.places
                if (r["scenario"], r["case"]) == (total["scenario"], total["case"])
            ]
            self.assertEqual(
                {r["place_id"]: r["births"] for r in rows},
                {k: r["births"] for k, r in places.items()},
            )
            counts = Counter()
            for row in rows:
                counts[row["screen"]] += int(row["births"])
            self.assertEqual(sum(counts.values()), 23728)
            for screen, count in counts.items():
                self.assertEqual(int(total[screen]), count)
            self.assertEqual(
                int(total["unreachable"]), 408 if total["scenario"] == "no_ferry" else 0
            )
        self.assertEqual(
            self.summary, json.loads((self.folder / "summary.json").read_text())
        )

    def test_notification_provider_evidence_and_marindi(self):
        self.assertEqual(len(self.notifications), 25 * 6)
        rows = {
            r["origin_id"]: r
            for r in self.notifications
            if r["scenario"] == "rainy_mixed" and r["case"] == "official"
        }
        providers = {
            k
            for k, r in self.sites.items()
            if "birth-notification" in r["services"].split(",")
        }
        self.assertEqual(len(providers), 24)
        self.assertEqual(set(rows), providers | {"HC-001"})
        self.assertEqual(rows["HC-001"]["basis"], "home_birth_role")
        self.assertEqual(rows["HC-001"]["notifier_id"], "STF-69")
        marindi = rows["HF-002"]
        self.assertEqual(
            (marindi["notifier_id"], marindi["civil_id"], marindi["registrar_id"]),
            ("STF-62", "PS-002", "STF-24"),
        )
        self.assertAlmostEqual(float(marindi["minutes"]), 3.302559878, places=5)
        self.assertEqual(rows["HF-073"]["hours"], "unknown")
        self.assertEqual(float(rows["HF-073"]["minutes"]), 0)

    def test_current_centre_routes_match_the_directory_across_both_seasons(self):
        routes = {(r["place_id"], r["scenario"], r["case"]): r for r in self.places}
        checked = 0
        for r in read(STAGE / "directory/access/places.csv"):
            if r["service"] != "civilOffices":
                continue
            actual = routes[r["place_id"], r["season"] + "_mixed", r["case"]]
            self.assertEqual(actual["civil_id"], r["centre_site"])
            self.assertAlmostEqual(
                float(actual["minutes"]), float(r["centre_min"]), places=5
            )
            checked += 1
        self.assertEqual(checked, 415 * 4)

    def test_command_recreates_the_same_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            stage(out)
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "scripts/reconcile_counters.py"),
                    str(DATA),
                    tmp,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(result.stderr, "")
            self.assertEqual(json.loads(result.stdout), self.summary)
            for path in self.folder.iterdir():
                self.assertEqual(
                    path.read_bytes(), (out / "counters" / path.name).read_bytes()
                )

    def test_never_carry_proxy_hours_or_outreach_into_counter_supply(self):
        records = {r["site_id"]: r for r in read(STAGE / "directory/combined.csv")}
        for r in self.places + self.notifications:
            if not r["civil_id"]:
                self.assertEqual(r["minutes"], "")
                continue
            office = self.sites[r["civil_id"]]
            self.assertEqual(office["service"], "civilOffices")
            self.assertEqual(office["registrar_id"], r["registrar_id"])
            self.assertEqual(
                r["hours"],
                "illustrative" if records[r["civil_id"]]["days"] else "unknown",
            )
            if r["backup_id"]:
                backup = self.sites[r["backup_id"]]
                self.assertNotEqual(office["place_id"], backup["place_id"])
                self.assertEqual(backup["service"], "civilOffices")
                self.assertLessEqual(float(r["minutes"]), float(r["backup_minutes"]))

    def test_cannot_inherit_proxy_schedule_and_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            counters.build(DATA, self.out)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stage(root)
            path = root / "directory/combined.csv"
            rows = read(path)
            next(r for r in rows if r["site_id"] == "CR-006")["days"] = "12345"
            with path.open("w", encoding="utf-8", newline="") as fp:
                writer = csv.DictWriter(fp, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "schedule"):
                counters.build(DATA, root)
            self.assertFalse((root / "counters").exists())


if __name__ == "__main__":
    unittest.main()
