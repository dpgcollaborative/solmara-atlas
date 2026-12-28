"""G2 road chains, transfer nodes and service patterns."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import regional_access_build as r  # noqa: E402


class Patterns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = r.read()
        cls.net = cls.data["network"]
        cls.table = r.timetable(cls.data)

    def test_connections(self):
        self.assertEqual(len(self.net["places"]), 415)
        self.assertEqual(len(self.table["lines"]), 12)
        self.assertEqual(len({line["id"] for line in self.table["lines"]}), 12)
        served = set()
        for line in self.table["lines"]:
            nodes = line["nodes"]
            self.assertEqual(len(nodes), len(set(nodes)), line["id"])
            self.assertEqual(len(nodes), len(line["edges"]) + 1)
            self.assertEqual(line["calls"][0], 0)
            self.assertEqual(line["calls"][-1], len(nodes) - 1)
            served.update(nodes[i] for i in line["calls"])
            for a, b, num in zip(nodes, nodes[1:], line["edges"]):
                e = self.net["edges"][abs(num) - 1]
                self.assertEqual(
                    (e["a"], e["b"]) if num > 0 else (e["b"], e["a"]), (a, b)
                )
                self.assertTrue(e["vehicle"][0] or e["ferry"])
            for t in line["times"]:
                self.assertEqual(t, sorted(set(t)))
                self.assertTrue(all(0 <= v < 1440 for v in t))
        self.assertIn("NN-800557200000_-104621600000", served)
        self.assertIn(self.net["places"]["ST-0516"], served)

    def test_ports(self):
        for line in self.table["lines"]:
            if line["mode"] == "ferry":
                self.assertEqual(len(line["edges"]), 1)
                self.assertEqual(
                    line["id"], self.net["edges"][abs(line["edges"][0]) - 1]["ferry"]
                )
                self.assertIn("jetty", self.table["labels"][line["nodes"][0]])

    def test_weather(self):
        self.assertTrue(
            any(
                any(
                    not self.net["edges"][abs(i) - 1]["vehicle"][1]
                    for i in line["edges"]
                )
                for line in self.table["lines"]
                if line["mode"] == "bus"
            )
        )


if __name__ == "__main__":
    unittest.main()
