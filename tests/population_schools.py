"""Run with uv run --no-project python -B tests/population_schools.py."""

import csv
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data/reference"
sys.path.insert(0, str(ROOT / "scripts"))
import population_schools as schools  # noqa: E402


class SchoolRules(unittest.TestCase):
    def test_rounding_preserves_national_total_and_story_limits(self):
        demand = schools.participation({"B": 4, "A": 1, "C": 1}, 80, {"C": 1}, {"B": 1})
        self.assertEqual(demand, {"A": 1, "B": 3, "C": 1})
        self.assertEqual(schools.participation({"B": 1, "A": 1}, 50), {"A": 1, "B": 0})
        with self.assertRaisesRegex(ValueError, "story"):
            schools.participation({"A": 1}, 80, {"A": 1}, {"A": 1})

    def test_capacity_bound_reroutes_competing_demand(self):
        # A can use either site, B only the first. A nearest-only rule loses a seat.
        self.assertEqual(
            schools.max_fit(
                {"A": 2, "B": 2, "C": 10},
                {"A": ["X", "Y"], "B": ["X"], "C": []},
                {"X": 2, "Y": 1},
            ),
            3,
        )

    def test_region_does_not_time_an_intra_place_trip(self):
        self.assertEqual(
            schools.nearest("A", {"A": 0}, {"A"}), ("same_place", "A", None)
        )
        self.assertEqual(
            schools.nearest("A", {"A": 0}, {"B"}), ("no_walk_route", "", None)
        )
        self.assertEqual(schools.nearest("A", {"B": 60}, {"B"}), ("within_60", "B", 60))
        self.assertEqual(
            schools.nearest("A", {"B": 60.01}, {"B"}), ("over_60", "B", 60.01)
        )


