"""Audit changes between two models for the same people."""

from pathlib import Path
import csv
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reference_comparison as compare  # noqa: E402


class Changes(unittest.TestCase):
    def test_exact_hour_and_unreachable(self):
        self.assertTrue(compare.within("60"))
        self.assertFalse(compare.within(""))
        self.assertFalse(compare.within("60.0000001"))

    def test_wrong_door(self):
        with self.assertRaisesRegex(ValueError, "match"):
            compare.check_key({"door_id": "D1"}, {"door_id": "D2"})


def verify(path):
    with (path / "comparison.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len(set(r["place_id"] for r in rows)) == 415
    for season in ("dry", "rainy"):
        for r in rows:
            assert int(r[season + "_g2"]) - int(r[season + "_field"]) == int(
                r[season + "_gained"]
            ) - int(r[season + "_lost"])
            assert int(r[season + "_lost"]) <= int(r[season + "_field"])
            assert int(r[season + "_gained"]) <= int(r[season + "_g2"])
    totals = {
        k: sum(int(r[k]) for r in rows)
        for k in rows[0]
        if k not in ("place_id", "name", "postcode")
    }
    assert (totals["residents"], totals["households"], totals["changed_labels"]) == (
        1318200,
        313233,
        173540,
    )
    assert (totals["rainy_g2"], totals["rainy_field"]) == (539177, 549522)
    assert (totals["dry_g2"], totals["dry_field"]) == (812756, 823028)
    assert totals["coast_1m_g2"] == 32943
    print(totals)


if __name__ == "__main__":
    if len(sys.argv) == 2 and Path(sys.argv[1]).is_dir():
        verify(Path(sys.argv[1]))
    else:
        unittest.main()
