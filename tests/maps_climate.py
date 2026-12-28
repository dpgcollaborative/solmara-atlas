"""Check the four offline Maps climate layers without research data or a browser."""

import base64
import gzip
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(topic):
    wrapper = (ROOT / "maps/climate" / f"{topic}.js").read_text()
    key, data, version = json.loads(
        "[" + wrapper.removeprefix("solmaraTile(").removesuffix(");\n") + "]"
    )
    if (key, version) != (f"climate-{topic}", "climate-v1"):
        raise ValueError(f"Incorrect Maps tile header for {topic}")
    return json.loads(gzip.decompress(base64.b64decode(data, validate=True)))


class Climate(unittest.TestCase):
    def layer(self, topic):
        data = read(topic)
        self.assertEqual(data["edition"], "2026.8-C3")
        expected = {
            p.stem
            for p in (ROOT / "maps/tiles").glob("*.js")
            if p.stem.startswith(("ST-", "LC-"))
        }
        self.assertEqual(len(expected), 415)
        self.assertEqual(set(data["places"]), expected)
        return data

    def test_calendar(self):
        data = self.layer("history")
        for record in [*data["places"].values(), data["national"]]:
            for key, normal in (("temp", "normalTemp"), ("rain", "normalRain")):
                self.assertEqual(len(record[key]), 44 * 12)
                self.assertEqual(len(record[normal]), 12)
                for month, value in enumerate(record[normal]):
                    values = record[key][120 + month : 480 : 12]
                    self.assertAlmostEqual(sum(values) / 30, value, delta=0.001)
        self.assertEqual(data["places"]["LC-010101-01"]["rain"][0], 100.867)
        self.assertEqual(data["places"]["ST-0911"]["temp"][-1], 28.411)
        self.assertEqual(data["national"]["rain"][-1], 197.5411)

    def test_projection(self):
        data = self.layer("projection")
        cases = {f"ssp{p}_{y}" for p in (126, 245, 370, 585) for y in (2040, 2080)}
        for record in [*data["places"].values(), data["national"]]:
            self.assertEqual(set(record), cases | {"baseline"})
            for scenario in record.values():
                for key in ("rain", "dry", "wet", "temp"):
                    self.assertLessEqual(scenario[key + "_p10"], scenario[key])
                    self.assertLessEqual(scenario[key], scenario[key + "_p90"])
        self.assertEqual(data["places"]["LC-010101-01"]["baseline"]["dry"], 191.612)
        self.assertEqual(data["national"]["baseline"]["rain"], 2053.332)
        self.assertEqual(data["national"]["ssp585_2080"]["temp"], 26.059)
        self.assertEqual(data["national"]["ssp245_2040"]["dry_p90"], 345.508)

    def test_baseline_matches_replay(self):
        history, projection = read("history"), read("projection")
        pairs = [(history["national"], projection["national"])]
        pairs.extend((r, projection["places"][p]) for p, r in history["places"].items())
        days = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
        for record, cases in pairs:
            # 1995–2014 monthly replay is rounded before export.
            rain = record["rain"][14 * 12 : 34 * 12]
            temp = record["temp"][14 * 12 : 34 * 12]
            baseline = cases["baseline"]
            dry = sum(v for i, v in enumerate(rain) if 4 <= i % 12 <= 9)
            degrees = sum(v * days[i % 12] for i, v in enumerate(temp))
            self.assertAlmostEqual(baseline["rain"], sum(rain) / 20, delta=0.001)
            self.assertAlmostEqual(baseline["dry"], dry / 20, delta=0.001)
            self.assertAlmostEqual(baseline["wet"], (sum(rain) - dry) / 20, delta=0.001)
            self.assertAlmostEqual(
                baseline["temp"], degrees / (20 * sum(days)), delta=0.001
            )

    def grid(self, data):
        grid = data["grid"]
        self.assertEqual(
            [grid[k] for k in ("x", "y", "width", "height", "step")],
            [280000, 8910000, 1320, 1200, 100],
        )
        self.assertEqual(len(grid["data"]), grid["width"] * grid["height"])
        return grid["data"]

    def test_ocean_connected_buildings(self):
        data = self.layer("coast")
        self.assertEqual(data["levels"], [25, 50, 100, 200, 300])
        self.assertEqual(
            data["national"]["residents"], [2330, 5990, 32943, 165587, 233063]
        )
        self.assertEqual(data["national"]["services"], [0, 0, 2, 14, 20])
        for key in ("residents", "households", "services"):
            rows = [r[key] for r in data["places"].values()]
            self.assertTrue(all(sorted(row) == row and len(row) == 5 for row in rows))
            self.assertEqual([sum(col) for col in zip(*rows)], data["national"][key])
        grid = self.grid(data)
        self.assertEqual(set(grid), set(range(6)))
        # Reprojection to the Maps chart changes the sampled cell counts slightly.
        for level, count in enumerate([626, 1899, 6634, 20127, 29402], start=1):
            self.assertAlmostEqual(
                sum(0 < v <= level for v in grid), count, delta=count * 0.02
            )

    def test_storm(self):
        data = self.layer("storm")
        self.assertEqual(data["levels"], [0, 7, 14, 28])
        self.assertEqual(data["national"]["rain"], [130, 139.1, 148.2, 166.4])
        self.assertEqual(data["national"]["combined"][0]["unreachable"], 22598)
        self.assertEqual(data["national"]["expanded"][-1]["newly"], 388059)
        crossings = {c["id"] for c in data["crossings"]}
        self.assertEqual(len(crossings), 171)
        for c in data["crossings"]:
            self.assertTrue(280000 < c["x"] < 412000 and 8790000 < c["y"] < 8910000)
        for policy in ("expanded", "combined"):
            for row in data["national"][policy]:
                self.assertEqual(len(set(row["paused"]) & crossings), row["crossings"])
                self.assertEqual(set(row["paused"]) - crossings, {"FR-01", "FR-02"})
            for record in data["places"].values():
                self.assertEqual(len(record[policy]), 4)
                for idx, trip in enumerate(record[policy]):
                    self.assertEqual(trip["minutes"] is None, trip["id"] is None)
                    self.assertEqual(
                        trip["newly"],
                        trip["id"] is None and record[policy][0]["id"] is not None,
                    )
                    self.assertTrue(0 <= record["runoff"][idx] <= record["rain"][idx])
        grid = self.grid(data)
        self.assertEqual(min(grid), -1)
        self.assertGreater(max(grid), 100)
        self.assertAlmostEqual(sum(v >= 0 for v in grid), 762649, delta=8000)


if __name__ == "__main__":
    unittest.main()