def mock_population(out):
    """Use a proportional fixture, independent of production population allocation."""
    with closing(
        sqlite3.connect((REFERENCE / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        rows = [
            dict(r)
            for r in db.execute(
                "select place_id, name, district_code, zone, residents, households "
                "from places order by place_id"
            )
        ]
    for key, count in (("age6_11", 143108), ("age12_14", 72143), ("age15_17", 70081)):
        remaining = count
        for row in rows:
            row[key] = count * row["residents"] // 1318200
            remaining -= row[key]
        for row in rows[:remaining]:
            row[key] += 1
    for row in rows:
        row["age12_17"] = row["age12_14"] + row["age15_17"]
    with (out / "places.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    with path.open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


class SchoolStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.out = Path(temp.name)
        mock_population(cls.out)
        cls.summary = schools.build(REFERENCE, cls.out)
        cls.folder = cls.out / "schools"
        cls.places = {r["place_id"]: r for r in read(cls.folder / "places.csv")}

    def test_regional_walk_limits_hold_locations_fixed(self):
        for level in ("primary", "secondary"):
            for layout in self.summary[level]["walk"].values():
                for season in layout.values():
                    for scale in ("low", "base", "high"):
                        fit = [
                            season[f"fit_{scale}_{minutes}"] for minutes in (30, 45)
                        ] + [season[f"fit_{scale}"]]
                        self.assertEqual(fit, sorted(fit))
        walk = {"dry": {"a": {"a": 0, "b": 31}, "b": {"a": 31, "b": 0}}}
        test = schools.compare(
            "test", {"primary": {"b": 1}}, walk, {"primary": {"a": 50, "b": 20}}, []
        )
        self.assertEqual(test["dry"]["fit_base_30"], 20)
        self.assertEqual(test["dry"]["fit_base_45"], 70)

    def test_national_totals_and_offerings(self):
        self.assertEqual(
            json.loads((self.folder / "summary.json").read_text()), self.summary
        )
        self.assertEqual(len(self.places), 415)
        self.assertEqual(len(read(self.folder / "districts.csv")), 12)
        for level, demand, named, planned in [
            ("primary", 138815, 7, 620),
            ("secondary", 113779, 3, 242),
        ]:
            for field, expected in [
                ("demand", demand),
                ("named", named),
                ("offerings", planned),
            ]:
                self.assertEqual(
                    sum(int(r[f"{level}_{field}"]) for r in self.places.values()),
                    expected,
                )
                self.assertEqual(self.summary[level][field], expected)
        named_rows = read(self.folder / "named.csv")
        self.assertEqual(len(named_rows), 10)
        self.assertEqual(len({r["site_id"] for r in named_rows}), 9)
        self.assertEqual(
            {r["band"] for r in named_rows if r["site_id"] == "SC-005"},
            {"primary", "lower"},
        )
        self.assertEqual(self.places["ST-0516"]["primary_named"], "2")
        self.assertEqual(self.places["ST-0739"]["secondary_named"], "1")

    def test_district_controls_and_named_reservations(self):
        for level in ("primary", "secondary"):
            totals = Counter()
            comparison = Counter()
            for row in self.places.values():
                n = int(row[f"{level}_offerings"])
                self.assertGreaterEqual(n, int(row[f"{level}_named"]))
                totals[row["district_code"]] += n
                initial = int(row[f"{level}_national_load"])
                self.assertGreaterEqual(initial, int(row[f"{level}_named"]))
                comparison[row["district_code"]] += initial
            controls = {
                r["districtCode"]: int(r[f"{level}Schools"])
                for r in read(ROOT / "data/country/districts.csv")
            }
            self.assertEqual(totals, controls)
            self.assertEqual(comparison, controls)

    def test_population_fixture_does_not_concentrate_every_primary_in_navaro(self):
        city = self.places["ST-0649"]
        self.assertEqual(int(city["primary_national_load"]), 95)
        self.assertLess(int(city["primary_offerings"]), 95)

    def test_stops_match_reference_router(self):
        # G2 g2_transport.Router, centre to centre on foot. The hospital is a
        # separate stop, so the Orvan to HF-004 leg itself would be shorter.
        with closing(
            sqlite3.connect(
                (REFERENCE / "solmara.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            for season, expected in (("dry", 357.988726499), ("rainy", 533.678140891)):
                matrix = schools.walk_matrix(db, self.places, season)
                self.assertAlmostEqual(matrix["ST-0904"]["ST-0271"], expected)
                self.assertNotIn("ST-0271", matrix["ST-0739"])

    def test_named_pyr_has_no_upper_secondary_walk(self):
        rows = read(self.folder / "access.csv")
        self.assertEqual(len(rows), 415 * 3 * 2 * 3)
        for row in rows:
            if row["place_id"] == "ST-0739" and row["layout"] == "named":
                expected = "no_walk_route" if row["band"] == "upper" else "same_place"
                self.assertEqual(row["status"], expected)
            if row["status"] in ("same_place", "no_walk_route"):
                self.assertEqual(row["regional_minutes"], "")
            else:
                self.assertGreater(float(row["regional_minutes"]), 0)

    def test_capacity_bounds_and_seasonality(self):
        for level in ("primary", "secondary"):
            info = self.summary[level]
            for layout in ("named", "planned", "national_load"):
                pair = info["walk"][layout]
                for season in ("dry", "rainy"):
                    result = pair[season]
                    self.assertEqual(
                        sum(
                            result[k]
                            for k in (
                                "same_place",
                                "within_60",
                                "over_60",
                                "no_walk_route",
                            )
                        ),
                        info["demand"],
                    )
                    self.assertLessEqual(result["fit_low"], result["fit_base"])
                    self.assertLessEqual(result["fit_base"], result["fit_high"])
                    self.assertLessEqual(
                        result["fit_high"], result["same_place"] + result["within_60"]
                    )
                self.assertLessEqual(pair["rainy"]["fit_base"], pair["dry"]["fit_base"])
            self.assertGreater(
                info["walk"]["planned"]["dry"]["fit_base"],
                info["walk"]["named"]["dry"]["fit_base"],
            )

    def test_reject_inconsistent_age_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "places.csv"
            rows = read(self.out / "places.csv")
            rows[0]["age12_17"] = "0"
            with path.open("w", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "age12_17"):
                schools.build(REFERENCE, Path(temp))
            self.assertFalse((Path(temp) / "schools").exists())


if __name__ == "__main__":
    unittest.main()
