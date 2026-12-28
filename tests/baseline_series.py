"""An opening count, a linked series and the earlier estimates have different keys."""

import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import baseline_series as bs  # noqa: E402


class Series(unittest.TestCase):
    def test_scoped_keys(self):
        key = bs.key("2026.8-P2", "HH-1000076", 2)
        self.assertNotEqual(key, bs.key("2026.8-P1", "HH-1000076", 2))
        with self.assertRaisesRegex(ValueError, "series"):
            bs.require_series(key, "2026.8-P1")
        with self.assertRaises(ValueError):
            bs.require_series("HH-1000076/2", "2026.8-P2")

    def test_record_date_and_valid_date(self):
        roster, events, _ = bs.example(ROOT / "data")

        def asof(valid, recorded):
            return bs.state(roster, events, valid, recorded)

        start = asof("2026-01-01", "2026-01-01")
        self.assertEqual(len(start["people"]), 11)
        self.assertEqual(start["vacant"], [])
        old = asof("2026-02-16", "2026-02-16")
        corrected = asof("2026-02-16", "2026-04-30")
        self.assertNotEqual(old["vacant"], corrected["vacant"])
        self.assertEqual(asof("2026-01-01", "2026-04-30"), start)
        later = asof("2026-04-30", "2026-04-30")
        self.assertEqual(
            later,
            bs.state(roster, events + [dict(events[-1])], "2026-04-30", "2026-04-30"),
        )
        self.assertEqual(len(later["people"]), 11)
        self.assertEqual(later["births"], 1)
        self.assertEqual(later["deaths"], 1)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            bs.state(
                roster,
                events + [dict(events[-1], effective="2026-03-30")],
                "2026-04-30",
                "2026-04-30",
            )

    def test_import_guard(self):
        roster, events, _ = bs.example(ROOT / "data")
        for field, value in (
            ("person", "OTHER/P01"),
            ("source_key", bs.key("2026.8-P1", "HH-1000076", 1)),
        ):
            with self.assertRaisesRegex(ValueError, "series"):
                bs.state(
                    [{**roster[0], field: value}, *roster[1:]],
                    events,
                    "2026-03-01",
                    "2026-04-30",
                )

    def test_cross_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            bs.build(ROOT / "data", Path(tmp))
            folder = Path(tmp) / "population"
            stats = json.loads((folder / "summary.json").read_text())
            self.assertEqual(
                [
                    stats[k]
                    for k in (
                        "paired_rows",
                        "age_diff",
                        "adult_diff",
                        "older_diff",
                        "minimum_mismatch",
                        "named",
                    )
                ],
                [1318200, 1298302, 556236, 165450, 1220213, 24],
            )
            with (folder / "cohorts.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 83 * 4)
            self.assertEqual(
                [int(r["residual"]) for r in rows if r["code"] == "XS"],
                [-2328, 126, 1598, -1707],
            )
            self.assertEqual(
                sum(
                    r["level"] == "commune"
                    and r["age"] == "10-14"
                    and int(r["residual"]) > 0
                    for r in rows
                ),
                20,
            )
            self.assertEqual(stats["communes_under18_excess"], 15)
            self.assertEqual(stats["one_adult_four_minors"], 0)
            self.assertEqual(stats["alternative_same_entrance"], True)


if __name__ == "__main__":
    unittest.main()
