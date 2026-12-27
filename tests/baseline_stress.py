"""Read the sealed scenario parents and exercise the complete stress comparison."""

from collections import Counter
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import baseline_stress as stress  # noqa: E402
from baseline_stress_payments import first_round, reserve  # noqa: E402
from population_households import read_csv  # noqa: E402

DATA = ROOT / "data"


class Operations(unittest.TestCase):
    def test_denials(self):
        free = {"A": (659, 4), "B": (480, 2)}
        denied = [(490, 0, "A"), (510, 1, "A")]
        links = {"A": [(7, "B")]}
        online = {"A": 0, "B": 0}
        after, result = reserve(links, online, [0, 0], free, denied, "short")
        self.assertEqual((after, result["no_destination"]), (free, 2))
        after, result = reserve(links, online, [50, 0], free, denied, "limited")
        self.assertEqual((after["B"], result["refused"]), ((625, 1), 1))
        for unavailable, reason in (
            ({"A": 0}, "offline"),
            ({"A": 0, "B": 51}, "receiver_out"),
            ({"A": 51, "B": 0}, "sender_out"),
        ):
            after, result = reserve(links, unavailable, [0, 0], free, denied, "limited")
            self.assertEqual((after, result["extra"], result[reason]), (free, 0, 2))
        for state, reason in (((660, 1), "no_slot"), ((480, 0), "no_stock")):
            _, result = reserve(
                links, online, [0, 0], {**free, "B": state}, denied, "redirect"
            )
            self.assertEqual(result[reason], 2)
        self.assertEqual(free["B"], (480, 2))

    def test_different_limits(self):
        arrivals = {"A": 1, "B": 5}
        buckets = {
            ("A", 0): [(0, 480, 0), (0, 481, 1)],
            ("B", 0): [(0, 599, i) for i in range(2, 4)],
        }
        *_, counts = first_round(buckets, arrivals, dict(paid=3, queue=0, empty=1))
        self.assertEqual((counts["staff_max"], counts["cash_max"]), (0, 1))


