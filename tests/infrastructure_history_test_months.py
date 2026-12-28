"""Partner extracts use only evidence available by the specified cutoffs."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history_months as months  # noqa: E402
import infrastructure_history_marindi as marindi  # noqa: E402
import infrastructure_history_cyclone as cyclone  # noqa: E402
from infrastructure_history_model import change, inputs  # noqa: E402


def beds(key, value, start, recorded, **kwargs):
    return change(
        key, "A", "beds", value, start, recorded, "Test", unit="beds", **kwargs
    )


class MonthEnds(unittest.TestCase):
    def test_leap_day_late_zero_correction_and_cutoff(self):
        source = [
            beds("first", 0, "2024-02-29", "2024-03-01"),
            beds("corrected", 3, "2024-02-29", "2024-04-04", replaces="first"),
            beds("later", 7, "2024-02-29", "2026-05-01", replaces="corrected"),
        ]
        rows = months.build(source)
        self.assertEqual(months.build(source[::-1]), rows)
        self.assertEqual(len(rows), 27)
        self.assertEqual(
            rows[0],
            dict(
                month="2024-02",
                on="2024-02-29",
                site_id="A",
                aspect="beds",
                unit="beds",
                as_reported="",
                as_reported_key="",
                revised="3",
                revised_key="corrected",
                revised_by="2026-04-30",
                comparison="late",
            ),
        )
        self.assertEqual(rows[1]["as_reported"], "0")
        self.assertEqual(rows[1]["as_reported_key"], "first")
        self.assertEqual(rows[1]["comparison"], "changed")
        self.assertEqual(rows[2]["comparison"], "unchanged")
        self.assertEqual(rows[-1]["on"], "2026-04-30")
        self.assertEqual(rows[-1]["as_reported"], "3")
        self.assertEqual(len(source), 3)

    def test_expiry_never_restores_prior_state_or_fills_gaps(self):
        rows = months.build(
            [
                beds("old", 20, "2023-01-01", "2023-01-01"),
                beds("short", 2, "2024-02-01", "2024-02-01", end="2024-02-29"),
                beds("next", 0, "2024-05-30", "2024-05-31", end="2024-06-01"),
            ]
        )
        self.assertEqual(rows[0]["month"], "2023-12")
        self.assertEqual(
            [r["as_reported"] for r in rows], ["20", "20", "", "", "", "0", ""]
        )
        self.assertEqual(rows[-1]["comparison"], "unknown")
        self.assertEqual(rows[-1]["revised_key"], "")
        self.assertEqual(rows[-1]["unit"], "beds")

    def test_same_value_and_retroactive_expiry(self):
        rows = months.build(
            [
                beds("first", 9, "2024-01-02", "2024-01-03"),
                beds(
                    "revision",
                    9,
                    "2024-01-02",
                    "2024-03-03",
                    replaces="first",
                    end="2024-02-02",
                ),
            ]
        )
        self.assertEqual(
            [r["comparison"] for r in rows],
            ["same_value_new_record", "withdrawn", "unknown"],
        )
        self.assertEqual(rows[0]["revised_key"], "revision")
        self.assertEqual(rows[1]["revised"], "")

    def test_events_and_short_intervals_supply_no_month_end_state(self):
        self.assertEqual(
            months.build(
                [
                    beds("event", 5, "2026-03-31", "2026-03-31", kind="event"),
                    beds("short", 1, "2026-04-02", "2026-04-03", end="2026-04-12"),
                    beds("future", 7, "2026-05-01", "2026-04-01"),
                ]
            ),
            [],
        )

    def test_one_unit_cannot_describe_two_different_measures(self):
        source = [
            beds("first", 10, "2024-01-01", "2024-01-01"),
            dict(beds("later", 3, "2024-01-20", "2024-02-02"), unit="wards"),
        ]
        with self.assertRaisesRegex(ValueError, "Incompatible units for A beds"):
            months.build(source)

    def test_marindi_and_cyclone(self):
        sites, anchors = inputs(ROOT / "data")
        source = marindi.build(sites, anchors) + cyclone.build(sites, anchors)
        rows = months.build(source)
        index = {(r["month"], r["site_id"], r["aspect"]): r for r in rows}
        self.assertEqual(len(index), len(rows))
        self.assertEqual(list(index), sorted(index))
        self.assertEqual(
            index["2024-01", "PS-002", "appointment_slots"]["as_reported_key"], "MA-011"
        )
        self.assertEqual(
            index["2025-08", "HF-002", "appointment_slots"]["revised_key"], "MA-022"
        )
        self.assertNotIn(("2025-12", "HC-001", "connection"), index)
        self.assertEqual(index["2026-01", "HC-001", "connection"]["revised"], "fixed")
        self.assertEqual(
            index["2025-02", "HF-174", "clinic_service"]["as_reported"], "open"
        )
        self.assertEqual(index["2025-04", "HF-174", "clinic_service"]["revised"], "")
        self.assertNotIn(("2025-05", "HF-174", "clinic_service"), index)


if __name__ == "__main__":
    unittest.main()
