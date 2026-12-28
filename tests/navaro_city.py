"""Rebuild the design from the reviewed Atlas inputs, then audit every lot."""

import gzip
import json
from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import navaro_plan as plan
import navaro_streets as streets
import navaro_rows as rows
import navaro_layout as layout
from navaro_comparison import survey


class TestCity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.city = plan.City(source)
        cls.links = streets.avenues(cls.city, plan.CENTRE)
        cls.p = rows.rebuild(cls.city, cls.links)
        cls.additional = streets.passages(cls.city, cls.p)
        cls.rings = [
            np.round(layout.reorient(r, a, f, b, g), 2)
            for r, a, f, b, g in zip(
                cls.city.rings, cls.city.gates, cls.city.face, cls.p.gates, cls.p.face
            )
        ]

    def test_survey_keeps_all_households_and_structures(self):
        c, p = self.city, self.p
        self.assertEqual(len(c.blocks), 36484)
        self.assertEqual(len(c.raw["buildings"]), 36786)
        self.assertEqual(sum(r["residents"] for r in c.raw["doors"]), 247200)
        self.assertEqual(sum(r["households"] for r in c.raw["doors"]), 68667)
        self.assertEqual(sum(c.locked), 907)
        self.assertFalse(any(c.locked & p.moved))
        self.assertTrue(all(s.is_valid(p.lots)))
        np.testing.assert_allclose(np.linalg.norm(p.face, axis=1), 1, atol=1e-6)
        houses = np.array([s.Polygon(h) for h in self.rings])
        self.assertTrue(all(s.is_valid(houses)))
        self.assertTrue(all(s.covers(s.buffer(p.lots, 0.03), houses)))
        np.testing.assert_allclose(s.area(c.lots), s.area(p.lots), rtol=0.003, atol=0.2)
        np.testing.assert_allclose(
            s.area([s.Polygon(h) for h in c.rings]),
            s.area(houses),
            rtol=0.003,
            atol=0.2,
        )
        self.assertLess(float(np.max(np.linalg.norm(c.gates - p.gates, axis=1))), 89)

    def test_no_new_overlap_or_severed_registered_route(self):
        c, p = self.city, self.p
        hits = s.STRtree(p.lots).query(p.lots, predicate="intersects")
        self.assertTrue(all(hits[0] == hits[1]))
        self.assertTrue(all(rows.clear(s.STRtree(c.exclusions), p.lots[p.moved], 0.15)))
        self.assertTrue(all(s.contains(c.land, p.lots[p.moved])))
        self.assertTrue(all(rows.clear(s.STRtree(self.links), p.lots, 2.65)))
        self.assertTrue(all(rows.clear(p.network, p.lots[p.moved], 2.65)))

    def test_important_places_have_clear_street_fronts_or_paths(self):
        c, p = self.city, self.p
        # The bus station and bank have G2 approach roads outside the A4
        # address lane list. Keep the published approaches, including the
        # end of the recorded walk, instead of drawing duplicate streets.
        roads = s.STRtree([*p.lanes, *[s.LineString(r) for r in c.context["regional"]]])
        gates = s.points(c.gates[c.kind == "office"])
        self.assertTrue(
            np.all(s.distance(gates, roads.geometries[roads.nearest(gates)]) < 14)
        )
        self.assertGreater(len(self.links), 30)
        self.assertFalse(any(c.locked & p.moved))
        self.assertLess(
            s.distance(
                s.Point(p.gates[2048]),
                p.lanes[p.network.nearest(s.Point(p.gates[2048]))],
            ),
            55,
        )
        self.assertTrue(all(s.is_simple(self.links)))
        self.assertTrue(all(s.contains(c.land, self.links)))
        self.assertGreater(len(self.additional), 0)
        self.assertTrue(
            all(rows.clear(s.STRtree([*p.lots, *c.exclusions]), self.additional, 1.04))
        )

    def test_delivery_matches_the_checked_geometry_for_every_entrance(self):
        c, p = self.city, self.p
        design = plan.export(c, p, self.links, self.additional)
        self.assertEqual(design["source"], c.key)
        self.assertEqual(set(design["characters"]), set("01234"))
        self.assertEqual(len(design["characters"]), len(c.gates))
        self.assertEqual(len(design["moves"]), int(sum(p.moved)))
        self.assertEqual(len(design["newStreets"]), len(self.links))
        self.assertEqual(len(design["passages"]), len(self.additional))
        self.assertEqual(len(design["paths"]), len(c.gates))
        self.assertGreater(len(design["trees"]), 25000)
        self.assertGreater(len(design["lawns"]), 200)
        self.assertGreater(len(design["gardens"]), 900)
        packaged = (
            Path(__file__).resolve().parents[1] / "maps/explore/navaro-plan.json.gz"
        )
        self.assertEqual(
            design == json.loads(gzip.decompress(packaged.read_bytes())),
            True,
            "Rebuild the packaged plan",
        )
        self.assertGreaterEqual(len(design["courtLinks"]), 3 * len(design["courts"]))
        for tag in ["before", "after"]:
            self.assertTrue(0 < design["stats"][tag]["aligned"] <= 100)
        legs = []
        indices = []
        origin = np.asarray(c.context["origin"])
        self.assertGreater(len(design["courts"]), 20)
        paving = np.asarray(
            [
                s.Polygon(origin + np.asarray(row).reshape(-1, 2) / 100)
                for row in design["courts"]
            ]
        )
        self.assertTrue(
            all(rows.clear(s.STRtree([*p.lots, *c.exclusions]), paving, 0.12))
        )
        trees = np.asarray(design["trees"]) / 100
        garden_areas = [
            s.Polygon(origin + np.asarray(ring).reshape(-1, 2) / 100)
            for _, ring in design["gardens"]
        ]
        self.assertTrue(all(s.is_valid(garden_areas)))
        routes = [
            s.LineString(origin + np.asarray(row).reshape(-1, 2) / 100)
            for row in design["courtLinks"]
        ]
        self.assertTrue(all(s.is_simple(routes)))
        self.assertTrue(all(s.is_valid(routes)))
        self.assertTrue(all(s.length(routes) < 22))
        self.assertTrue(all(s.length(routes) > 0.1))
        self.assertEqual(
            len(
                s.STRtree([*p.lots, *c.exclusions]).query(
                    [*garden_areas, *routes], predicate="intersects"
                )[0]
            ),
            0,
        )
        self.assertTrue(
            all(
                np.bincount(
                    s.STRtree(routes).query(paving, predicate="intersects")[0],
                    minlength=len(paving),
                )
                >= 3
            )
        )
        bases = s.points(trees[:, :2] + origin)
        walkways = s.STRtree(self.additional)
        self.assertFalse(
            len(
                walkways.query(bases, predicate="dwithin", distance=trees[:, 2] + 0.3)[
                    0
                ]
            )
        )
        for i, path in enumerate(design["paths"]):
            if not len(path):
                self.assertLess(
                    float(
                        s.distance(
                            s.Point(p.gates[i]),
                            p.lanes[p.network.nearest(s.Point(p.gates[i]))],
                        )
                    ),
                    0.01,
                )
                continue
            indices.append(i)
            legs.append(
                s.LineString(
                    np.vstack(
                        [p.gates[i], np.asarray(path).reshape(-1, 2) / 10000 + origin]
                    )
                )
            )
        self.assertTrue(all(s.is_valid(legs)))
        a, b = s.STRtree([*p.lots, *c.barriers]).query(legs, predicate="intersects")
        self.assertTrue(all(np.asarray(indices)[a] == b))
        roads = s.STRtree(
            [
                *p.lanes,
                *self.additional,
                *[s.LineString(r) for r in c.context["regional"]],
            ]
        )
        at = s.get_point(legs, -1)
        self.assertTrue(all(s.distance(at, roads.geometries[roads.nearest(at)]) < 0.01))
        self.assertEqual(design["stats"]["gates"], len(c.gates))

    def test_more_buildings_actually_follow_the_street(self):
        c, p = self.city, self.p
        baseline = survey(plan.CENTRE, c.lanes, c.rings)
        test = survey(plan.CENTRE, p.lanes, self.rings)
        self.assertGreater(test["aligned"], 80)
        self.assertGreater(test["near"], baseline["near"] * 1.15)
        self.assertGreater(
            np.count_nonzero(layout.frontage(p.gates, p.face, p.lanes)), 24000
        )


if __name__ == "__main__":
    source = sys.argv.pop(1)
    unittest.main()
