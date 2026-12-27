"""Check the extracted J1 product, including every set of population weights."""

import csv
import gzip
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import service_journey as sj  # noqa: E402


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = sj.load(folder)

    def test_lineage(self):
        self.assertEqual(
            self.data["mobility"],
            sj.m2.digest(ROOT / "data/mobility-national/SHA256SUMS"),
        )
        self.assertEqual(self.data["inventory"], sj.m2.digest(folder / "inventory.csv"))
        self.assertEqual(
            self.data["parent"],
            json.loads((ROOT / "data/atlas.json").read_text())["manifest_sha256"],
        )
        with (folder / "destinations.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1297)
        features = json.loads((folder / "destinations.geojson").read_text())["features"]
        for s, row, feature in zip(self.data["sites"], rows, features, strict=True):
            for k in ("site_id", "door_id", "special_hours", "access", "source"):
                self.assertEqual(row[k], s.get(k, ""))
                self.assertEqual(feature["properties"][k], row[k])
            end = s.get("approach", [s["xy"]])[-1]
            self.assertEqual(
                feature["geometry"]["coordinates"], list(sj.INVERSE.transform(*end))
            )
        self.assertEqual(sum(s["source"] == "authored" for s in self.data["sites"]), 14)

    def test_missing_view_in_manifest(self):
        original = Path.read_text

        def read(p):
            content = original(p)
            if p.name == "SHA256SUMS":
                return "\n".join(
                    x for x in content.splitlines() if not x.endswith("  view.js")
                )
            return content

        with (
            patch.object(Path, "read_text", read),
            self.assertRaisesRegex(ValueError, "Incomplete J1"),
        ):
            sj.load(folder)

    def test_counts(self):
        population = {p["key"]: p["residents"] for p in self.data["places"]}
        self.assertEqual(sum(population.values()), 1318200)
        with (folder / "national.csv").open() as f:
            tab = list(csv.DictReader(f))
        self.assertEqual(len(tab), 1344)
        self.assertEqual(
            json.loads(
                (folder / "reach.js")
                .read_text()
                .strip()
                .removeprefix("const reach=")
                .removesuffix(";")
            ),
            tab,
        )
        with gzip.open(folder / "places.csv.gz", "rt") as f:
            rows = csv.reader(f)
            self.assertEqual(next(rows), ["place_id", *tab[0]])
            for r in tab:
                expected = list(r.values())
                totals = [0] * 7
                for key in sorted(population):
                    row = next(rows)
                    if row[:6] != [key, *expected[:5]]:
                        self.fail(row)
                    vals = list(map(int, row[6:]))
                    if sum(vals[:5]) != population[key] or not (
                        0 <= vals[5] <= vals[6] <= sum(vals[:2])
                    ):
                        self.fail(row)
                    totals = [a + b for a, b in zip(totals, vals, strict=True)]
                self.assertEqual(totals, list(map(int, expected[5:])))
            self.assertIsNone(next(rows, None))

    def test_standalone(self):
        cmd = [
            sys.executable,
            "-B",
            "-W",
            "error",
            str(folder / "simulation/service_journey.py"),
            str(folder),
            "ST-0516",
            "D-0516-10584",
            "MK-001",
            "--profile",
            "chair",
            "--proposal",
            "--geojson",
        ]
        result = subprocess.run(
            cmd, cwd=folder, check=True, capture_output=True, text=True
        )
        self.assertEqual(result.stderr, "")
        trip = json.loads(result.stdout)
        self.assertEqual(trip["geometry"]["type"], "MultiLineString")
        self.assertAlmostEqual(trip["properties"]["seconds"], 746.2165, places=3)
        self.assertEqual(trip["properties"]["status"], "assistance")


if __name__ == "__main__":
    folder = Path(sys.argv.pop(1)).resolve()
    unittest.main()
