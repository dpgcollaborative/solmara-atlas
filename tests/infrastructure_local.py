"""Private access, ties and national I1 local cash alternatives."""

from collections import Counter
import csv
import gzip
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_local as local  # noqa: E402

OUT = ROOT / "data/infrastructure"


class Legs(unittest.TestCase):
    def test_ordinary_and_reversed_private_edges_never_become_shared(self):
        edges = [
            (0, 1, 2, "D-a"),
            (1, 2, 3, "D-a"),
            (2, 3, 4, "lane"),
            (3, 4, 1, "ENTRY:D-b"),
            (2, 3, 5, "alternate"),
            (6, 7, 5, "D-c"),
        ]
        graph, ends = local.network({"D-a": 0, "D-b": 4, "D-c": 6}, edges)
        self.assertNotIn(0, graph)
        self.assertNotIn(1, graph)
        self.assertNotIn(4, graph)
        self.assertEqual(
            list(local.matches(graph, ends, ["D-a", "D-b", "D-c"], [("MM-2", "D-b")])),
            [("D-a", "MM-2", 10), ("D-b", "MM-2", 0)],
        )

    def test_site_id_breaks_exact_ties_even_if_one_has_a_longer_gate(self):
        graph, ends = local.network(
            {"D-a": 1, "D-b": 3, "D-c": 5},
            [
                (1, 2, 1, "D-a"),
                (3, 4, 1, "D-b"),
                (5, 6, 4, "D-c"),
                (2, 4, 5, None),
                (2, 6, 2, None),
            ],
        )
        answer = list(local.matches(graph, ends, ["D-a"], [("Z", "D-b"), ("A", "D-c")]))
        self.assertEqual(answer, [("D-a", "A", 7)])

    def test_third_party_gate_never_a_shortcut(self):
        graph, ends = local.network(
            {"D-a": 1, "D-b": 3, "D-c": 5},
            [
                (1, 2, 1, "D-a"),
                (3, 4, 1, "D-b"),
                (5, 6, 2, "D-c"),
                (6, 7, 4, "D-c"),
                (2, 6, 1, None),
                (7, 4, 1, None),
                (2, 4, 20, None),
            ],
        )
        self.assertEqual(
            list(local.matches(graph, ends, ["D-a"], [("A", "D-b")])),
            [("D-a", "A", 22)],
        )

    def test_unknown_door_and_bad_length_fail(self):
        for link in [(1, 2, 1, "D-missing"), (1, 2, -4, "D-a")]:
            with self.assertRaises(ValueError):
                local.network({"D-a": 1}, [link])


class Release(unittest.TestCase):
    def test_inputs_and_replay(self):
        summary = json.loads((OUT / "local/summary.json").read_text())
        self.assertEqual(summary["mobility_manifest_sha256"], local.M2)
        self.assertEqual(summary["reference_manifest_sha256"], local.ph.G2)
        self.assertEqual(summary["sites_sha256"], local.digest(OUT / "sites.csv"))
        self.assertEqual(
            summary["destinations"], {"cash": 1141, "wallet": 635, "signal_loss": 574}
        )
        with self.assertRaises(FileExistsError):
            local.build(ROOT / "data/reference", ROOT / "data/population", OUT)

    def test_all_matches_are_unique_local_and_coherent(self):
        with (OUT / "sites.csv").open() as inp:
            sites = {
                s["site_id"]: s for s in csv.DictReader(inp) if s["cash_out"] == "1"
            }
        with (ROOT / "data/mobility-national/doors.csv").open() as inp:
            homes = {
                r["door_id"]: r["place_id"]
                for r in csv.DictReader(inp)
                if int(r["residents"])
            }
        self.assertEqual(len(homes), 251817)
        counts = Counter()
        best = {}
        previous = ("", "")
        with gzip.open(OUT / "local/nearest.csv.gz", "rt") as inp:
            reader = csv.DictReader(inp)
            self.assertEqual(
                reader.fieldnames, ["service", "door_id", "site_id", "metres"]
            )
            for r in reader:
                k, d = r["service"], r["door_id"]
                self.assertGreater((k, d), previous)
                previous = (k, d)
                s = sites[r["site_id"]]
                self.assertEqual(homes[d], s["place_id"])
                if k != "cash":
                    self.assertEqual(s["service"], "moneyAgents")
                if k == "signal_loss":
                    self.assertEqual(s["outdoor"], "stronger")
                length = float(r["metres"])
                self.assertTrue(math.isfinite(length) and length >= 0)
                self.assertEqual(length == 0, s["door_id"] == d)
                best[k, d] = length
                counts[k] += 1
        for (service, d), n in best.items():
            if service != "cash":
                self.assertLessEqual(best["cash", d], n)
            if service == "signal_loss":
                self.assertLessEqual(best["wallet", d], n)
        self.assertEqual(set(counts), {"cash", "wallet", "signal_loss"})
        for k in counts:
            covered = {
                s["place_id"]
                for s in sites.values()
                if (k == "cash" or s["service"] == "moneyAgents")
                and (k != "signal_loss" or s["outdoor"] == "stronger")
            }
            self.assertEqual(counts[k], sum(p in covered for p in homes.values()))
        self.assertAlmostEqual(best["wallet", "D-0516-10022"], 146.54446)
        self.assertEqual(
            json.loads((OUT / "local/summary.json").read_text())["matches"],
            dict(counts),
        )


if __name__ == "__main__":
    if (
        len(sys.argv) > 1
        and not sys.argv[1].startswith("-")
        and Path(sys.argv[1]).is_dir()
    ):
        OUT = Path(sys.argv.pop(1))
    unittest.main()
