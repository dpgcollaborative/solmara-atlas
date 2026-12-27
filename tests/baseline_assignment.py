"""Run against the sealed G2 and P2 packages, writing only a temporary comparison."""

from collections import Counter
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import baseline_assignment as ba  # noqa: E402
from population_households import read_csv  # noqa: E402

DATA = ROOT / "data"


class Comparisons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.out = cls.folder / "assignment"
        ba.build(DATA, cls.folder)
        cls.results = json.loads((cls.out / "summary.json").read_text())

    def rows(self, name, **criteria):
        return [
            r
            for r in read_csv(self.out / (name + ".csv"))
            if all(r[k] == str(v) for k, v in criteria.items())
        ]

    def test_seats(self):
        rows = self.rows("seats")
        self.assertEqual(len(rows), 415 * 3 * 2)

        def count(scenario, level, status):
            return sum(
                int(r["residents"])
                for r in rows
                if (r["scenario"], r["level"], r["status"]) == (scenario, level, status)
            )

        self.assertEqual(count("rainy_mixed", "district", "beyond60"), 369737)
        self.assertEqual(count("dry_mixed", "commune", "beyond60"), 101086)
        self.assertEqual(count("no_ferry", "district", "unreachable"), 18594)
        self.assertEqual(count("no_ferry", "commune", "unreachable"), 0)
        self.assertEqual(
            count("no_ferry", "district", "within60"),
            count("rainy_mixed", "district", "within60"),
        )

    def test_acceptance(self):
        base = {
            (r["scenario"], r["case"], r["place_id"]): (r["civil_id"], r["minutes"])
            for r in read_csv(DATA / "reconciled/counters/places.csv")
        }
        routes = self.rows("offices")
        self.assertEqual(len(routes), 3 * len(base))
        taken = Counter()
        for r in routes:
            if r["policy"] == "nearest":
                self.assertEqual(
                    (r["civil_id"], r["minutes"]),
                    base[r["scenario"], r["case"], r["place_id"]],
                )
            if r["civil_id"]:
                taken[r["scenario"], r["case"], r["policy"], r["civil_id"]] += int(
                    r["births"]
                )
            if r["policy"] == "district" and r["district_code"] == "XS-0101":
                self.assertEqual((r["status"], r["minutes"]), ("unmatched", ""))
            if r["policy"] == "partner" and r["district_code"] == "XS-0101":
                self.assertEqual(r["civil_id"], "PS-003")
        workload = self.rows("counter_load")
        self.assertEqual(len(workload), 22 * 3 * 2 * 3)
        for r in workload:
            self.assertEqual(
                int(r["births"]),
                taken[r["scenario"], r["case"], r["policy"], r["civil_id"]],
            )
        wet = {
            r["policy"]: r
            for r in self.results["offices"]
            if r["case"] == "official" and r["scenario"] == "rainy_mixed"
        }
        self.assertEqual(
            (wet["nearest"]["outside_places"], wet["nearest"]["outside_births"]),
            (73, 2112),
        )
        self.assertEqual(
            [wet[k]["within60"] for k in ("nearest", "district", "partner")],
            [17303, 17115, 17115],
        )
        self.assertEqual(
            [wet[k]["unmatched"] for k in ("nearest", "district", "partner")],
            [0, 415, 0],
        )

    def test_exchange(self):
        wet = self.results["health"]["rainy_mixed"]
        self.assertEqual(
            (wet["beyond60"], wet["alternative_plus15"], wet["places_plus15"]),
            (80648, 5822, 3),
        )
        rows = self.rows("exchange")
        self.assertEqual(len(rows), 4)
        for field in ("place_id", "site_id"):
            for key in {r[field] for r in rows}:
                self.assertEqual(
                    sum(
                        int(r["after"]) - int(r["before"])
                        for r in rows
                        if r[field] == key
                    ),
                    0,
                )
        self.assertEqual(
            sum(int(r["after"]) for r in rows if r["site_id"] == "HF-058"), 8461
        )
        self.assertEqual(
            self.results["shared_services"], ["antenatal", "immunisation", "outpatient"]
        )
        self.assertEqual(len({r["refers_to"] for r in rows}), 2)
        stops = self.rows("exchange_stops")
        self.assertEqual(len(stops), 8)
        for r in stops:
            if r["season"] == "rainy":
                self.assertGreater(float(r["saving_min"]), 0)
                if r["place_id"] == "ST-0208":
                    self.assertEqual(float(r["after_min"]), int(r["proxy_minutes"]))
                elif r["proxy_minutes"] == "0":
                    self.assertEqual(
                        [round(float(r[k]), 2) for k in ("before_min", "after_min")],
                        [65.88, 52.81],
                    )
        for row in self.rows("exchange_doors", season="rainy"):
            if row["place_id"] == "LC-020102-04":
                self.assertEqual(int(row["faster"]), 2390)
                self.assertEqual(
                    int(row["before_within60"]),
                    0 if row["proxy_minutes"] == "15" else 72,
                )
                self.assertEqual(int(row["after_within60"]), 1191)
            elif row["proxy_minutes"] == "15":
                self.assertEqual(int(row["faster"]), 16189)
                self.assertEqual(int(row["eligible_min"]), 0)
                self.assertGreaterEqual(int(row["eligible_max"]), 2390)
        witness = self.rows("exchange_example")
        self.assertEqual(len({r["door_id"] for r in witness}), len(witness))
        for p in ("LC-020102-04", "ST-0208"):
            selected = [r for r in witness if r["place_id"] == p]
            self.assertEqual(sum(int(r["residents"]) for r in selected), 2390)
            # Use published precision for ties so CSV readers can reproduce the ranking.
            rank = [
                (
                    -min(
                        float(r["rainy_saving_min"]),
                        float(r["rainy_plus15_saving_min"]),
                    ),
                    r["door_id"],
                )
                for r in selected
            ]
            self.assertTrue(rank == sorted(rank))
            if p == "ST-0208":
                self.assertTrue(
                    all(float(r["dry_plus15_saving_min"]) < 0 for r in selected)
                )
            self.assertTrue(
                all(
                    float(r["rainy_saving_min"]) > 0
                    and float(r["rainy_plus15_saving_min"]) > 0
                    for r in selected
                )
            )

    def test_schools(self):
        rows = self.rows("school_fit")
        self.assertEqual(len(rows), 2 * 2 * 3 * 91)
        default = {
            int(r["seats"]): r
            for r in rows
            if r["season"] == "rainy" and r["limit"] == "60" and r["boundary"] == "open"
        }
        self.assertEqual(len(default), 91)
        for n, r in default.items():
            self.assertEqual(
                r["winner"], "national_load" if 201 <= n <= 249 else "planned"
            )
            self.assertEqual(int(r["capacity"]), 620 * n)
        self.assertEqual(int(default[224]["national_load"]), 124002)
        self.assertEqual(int(default[224]["planned"]), 121632)
        risks = self.rows("school_regret", season="rainy", boundary="open")
        self.assertEqual(
            {r["limit"]: r["minimax"] for r in risks},
            {"30": "national_load", "45": "planned", "60": "national_load"},
        )
        control = json.loads(
            (DATA / "reconciled/population/schools/summary.json").read_text()
        )["primary"]["walk"]
        for r in rows:
            if r["boundary"] == "open" and int(r["seats"]) in (179, 224, 269):
                key = "fit_" + {179: "low", 224: "base", 269: "high"}[int(r["seats"])]
                if r["limit"] != "60":
                    key += "_" + r["limit"]
                for layout in ("planned", "national_load"):
                    self.assertEqual(int(r[layout]), control[layout][r["season"]][key])
        for layout in ("planned", "national_load"):
            other = "planned" if layout == "national_load" else "national_load"
            self.assertEqual(
                self.results["schools"]["max_regret"][layout],
                max(int(r[other]) - int(r[layout]) for r in rows),
            )

    def test_guards(self):
        with self.assertRaises(FileExistsError):
            ba.build(DATA, self.folder)
        with self.assertRaisesRegex(ValueError, "Use an unsealed folder"):
            ba.build(DATA, DATA / "reconciled" / "nested")
        with self.assertRaisesRegex(ValueError, "Unexpected parent edition"):
            other = self.folder / "unsealed"
            (other / "reconciled").mkdir(parents=True)
            (other / "reconciled" / "SHA256SUMS").write_text("different")
            ba.build(other, self.folder / "another")
        self.assertFalse((self.folder / "another").exists())


if __name__ == "__main__":
    unittest.main()
