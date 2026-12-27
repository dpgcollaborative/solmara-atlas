"""Direct and routed paths must agree with the sealed service walks."""

import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import infrastructure_routes as ir
import population_households as ph


class Routes(unittest.TestCase):
    def setUp(self):
        class Line:
            edges = {
                "E": dict(
                    from_node="A",
                    to_node="B",
                    ferry_id=None,
                    dry_mixed_min=10.0,
                    rainy_mixed_min=20.0,
                )
            }

            def _graph(self, mode, season, closed):
                edge = self.edges["E"][season + "_mixed_min"]
                return {
                    "A": [("B", "E", (edge, 0.0, 0.0))],
                    "B": [("A", "E", (edge, 0.0, 0.0))],
                }, set()

            def _node(self, stop):
                return {"left": "A", "right": "B"}[stop]

        self.line = Line()
        self.stops = [
            ir.Target("A", "left"),
            ir.Target("Z", "right"),
            ir.Target("D", "", "E", 0.45, 1.0, 2.0),
        ]

    def test_same_edge_and_both_approaches(self):
        for season, scale in [("dry", 1), ("rainy", 2)]:
            times, which = ir.Search(self.line, self.stops, season).at(
                "E", np.array([0.1, 0.45, 0.6, 0.98]), np.array([0.0, 1.0, 0.0, 0.0])
            )
            np.testing.assert_allclose(
                times, [scale, scale + 1, 2.5 * scale, 0.2 * scale]
            )
            self.assertEqual(list(which), [0, 1, 1, 2])

    def test_further_but_faster_and_ties(self):
        more = self.stops + [
            ir.Target("C", "", "E", 0.45, 0.5, 0.5),
            ir.Target("E", "", "E", 0.51, 30.0, 35.0),
            ir.Target("Y", "", "E", 0.8, 0.0, 0.0),
        ]
        search = ir.Search(self.line, list(reversed(more)), "dry")
        self.assertEqual(search.ids, sorted(t.id for t in more))
        fraction = np.random.default_rng(42).random(400)
        t, i = search.at("E", fraction, 0)
        brute = np.array(
            [
                np.abs(fraction - f) * 10 + delay
                for f, delay in [
                    (0, 0),
                    (0.45, 0.5),
                    (0.45, 1),
                    (0.51, 30),
                    (0.8, 0),
                    (1, 0),
                ]
            ]
        )
        np.testing.assert_allclose(t, brute.min(axis=0))
        np.testing.assert_array_equal(i, brute.argmin(axis=0))
        equal = ir.Search(self.line, self.stops[:2], "dry")
        self.assertEqual(equal.at("E", np.array([0.5]), 0)[1][0], 0)

    def test_no_service_and_reject_double_count(self):
        t, i = ir.Search(self.line, [], "dry").at("E", np.array([0.0, 0.9]), 0)
        self.assertTrue(np.all(np.isinf(t)))
        self.assertEqual(i.tolist(), [-1, -1])
        for bad in [
            self.stops * 2,
            [ir.Target("a", "", "E", 1.01)],
            [ir.Target("a", "", "E", 0, -1)],
            [ir.Target("a", "left", "E", 0.5)],
        ]:
            with self.assertRaises(ValueError):
                ir.Search(self.line, bad, "dry")


class National(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = ir.Homes(ph.selected())
        cls.targets = [
            ir.Target(t, t) for t in ("HF-001", "HF-002", "HF-003", "HF-004", "HF-008")
        ]

    def test_all_origins(self):
        self.assertEqual(
            (
                len(self.home.ids),
                sum(self.home.people.tolist()),
                sum(self.home.homes.tolist()),
            ),
            (251817, 1318200, 313233),
        )
        self.assertEqual(len(set(self.home.ids)), 251817)

    def test_same_mixed_entry(self):
        for edge, j in self.home.sections.items():
            first = j.start
            if self.home.walk["dry"][first] > 0:
                break
        t = ir.Target(
            "A",
            "",
            edge,
            self.home.fraction[first],
            self.home.walk["dry"][first],
            0.0,
            self.home.ids[first],
        )
        times, ch = ir.Search(self.home.network, [t], "dry").all(self.home)
        self.assertEqual((times[first], ch[first]), (0, 0))

    def test_every_door_matches_g2(self):
        for season, within in [("dry", 812756), ("rainy", 539177)]:
            for closed in [(), ("FR-02",)]:
                search = ir.Search(self.home.network, self.targets, season, closed)
                duration, chosen = search.all(self.home)
                np.testing.assert_allclose(
                    duration,
                    self.home.control[season, bool(closed)],
                    atol=0.000001,
                    rtol=0.0,
                )
                self.assertTrue(np.array_equal(np.isinf(duration), chosen == -1))
                if not closed:
                    self.assertEqual(
                        int(self.home.people[duration <= 60].sum()), within
                    )


if __name__ == "__main__":
    unittest.main()
