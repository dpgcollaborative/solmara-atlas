"""The service overlay must stay usable and verifiable away from the Atlas checkout."""

import argparse
import csv
from pathlib import Path
import shutil
import json
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_verify as verify  # noqa: E402
import reconcile_release as release  # noqa: E402


class Guard(unittest.TestCase):
    def test_manifest_catches_tampering(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td)
            (f / "results").mkdir()
            p = f / "results/data.txt"
            p.write_text("verified")
            sha = release.seal(f)
            self.assertEqual(verify.check_files(f, sha), 1)
            with self.assertRaisesRegex(ValueError, "manifest"):
                verify.check_files(f, "0" * 64)
            p.write_text("edited")
            with self.assertRaisesRegex(ValueError, "data.txt"):
                verify.check_files(f, sha)
            with self.assertRaises(FileExistsError):
                release.seal(f)

    def test_cross_release_guard(self):
        with self.assertRaises(FileExistsError):
            release.prepare(ROOT / "data", ROOT / "data/reference")
        with tempfile.TemporaryDirectory() as path:
            f = Path(path)
            (f / "SHA256SUMS").write_text(("0" * 64) + "  ../other\n")
            with self.assertRaisesRegex(ValueError, "path"):
                verify.check_files(f)

    def test_event_sites_and_staff(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            release.registers(ROOT / "data", stage)
            src = ROOT / "data/population/events"
            shutil.copytree(src, stage / "population/events")
            release.align_events(stage)
            current = verify.keyed(stage / "population/events/sites.csv", ["site_id"])
            self.assertEqual(
                (
                    current[("HC-001",)]["connection"],
                    current[("HC-001",)]["g2_connection"],
                ),
                ("fixed", "mobile-data"),
            )
            self.assertEqual(
                {
                    k
                    for k, r in current.items()
                    if r["connection"] != r["g2_connection"]
                },
                {("HC-001",)},
            )
            self.assertTrue((stage / "registers/country/staff.csv").exists())
            target = stage / "registers/country/staff.csv"
            target.write_text("id\\nSTF-00\\n")
            with self.assertRaisesRegex(ValueError, "staff"):
                release.align_events(stage)

    def test_sources_and_comparisons(self):
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path)
            info = release.registers(ROOT / "data", folder)
            self.assertEqual(info["moves"], 19)
            self.assertEqual(
                info["travel-times"],
                dict(rows=396, time_changes=72, destination_changes=0),
            )
            self.assertEqual(
                info["hospital-access"],
                dict(rows=264, time_changes=115, destination_changes=3),
            )
            self.assertEqual(verify.controls(folder), info)
            # A replaced published source must never count as a local adjustment.
            shutil.copyfile(
                folder / "registers/health/facilities.csv",
                folder / "published/facilities.csv",
            )
            with self.assertRaisesRegex(ValueError, "facilities.csv"):
                verify.controls(folder)


class Packaged(unittest.TestCase):
    def test_selected_services(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            (data / "reconciled").symlink_to(FOLDER.resolve(), target_is_directory=True)
            (data / "reference").symlink_to(
                (ROOT / "data/reference").resolve(), target_is_directory=True
            )
            shutil.copyfile(ROOT / "data/atlas.json", data / "atlas.json")
            pinned = release.selection(FOLDER)
            path = data / "services.json"
            path.write_text(json.dumps(pinned))
            self.assertEqual(release.current(data).resolve(), FOLDER.resolve())
            for key in [
                "current",
                "root",
                "manifest_sha256",
                "geography_manifest_sha256",
            ]:
                path.write_text(json.dumps(pinned | {key: "other"}))
                with self.assertRaisesRegex(ValueError, "service selection"):
                    release.current(data)
            path.write_text(json.dumps(pinned))
            (data / "atlas.json").write_text(json.dumps({"current": "other geography"}))
            with self.assertRaisesRegex(ValueError, "geography"):
                release.current(data)

    def test_distinct_stories(self):
        self.assertEqual(
            (FOLDER / "cases/index.html").read_bytes(),
            (ROOT / "journeys/index.html").read_bytes(),
        )
        self.assertIn("cases/index.html", (FOLDER / "RECONCILED.md").read_text())
        self.assertNotEqual(
            (FOLDER / "journeys/index.html").read_bytes(),
            (FOLDER / "cases/index.html").read_bytes(),
        )

    def test_model_boundaries(self):
        self.assertEqual(
            release.compatibility(ROOT / "data", FOLDER)["shared_named_destinations"],
            14,
        )
        for filename in list(FOLDER.glob("*.md")):
            import re

            for href in re.findall(r"\]\(([^)]+)\)", filename.read_text()):
                if href.startswith(("https://", "#")):
                    continue
                self.assertTrue(
                    (FOLDER / href.split("#")[0]).exists(), (filename.name, href)
                )

    def test_relocated(self):
        meta = verify.verify(FOLDER)
        self.assertEqual(meta["edition"], "2026.8-P2")
        self.assertEqual(meta["geography"], "2026.8-G2")
        self.assertEqual(len(meta["sources"]), 6)
        self.assertEqual(
            json.loads((FOLDER / "population/summary.json").read_text())["edition"],
            meta["edition"],
        )
        for filename in [
            "Services.gpkg",
            "Services.qgz",
            "journeys/index.html",
            "RECONCILED.md",
            "query.py",
            "index.html",
        ]:
            self.assertGreater((FOLDER / filename).stat().st_size, 500, filename)
        with (FOLDER / "population/area_services.csv").open() as f:
            navaro = next(r for r in csv.DictReader(f) if r["code"] == "XS-040204")
        self.assertEqual(
            (navaro["under5_registered"], navaro["age0_4"]), ("19329", "19884")
        )
        self.assertEqual(
            release.selection(FOLDER)["manifest_sha256"],
            verify.sha(FOLDER / "SHA256SUMS"),
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path, nargs="?")
    FOLDER = cli.parse_args().folder
    tests = [Guard] if not FOLDER else [Guard, Packaged]
    result = unittest.TextTestRunner().run(
        unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromTestCase(test) for test in tests
        )
    )
    sys.exit(not result.wasSuccessful())