class Comparisons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.out = cls.folder / "stress"
        stress.build(DATA, cls.folder)
        cls.summary = json.loads((cls.out / "summary.json").read_text())

    def rows(self, name, **keys):
        return [
            r
            for r in read_csv(self.out / (name + ".csv"))
            if all(r[k] == str(v) for k, v in keys.items())
        ]

    def test_staff_limits(self):
        rows = self.rows("tills")
        self.assertEqual(len(rows), 635 * 4)
        for r in rows:
            self.assertEqual(int(r["paid"]) + int(r["remaining"]), int(r["stock"]))
            self.assertEqual(
                int(r["staff_max"]), min(int(r["queue"]), int(r["remaining"]))
            )
        rainy = self.summary["payment"]["tills"]["rainy-local"]
        self.assertEqual(
            [
                rainy[k]
                for k in (
                    "paid",
                    "queue",
                    "empty",
                    "remaining",
                    "staff_max",
                    "unfunded_queue",
                )
            ],
            [8368, 4180, 19, 6872, 456, 3724],
        )
        split = self.summary["payment"]["tills"]["rainy-local_split"]
        self.assertEqual((split["paid"], split["staff_max"]), (8824, 0))

    def test_bookings(self):
        rows = self.rows("payments")
        published = {
            (r["weather"], r["seed"], r["policy"]): r
            for r in read_csv(DATA / "infrastructure/refit/trials.csv")
            if r["slot_min"] == "4"
            and r["weather"] in ("rainy", "signal")
            and r["policy"] in ("flat", "planned", "local")
        }
        base = [r for r in rows if r["case"] == "initial"]
        self.assertEqual(len(base), 54)
        for r in rows:
            source = published[r["weather"], r["seed"], r["policy"]]
            for k in ("paid", "queue", "empty", "far", "isolated"):
                self.assertEqual(int(r[k]), int(source[k]))
            self.assertEqual(int(r["final_paid"]) + int(r["final_remaining"]), 15240)
            self.assertEqual(int(r["paid"]) + int(r["extra"]), int(r["final_paid"]))
            self.assertEqual(
                sum(
                    int(r[k])
                    for k in (
                        "final_paid",
                        "far",
                        "isolated",
                        "not_offered",
                        "refused",
                        "sender_out",
                        "no_destination",
                        "offline",
                        "receiver_out",
                        "no_stock",
                        "no_slot",
                    )
                ),
                15661,
            )
        ordinary = self.rows(
            "payments", weather="rainy", policy="local", case="redirect"
        )
        self.assertEqual(
            (
                min(int(r["extra"]) for r in ordinary),
                max(int(r["extra"]) for r in ordinary),
            ),
            (775, 828),
        )
        for case, paid in (("initial", 8368), ("redirect", 9182), ("delay", 8963)):
            (row,) = self.rows(
                "payments", weather="rainy", policy="local", seed=2026, case=case
            )
            self.assertEqual(int(row["final_paid"]), paid)
        transfers = self.rows("referrals", weather="rainy")
        self.assertEqual(sum(int(r["reserved"]) for r in transfers), 814)
        self.assertTrue(
            all(
                int(r["walk_min"]) <= 10 and int(r["last_finish"]) <= 660
                for r in transfers
            )
        )
        local = {r["site_id"]: r for r in self.rows("tills", run="rainy-local")}
        delivered = Counter()
        for r in transfers:
            self.assertEqual(
                local[r["source"]]["place_id"], local[r["destination"]]["place_id"]
            )
            delivered[r["destination"]] += int(r["reserved"])
        self.assertTrue(
            all(n <= int(local[s]["remaining"]) for s, n in delivered.items())
        )

    def test_joint_shock(self):
        exposures = self.summary["payment"]["sampling"]
        self.assertEqual(
            (exposures["different_sites"], exposures["uncertain_places"]), (45, 94)
        )
        groups = self.rows("signal_places", assessment="uncertain")
        self.assertEqual(
            (
                len(groups),
                sum(int(r["residents"]) for r in groups),
                sum(int(r["paid"]) for r in groups),
            ),
            (94, 174504, 732),
        )
        for metres in (50, 100):
            for weather, paid in (("rainy", 8368), ("signal", 7197)):
                rows = self.rows("outages", sampling_m=metres, weather=weather)
                self.assertEqual(len(rows), 24)
                self.assertEqual(sum(int(r["lost_initial"]) for r in rows), paid)
                for r in rows:
                    self.assertLessEqual(int(r["largest_till"]), int(r["lost_initial"]))
                    self.assertEqual(
                        int(r["lost_final"]) + int(r["paid_after"]),
                        int(r["paid_before"]),
                    )
                    self.assertLessEqual(
                        int(r["lost_final"]), int(r["blocked_attempts"])
                    )

    def test_all_clinic_attempts(self):
        rows = self.rows("clinic")
        self.assertEqual(len(rows), 50)
        for r in rows:
            self.assertEqual(int(r["failure"]) + int(r["affordable"]), 415)
            self.assertEqual(int(r["incomplete"]) + int(r["gap"]), int(r["failure"]))
        for weather, missing, gaps in (("dry", 27, 8), ("rain", 64, 4)):
            (base,) = self.rows("clinic", weather=weather, cash=600, support="none")
            self.assertEqual(
                (int(base["incomplete"]), int(base["gap"])), (missing, gaps)
            )
            (waiver,) = self.rows("clinic", weather=weather, cash=600, support="waiver")
            self.assertEqual(int(waiver["failure"]), missing)

    def test_rotations(self):
        years = self.rows("dry_years")
        self.assertEqual(
            [int(r["year"]) for r in years if int(r["places"]) == 415],
            [1986, 1992, 2009, 2010, 2013],
        )
        self.assertEqual(sum(int(r["places"]) == 0 for r in years), 30)
        flags = self.rows("dry_flags")
        self.assertEqual(
            Counter(r["place_id"] for r in flags),
            {r["place_id"]: 9 for r in read_csv(DATA / "reference/climate/places.csv")},
        )
        climate = self.summary["climate"]
        self.assertAlmostEqual(climate["first_component"], 0.961, places=4)
        self.assertAlmostEqual(climate["median_correlation"], 0.968, places=3)
        for mode in ("district", "province", "half_aligned"):
            draws = self.rows("rotations", mode=mode)
            self.assertEqual(len(draws), 1000)
            self.assertTrue(all(int(r["resident_years"]) == 9 * 1318200 for r in draws))
            self.assertTrue(all(int(r["place_years"]) == 9 * 415 for r in draws))
            if mode == "district":
                self.assertEqual(climate["rotations"][mode]["peak_median"], 731400)
            # Reconstruct each draw from its offsets and the original annual flags, independently of NumPy grouping.
            area = "province_code" if mode == "province" else "district_code"
            group = {
                r["place_id"]: r[area]
                for r in read_csv(DATA / "reference/climate/places.csv")
            }
            order = climate["rotations"][mode]["group_order"]
            for draw in draws[::137]:
                shifts = dict(
                    zip(order, map(int, draw["offsets"].split()), strict=True)
                )
                if mode == "half_aligned":
                    self.assertGreaterEqual(sum(v == 0 for v in shifts.values()), 6)
                annual = Counter()
                for r in flags:
                    annual[
                        (int(r["year"]) - 1981 + shifts[group[r["place_id"]]]) % 44
                    ] += int(r["residents"])
                self.assertEqual(max(annual.values()), int(draw["peak"]))
                self.assertEqual(
                    sum(v > 659100 for v in annual.values()),
                    int(draw["years_over_half"]),
                )

    def test_guards(self):
        with self.assertRaises(FileExistsError):
            stress.build(DATA, self.folder)
        with self.assertRaisesRegex(ValueError, "unsealed"):
            stress.build(DATA, DATA / "reference" / "nested")
        with self.assertRaisesRegex(ValueError, "Unexpected parent edition"):
            other = self.folder / "other"
            (other / "reference").mkdir(parents=True)
            (other / "reference/SHA256SUMS").write_text("wrong")
            stress.build(other, other)
        self.assertFalse((other / "stress").exists())


if __name__ == "__main__":
    unittest.main()
