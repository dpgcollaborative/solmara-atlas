"""Keep public examples tied to their specific edition, endpoint and assumption."""

import csv
from contextlib import closing
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from population_households import open_db, read_csv  # noqa: E402

STAGE = Path(sys.argv.pop(1)).resolve()


class Examples(unittest.TestCase):
    def test_journeys(self):
        with (ROOT / "data/reference/facility-travel.csv").open() as stream:
            journeys = {
                (r["originId"], r["siteId"], r["mode"], r["season"]): r
                for r in csv.DictReader(stream)
                if r["originId"] in {"HH-0000001", "ST-0904", "ST-0739"}
            }
        guide = (ROOT / "COUNTRY.md").read_text()
        self.assertIn("G2 facility trips", guide)
        for start, end, mode in [
            ("HH-0000001", "MK-001", "foot"),
            ("ST-0904", "HF-004", "foot"),
            ("ST-0739", "PS-004", "mixed"),
        ]:
            line = next(
                row
                for row in guide.splitlines()
                if f"`{end}`" in row and row.startswith("| G2")
            )
            for season in ("dry", "rainy"):
                row = journeys[start, end, mode, season]
                self.assertIn(f"{float(row['minutes']):.1f} min", line)
        with closing(open_db(STAGE / "people.sqlite")) as db:
            n, minimum, missing = (
                db.execute("""SELECT count(*),min(rainy_hospital_min),sum(rainy_hospital_min is null)
                FROM doors JOIN places USING(place_id) WHERE name IN ('Edor','Corga')""").fetchone()
            )
        self.assertGreater(minimum, 438)
        self.assertEqual(missing, 0)
        self.assertIn(f"all {n} occupied entrances", guide)

    def test_age_notes(self):
        guide = (ROOT / "POPULATION-GIS.md").read_text()
        rows = list(read_csv(STAGE / "access/cells.csv"))
        for k in ("ST-0904", "ST-0649"):
            for band in ("0-4", "65+"):
                n = sum(
                    int(r["residents"]) - int(r["rainy60"])
                    for r in rows
                    if r["age_band"] == band and r["place_id"] == k
                )
                self.assertIn(f" {n:,} ", guide.splitlines()[2])
        guide = (ROOT / "POPULATION-SENSITIVITY.md").read_text()
        national = json.loads((STAGE / "sensitivity/summary.json").read_text())[
            "national"
        ]
        for model in ("", "_timor", "_weak"):
            k = "alone65" + model
            span = f"{national[k + '_min']:,}–{national[k + '_max']:,}"
            self.assertIn(span, guide)

    def test_directory_entry(self):
        book = (ROOT / "README.md").read_text()
        for path in (
            "POPULATION.md",
            "COUNTRY-PRIORITIES.md",
            "data/population/Population.html",
        ):
            self.assertIn(f"]({path})", book)
        self.assertIn("data/reference/index.html", book)
        self.assertIn("2026.8-G2", book)


if __name__ == "__main__":
    unittest.main()
