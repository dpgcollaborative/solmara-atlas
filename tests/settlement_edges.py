"""Spatial regressions at the two steps west of Navaro, in national metres."""

from pathlib import Path
import json
import sys
import unittest

import numpy as np
import shapely as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import settlement_plan as plan


class Fringe(unittest.TestCase):
    def test_new_blocks_clear_plots_and_join_existing_streets(self):
        from settlement_edges import layout

        edits = json.loads((plan.ROOT / "maps/explore/street-blocks.json").read_text())
        self.assertIn(plan.CAPITAL, edits)
        for key, patch in edits.items():
            d = json.loads(
                plan.unpack(plan.read_tile(plan.ROOT / "maps/tiles", key)[0])
            )
            primary = d["fabric"].get("plan") or d["fabric"]["fronts"]
            edge = d["fabric"]["edge"]
            self.assertEqual(edge["links"][-len(patch["links"]) :], patch["links"], key)
            moves = {r[0]: r for r in primary["moves"] + edge["moves"]}
            lots, gates = layout(d, {"moves": list(moves.values())})
            plots = s.STRtree(lots)
            lines = [s.LineString(plan.metres(row)) for _, row in patch["links"]]
            self.assertTrue(s.is_simple(lines).all(), key)
            self.assertFalse(len(plots.query(lines, "dwithin", distance=3.5)[0]), key)
            # Both ends of every new link must land on another street,
            # including the return end of a short connector.
            base = [s.LineString(plan.metres(r[2])) for r in d["lines"]]
            base.extend(
                s.LineString(plan.metres(r)) for _, r in edge["links"][: -len(lines)]
            )
            streets = s.STRtree(base + lines)
            for j, segment in enumerate(lines, start=len(base)):
                for endpoint in s.get_point(segment, [0, -1]):
                    hits = streets.query(endpoint, "dwithin", distance=0.008)
                    self.assertTrue(any(hits != j), (key, segment))
            # Canopies beside these lanes should never cover an entrance,
            # a new road or an existing house.
            plant = np.asarray(patch["plant"]) / 100
            self.assertGreater(len(plant), 0, key)
            trunks = s.points(plant[:, :2])
            clearance = plant[:, 2]
            self.assertFalse(
                len(plots.query(trunks, "dwithin", distance=clearance)[0]), key
            )
            network = s.STRtree(lines)
            self.assertFalse(
                len(network.query(trunks, "dwithin", distance=clearance + 3)[0]), key
            )
            self.assertTrue(
                set(map(tuple, patch["plant"])) <= set(map(tuple, edge["trees"])), key
            )
            for row in patch["moves"]:
                i = row[0]
                b = d["doors"][i][1]
                self.assertEqual(moves[i], row, key)
                self.assertAlmostEqual(np.linalg.norm(row[3:5]), 1e7, delta=1)
                self.assertLessEqual(
                    np.linalg.norm(gates[i] - np.array(d["doors"][i][2][-2:]) / 100),
                    415,
                )
                self.assertEqual(plots.query(lots[b], "intersects").tolist(), [b], key)
                path = s.LineString(plan.metres(row[1:3] + row[-2:]))
                self.assertFalse(any(plots.query(path, "intersects") != b), key)
                self.assertLess(
                    min(s.distance(s.Point(path.coords[-1]), lines)), 0.008, key
                )

    def test_navaro_transitions_through_occupied_bands(self):
        folder = plan.ROOT / "maps/tiles"
        city = json.loads(plan.unpack(plan.read_tile(folder, plan.CAPITAL)[0]))
        design = city["fabric"]["plan"]
        after = {i: [x, y] for i, x, y, *_ in design["moves"]}
        edge = city["fabric"].get("edge", {})
        moved = {i: [x, y] for i, x, y, *_ in edge.get("moves", [])}
        self.assertFalse(moved.keys() - after.keys())
        after.update(moved)
        gates = (
            np.array([after.get(i, v[2][-2:]) for i, v in enumerate(city["doors"])])
            / 100
            + city["origin"]
        )
        x, y = gates.T
        west = x - 402935 - 0.091 * (y - 8881750)
        facing = west[(y >= 8881750) & (y < 8882450)]
        north = y[(x >= 403050) & (x < 403500)] - 8882550
        for name, dist in [("west", facing), ("north", -north)]:
            out, near, inside, block = np.histogram(dist, [-220, -100, 0, 100, 200])[0]
            self.assertGreaterEqual(out, 5, name)
            self.assertGreater(near, 10, name)
            self.assertLess(out + near, inside + block, name)
        self.assertNotIn(22840, moved)

    def test_outskirts_preserve_neighbouring_approaches(self):
        from settlement_edges import approaches, layout

        folder = plan.ROOT / "maps/tiles"
        for here, other in [
            ("LC-020205-05", "ST-0516"),
            ("LC-040101-01", "ST-0012"),
            ("LC-040101-06", "ST-0012"),
        ]:
            neighbour = json.loads(plan.unpack(plan.read_tile(folder, other)[0]))
            base = neighbour["fabric"]["fronts"]
            paths = approaches(neighbour, base, layout(neighbour, base)[1])
            d = json.loads(plan.unpack(plan.read_tile(folder, here)[0]))
            delta = np.asarray(neighbour["origin"]) - d["origin"]
            protected = s.STRtree(s.transform(paths, lambda xy: xy + delta))
            edge = d["fabric"]["edge"]
            lots, _ = layout(d, edge)
            new = [lots[d["doors"][i][1]] for i, *_ in edge["moves"]]
            new.extend(s.LineString(plan.metres(line)) for _, line in edge["links"])
            new.extend(
                s.LineString(plan.metres(row[1:3] + row[-2:])) for row in edge["moves"]
            )
            self.assertEqual(len(protected.query(new, "intersects")[0]), 0, here)

    def test_building_and_path_come_before_trees_across_town_boundaries(self):
        from settlement_edges import final_planting

        earlier = {"trees": [[0, 0, 350], [700, 0, 180], [1500, 0, 290]]}
        later = s.GeometryCollection(
            [s.box(102, 200, 103, 206), s.LineString([(106, 201), (109, 201)])]
        )
        final_planting({"a": earlier}, {"a": [100, 200]}, [later])
        self.assertEqual(earlier["trees"], [[1500, 0, 290]])

    def test_derived_plots_and_lanes_stay_connected(self):
        folder = plan.ROOT / "maps/tiles"
        seen = 0
        for f in folder.glob("*.js"):
            if not f.stem.startswith(("ST-", "LC-")):
                continue
            d = json.loads(plan.unpack(plan.read_tile(folder, f.stem)[0]))
            if not (edge := d["fabric"].get("edge")):
                continue
            seen += 1
            primary = d["fabric"].get("plan") or d["fabric"]["fronts"]
            moves = {r[0] for r in primary["moves"]}
            self.assertEqual(
                len(set(row[0] for row in edge["moves"])), len(edge["moves"])
            )
            old = [s.LineString(plan.metres(r[2])) for r in d["lines"]]
            extra = [s.LineString(plan.metres(r)) for _, r in edge["links"]]
            supply = s.STRtree(old)
            connected = []
            loops = 0
            for line in extra:
                a, b = s.get_point(line, [0, -1])
                if not len(supply.query(a, "dwithin", distance=0.008)):
                    self.assertLess(s.distance(a, connected).min(), 0.008)
                    self.assertLess(s.distance(b, connected).min(), 0.008)
                    loops += 1
                connected.append(line)
            if f.stem == plan.CAPITAL:
                self.assertGreater(loops, 5)
                self.assertGreater(len(edge["trees"]), len(edge["moves"]))
            streets = s.STRtree([*old, *extra])
            for i, x, y, u, v, a, b in edge["moves"]:
                self.assertIn(i, moves)
                door = d["doors"][i]
                self.assertIsNone(door[3])
                self.assertLessEqual(d["buildings"][door[1]][2], 2)
                stop = s.Point(a / 100, b / 100)
                self.assertLess(
                    stop.distance(streets.geometries[streets.nearest(stop)]), 0.008
                )
        self.assertGreater(seen, 10)


if __name__ == "__main__":
    unittest.main()
