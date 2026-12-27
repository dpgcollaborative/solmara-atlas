"""National link assembly and exposure regressions."""

from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mobility_n_graph as m
from mobility_route import Network


class National(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = m.Inputs()

    @classmethod
    def tearDownClass(cls):
        cls.src.close()

    def test_population(self):
        rows = list(self.src.places.values())
        self.assertEqual(len(rows), 415)
        self.assertEqual(sum(r["residents"] for r in rows), 1318200)
        self.assertEqual(sum(r["terraces"] for r in rows), 26)
        self.assertEqual(len(self.src.walks), 252263)

    def test_unlaned(self):
        graph = m.local(self.src, "LC-030308-03")
        self.assertEqual(len(graph.doors), 4)
        self.assertLess(np.linalg.norm(graph.xy[graph.stop] - graph.centre), 0.04)
        self.assertEqual(len(set(graph.groups[graph.gates])), 1)

    def test_stepped(self):
        m.local(self.src, "LC-040303-01")
        r = self.src.sites["D-040303-01-04743"]
        flight = m.flight_shape(r)
        self.assertEqual(flight[-1], 0.9)
        self.assertAlmostEqual(24 * flight[0] + 1.9, r["run_m"], places=4)

    def test_return_via_regional_network(self):
        for key in ["LC-030101-05", "LC-030203-03", "LC-040103-05", "LC-040204-04"]:
            g = m.local(self.src, key)
            self.assertTrue(np.all(g.groups[g.gates] == g.groups[g.stop]))

    def test_bridge_uncertainty(self):
        d = m.original(m.MARINDI)
        self.assertEqual(len(d["bridge_checks"]), 18)
        for door in d["bridge_checks"]:
            self.assertTrue(any(e[3] == door and e[6] is None for e in d["edges"]))
        self.assertIn("D-0516-10584", {r[1] for r in d["doors"]})
        self.assertEqual(len(d["targets"]), 2)
        self.assertGreater(Network(d).size, 10000)

    def test_candidate(self):
        self.assertIsNone(m.step_design(1.0, 1.0))
        self.assertIsNone(m.step_design(7, 0.15))
        steps, tread, level = m.step_design(4, 0.80)
        self.assertGreaterEqual(tread, 0.28)
        self.assertAlmostEqual(steps * tread + 2 * level, 4)
        self.assertGreaterEqual(level, 0.5)
        self.assertLessEqual(0.8 / steps, 0.17)

    def test_causeway(self):
        d, _ = m.construct(self.src, Path(OUTPUT), "ST-0511")
        deck = [e for e in d["edges"] if e[2] == "causeway" and e[5] is None]
        self.assertGreater(len(deck), 20)
        self.assertTrue(any(r[2] is None for r in d["nodes"]))

    def test_raised(self):
        self.assertIsNone(m.raised_shape(0.75, 0.8))
        count, tread, level = m.raised_shape(0.75, 3)
        self.assertEqual(count, 5)
        self.assertAlmostEqual(tread * count + level * 2, 3)

    def test_pilot_entries(self):
        d = m.original("ST-0904")
        m.entries(self.src, d)
        self.assertIn("D-0904-100808", d["entry_unknown"])
        self.assertTrue(any(f[2].startswith("ENTRY:") for f in d["flights"]))

    def test_shared_corridor(self):
        for key in ["LC-020102-04", "LC-030202-02", "LC-010304-01"]:
            g = m.local(self.src, key)
            from mobility_n_terrain import Terrain

            _, chosen, *_ = m.works(g, m.demand(g), Terrain(Path(OUTPUT), key), {})
            self.assertFalse(m.bypass(g, chosen))
            self.assertLessEqual(np.count_nonzero(g.pairs[list(chosen)] == g.stop), 1)

    def test_bridge_width(self):
        d = m.original(m.MARINDI)
        m.bridge_widths(d)
        self.assertEqual(len(d["bridge_links"]), 2)
        self.assertTrue(all(d["edges"][i][6] is None for i in d["bridge_links"]))

    def test_terrain_setting(self):
        for key in ("LC-010202-06", "LC-040303-01", "ST-0012"):
            d, buildings = m.construct(self.src, Path(OUTPUT), key)
            self.assertEqual(len(d["targets"]), 2)
            self.assertNotEqual(d["targets"][0][0], d["targets"][1][0])
            self.assertTrue(any(e[-1] == 2 for e in d["edges"]))
            self.assertTrue(len(buildings))
            network = Network(d)
            target = [t[0] for t in d["targets"]]
            trees = network.solve(target, "walk", "dry", False)
            self.assertTrue(all(t.status[tgt] == 0 for t, tgt in zip(trees, target)))
            if key == "LC-040303-01":
                self.assertIn(24, [f[3] for f in d["flights"]])
                self.assertIn(0.9, [f[8] for f in d["flights"] if len(f) == 9])


if __name__ == "__main__":
    OUTPUT = sys.argv.pop(1)
    unittest.main()
