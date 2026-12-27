"""Confirm the map subjects come from the revised table and original recorded geometry."""

import sys
import json
from pathlib import Path
import unittest

FIELD = Path(sys.argv.pop(1))


class Map(unittest.TestCase):
    def test_stops(self):
        for name in (
            "climate/Climate.html",
            "Simulations.html",
            "Access.html",
            "Crossings.html",
            "cartography/Simulations.html",
        ):
            page = (FIELD / name).read_text()
            self.assertIn("River Road", page, name)
            self.assertNotIn("start at place centres", page, name)
            self.assertNotIn("Hospital route from the centre", page, name)
            self.assertNotIn("metres of water head at the centre", page, name)
            self.assertNotIn("Travel starts at the place centre", page, name)

    def test_view(self):
        html = (FIELD / "index.html").read_text()
        payload = json.loads(
            html.split('<script id="data" type="application/json">')[1].split(
                "</script>"
            )[0]
        )
        self.assertEqual(len(payload["terraces"]), 26)
        self.assertEqual(len(payload["landmarks"]), 72)
        self.assertEqual(sum(len(x["directions"]) for x in payload["landmarks"]), 884)
        self.assertEqual(sum(x["steps"] for x in payload["terraces"]), 97)
        for t in payload["terraces"]:
            for x, y in t["pad"][0] + [t["door"], t["gate"]]:
                # Leave room for callouts and a scale bar around the finished ground.
                self.assertLess(abs(x - t["centre"][0]) / t["width"], 0.39)
                self.assertLess(abs(y - t["centre"][1]) / t["width"], 0.23)
            self.assertTrue(t["contours"])
            self.assertEqual(len(t["pad"]), 1)
            self.assertAlmostEqual(t["profile"][-1][1], t["gate_m"], places=3)
            self.assertAlmostEqual(t["profile"][0][1], t["pad_m"], places=3)
            self.assertEqual(
                t["steps"],
                sum(
                    a[0] == b[0] and a[1] != b[1]
                    for a, b in zip(t["profile"], t["profile"][1:])
                ),
            )
        for key in ("market", "district"):
            m = payload[key]
            self.assertEqual(len(m["old"]), 11)
            self.assertEqual(len(m["ring"]), 9)
            self.assertTrue(m["hall"])
        self.assertEqual(len(payload["trips"]), 8)
        self.assertEqual(payload["start"]["id"], "D-0516-10584")
        self.assertAlmostEqual(payload["start"]["offset"], 9.6, delta=0.1)
        for t in payload["trips"]:
            legs = t["directions"]
            self.assertEqual(legs[0]["name"], "School Lane approach")
            self.assertEqual(legs[-1]["mode"], "walk")
            self.assertTrue(
                all(leg["mode"] == "walk" for leg in legs) or t["mode"] == "mixed"
            )
            self.assertAlmostEqual(sum(leg["minutes"] for leg in legs), t["minutes"])
            self.assertAlmostEqual(sum(leg["metres"] for leg in legs), t["metres"])
            self.assertEqual(sum(r["name"] == "Market Street" for r in legs), 1)
        self.assertNotIn("https://", html)


if __name__ == "__main__":
    unittest.main()
