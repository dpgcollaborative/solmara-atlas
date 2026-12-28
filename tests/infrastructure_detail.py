"""Registered doors and the two sides of Marindi's hall must remain distinct."""

import csv
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import infrastructure_detail as local


class Tiles(unittest.TestCase):
    def test_rounding(self):
        self.assertEqual(local.address(301920.012, 8857200.94), (3019200, -88572009))
        self.assertEqual(local.xy_tile(3901, -123), (1, -1))


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(
            (OUT / "Infrastructure.html")
            .read_text()
            .split('<script type="application/json" id="atlas">')[1]
            .split("</script>")[0]
        )
        with (OUT / "sites.csv").open(encoding="utf-8", newline="") as file:
            cls.sites = {r["site_id"]: r for r in csv.DictReader(file)}

    def test_only_known_or_candidate_positions(self):
        points = self.d["detail"]["points"]
        self.assertEqual(
            set(points), {k for k, s in self.sites.items() if s["door_id"]}
        )
        self.assertEqual(len(points), 1206)
        self.assertNotEqual(points["MK-001"][:2], points["AT-002"][:2])
        self.assertGreater(points["AT-002"][0], points["MK-001"][0])
        self.assertGreater(points["MK-001"][1], points["AT-002"][1])
        self.assertEqual(points["MK-001"][2], points["AT-002"][2])
        for k, p in points.items():
            key = ",".join(map(str, local.xy_tile(*p[:2])))
            self.assertIn(key, self.d["detail"]["tiles"])
            self.assertIn("M", p[2])
            self.assertIn("Z", p[2])
            if self.sites[k]["host_site_id"]:
                self.assertEqual(p, points[self.sites[k]["host_site_id"]])

    def test_market_layers(self):
        pt = self.d["detail"]["points"]["MK-001"]
        i, j = local.xy_tile(*pt[:2])
        rows = [
            self.d["detail"]["tiles"].get(f"{a},{b}", {})
            for a in range(i - 2, i + 3)
            for b in range(j - 2, j + 3)
        ]
        # The centreline is 225 m south of the hall door, in the second tile.
        water = self.d["detail"]["tiles"][f"{i},{j + 2}"]["water"]
        _, north = map(int, water.split()[0][1:].split(","))
        self.assertTrue(2150 < ((j + 2) * 2000 + north) - pt[1] < 2400)
        for layer in ("buildings", "lanes", "roads", "water"):
            self.assertTrue(any("M" in row.get(layer, "") for row in rows), layer)


if __name__ == "__main__":
    OUT = Path(sys.argv.pop(1))
    unittest.main()
