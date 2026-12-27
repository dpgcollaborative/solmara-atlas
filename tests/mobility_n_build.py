"""Cross-product checks for regional graph exports."""

import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mobility_n_build as n
import mobility_n_graph as m
from mobility_route import Network


class Exercise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = m.Inputs()

    @classmethod
    def tearDownClass(cls):
        cls.src.close()

    def test_pilot(self):
        d = m.original("ST-0904")
        expected = {k: d[k] for k in ("paired", "counts", "comparison", "example")}
        n.calculate(d, self.src)
        for k in expected:
            self.assertEqual(d[k], expected[k])

    def test_gate(self):
        key = "LC-040303-01"
        d = n.api.load(folder, key)
        i = next(i for i, row in enumerate(d["doors"]) if row[1] == "D-040303-01-04743")
        node = d["doors"][i][0]
        self.assertIn(
            [node, n.gate_nodes(d)[i]],
            [flight[:2] for flight in d["flights"] if flight[3] == 24],
        )
        rows = n.gate_cases((folder, key))
        self.assertEqual(len(rows), 48)
        for r in rows:
            self.assertEqual(sum(r[4:8]), self.src.places[key]["residents"])

    def test_place(self):
        for key in ["LC-030308-03", "LC-040303-01", "LC-030203-03"]:
            d, _ = m.construct(self.src, folder, key)
            n.calculate(d, self.src)
            self.assertEqual(len(d["counts"]), 96)
            self.assertEqual(len(d["paired"]), 48)
            self.assertEqual(len(d["contact"]), len(d["doors"]))
            self.assertIn(d["example"], d["contact"])
            for c in d["counts"].values():
                self.assertEqual(sum(c), self.src.places[key]["residents"])
            for diff in d["paired"].values():
                self.assertEqual(sum(diff[3:]), 0)
            doors = np.array([r[0] for r in d["doors"]])
            for i, tree in enumerate(
                Network(d).solve([t[0] for t in d["targets"]], "chair", "dry", False)
            ):
                counts = np.bincount(
                    tree.status[doors], weights=[r[3] for r in d["doors"]], minlength=4
                )
                self.assertEqual(counts.tolist(), d["counts"][f"{i}/chair/dry/0"])


if __name__ == "__main__":
    folder = Path(sys.argv.pop(1))
    unittest.main()
