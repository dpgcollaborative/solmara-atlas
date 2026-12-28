"""Check the story joins against the offline Atlas and its R1 runner."""

import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.journeys_sources import load_sources  # noqa: E402


def archive_with_health(health):
    archive = io.BytesIO()
    with ZipFile(archive, "w") as output:
        output.writestr("solmara-atlas-test/data/health/timeline.csv", health)
    return archive


class StorySources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_sources(ROOT)

    def test_one_birth_and_later_handoffs(self):
        self.assertEqual(json.loads(json.dumps(self.data)), self.data)
        events = self.data["events"]
        self.assertEqual(len(events), 13)
        for key in ("E-012", "E-159"):
            birth = events[key]
            self.assertEqual(birth["date"], "2026-03-12")
            self.assertEqual(birth["person"], "P-001")
            self.assertEqual(birth["site"], "HF-002")
            self.assertIn("Nela Corgan", birth["event"])
        self.assertIn("pending", events["E-014"]["event"])
        self.assertEqual(events["E-165"]["site"], "HC-001")
        self.assertEqual(events["E-010"]["person"], "P-010")
        self.assertEqual(events["E-011"]["site"], "ID-003")
        self.assertEqual(events["E-048"]["person"], "P-005")
        self.assertEqual(events["E-016"]["person"], "P-012")
        self.assertEqual(events["E-017"]["site"], "BK-001")
        for path in self.data["sources"].values():
            self.assertTrue(path.startswith("data/"))
            self.assertNotIn("..", Path(path).parts)

    def test_january_homes_and_independent_stress_cases(self):
        self.assertEqual(
            self.data["homes"],
            {
                "HH-0000001": dict(door="D-0516-10584", place="ST-0516", closing=1700),
                "HH-0000002": dict(door="D-0325-08725", place="ST-0325", closing=590),
                "HH-0000003": dict(door="D-0739-16230", place="ST-0739", closing=780),
            },
        )
        self.assertEqual(
            self.data["shocks"],
            dict(
                farm_late=-1010,
                grant_late=-10,
                transfer_delayed=-1020,
                ferry_cancelled=-2260,
            ),
        )

    def test_tuesday_from_halvis_own_door(self):
        self.assertEqual(
            self.data["trips"],
            {
                "early": dict(
                    arrival="12:39",
                    home="17:57",
                    window="in_session",
                    fits=True,
                    status="unknown",
                ),
                "late": dict(
                    arrival="19:39",
                    home=None,
                    window="outside_session",
                    fits=None,
                    status="unknown",
                ),
                "cancelled": dict(
                    arrival=None,
                    home=None,
                    window="no_arrival",
                    fits=None,
                    status="disconnected",
                ),
            },
        )

    def test_health_archive_must_agree_with_country_birth(self):
        health = (ROOT / "data/health/timeline.csv").read_bytes()
        self.assertEqual(load_sources(ROOT, archive_with_health(health)), self.data)
        for old, new in (
            (b"2026-03-12", b"2026-03-13"),
            (b"P-001", b"P-003"),
            (b"Nela Corgan", b"Lina Corgan"),
            (b"HF-002", b"HC-001"),
        ):
            with self.subTest(old=old):
                with self.assertRaisesRegex(ValueError, "E-159"):
                    load_sources(ROOT, archive_with_health(health.replace(old, new)))
        birth = next(line for line in health.splitlines() if line.startswith(b"E-159,"))
        duplicate = birth.replace(b"E-159,", b"E-999,")
        with self.assertRaisesRegex(ValueError, "SCN-31"):
            load_sources(ROOT, archive_with_health(health + b"\n" + duplicate))

    def test_follow_up_action_must_match_the_agreed_source(self):
        path = ROOT / "data/health/timeline.csv"
        altered = path.read_bytes().replace(b"her first vaccines", b"a payment")
        self.assertNotEqual(path.read_bytes(), altered)
        with self.assertRaisesRegex(ValueError, "health/timeline.csv"):
            load_sources(ROOT, archive_with_health(altered))
        read = Path.read_bytes
        with patch.object(
            Path, "read_bytes", lambda p: altered if p == path else read(p)
        ):
            with self.assertRaisesRegex(ValueError, "health/timeline.csv"):
                load_sources(ROOT)

    def test_cannot_swap_the_two_tellen_households(self):
        read = Path.read_bytes

        def swapped(path):
            raw = read(path)
            if path == ROOT / "data/country/people.csv":
                return raw.replace(b"P-010,HH-0000003", b"P-010,HH-0000006")
            return raw

        with patch.object(Path, "read_bytes", swapped):
            with self.assertRaisesRegex(ValueError, "P-010"):
                load_sources(ROOT)

    def test_changed_population_accounts_and_route_inputs_are_rejected(self):
        read = Path.read_bytes
        for file in (
            "population/events/people.csv",
            "infrastructure/accounts/stress.csv",
            "regional-access/places/ST-0739.js",
        ):
            with self.subTest(file=file):

                def changed(path):
                    return read(path) + (b" " if path == ROOT / "data" / file else b"")

                with patch.object(Path, "read_bytes", changed):
                    with self.assertRaisesRegex(ValueError, Path(file).name):
                        load_sources(ROOT)


if __name__ == "__main__":
    unittest.main()
