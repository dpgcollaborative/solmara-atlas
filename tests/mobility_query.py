"""Directional CLI and source joins. Pass an M1 folder for pilot checks."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mobility_build as build  # noqa: E402
import mobility_query as query  # noqa: E402
from mobility_terrain import PROJECT  # noqa: E402

FOLDER = (
    Path(sys.argv.pop(1)).resolve()
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
    else ROOT / "data/mobility"
)


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = query.read_rules(FOLDER)
        cls.orvan = build.load(FOLDER, "ST-0904")

    def test_detour_and_assistance(self):
        data = self.orvan
        for phase in (0, 1):
            trip = query.route(data, self.rules, data["example"], proposal=bool(phase))
            tier, seconds = data["comparison"][phase]
            self.assertEqual(trip["tier"], tier)
            self.assertAlmostEqual(trip["seconds"], seconds, places=4)
            self.assertEqual(trip["status"], "assistance")
            self.assertEqual(len(trip["edges"]) + 1, len(trip["nodes"]))
            self.assertTrue(trip["issues"])
            self.assertEqual(trip["steps"], 0)
            for issue in trip["issues"]:
                i = issue["edge_index"]
                self.assertIn(i, trip["edges"])
                self.assertEqual(issue["link_id"], f"ST-0904/E{i}")
                self.assertEqual(issue["source_id"], data["edges"][i][3] or None)
                self.assertEqual(issue["status"], "assistance")

    def test_unknowns(self):
        trip = query.route(self.orvan, self.rules, "D-0904-100360")
        self.assertIn("optimistic", trip["time_basis"])
        self.assertIsNone(trip["steps"])
        self.assertEqual(trip["status"], "unknown")
        self.assertTrue(any(x["reason"] == "Steps unknown" for x in trip["issues"]))

    def test_stair_totals_and_partial_elevations(self):
        # Both arcs are stored in the return direction.
        data = dict(
            key="example",
            doors=[[2, "front"]],
            targets=[[0, "park"]],
            nodes=[[0, 0, 1], [1, 0, 0.7], [3, 0, 0.7]],
            edges=[
                [0, 1, "stairs", "flight", 1.3, -30, 1.2, 2, 1, 1, 1, 0, 0],
                [1, 2, "path", "lane", 2, 0, 1.2, 0, 1, 1, 1, 0, 0],
            ],
        )
        trip = query.route(data, self.rules, "front", profile="walk")
        self.assertEqual(trip["edges"], [1, 0])
        self.assertEqual(trip["steps"], 2)
        self.assertEqual(trip["distance_m"], 3.3)
        self.assertEqual(trip["ascent_m"], 0.3)
        self.assertAlmostEqual(trip["seconds"], 3.3 / 1.25 + 2 * 0.55)
        data["nodes"][2][2] = None
        data["edges"][1][5] = None
        data["edges"][1][7] = -1
        partial = query.route(data, self.rules, "front", profile="walk")
        self.assertEqual(partial["status"], "unknown")
        self.assertEqual(partial["known_steps"], 2)
        for field in ("steps", "ascent_m", "descent_m"):
            self.assertIsNone(partial[field])
        self.assertIn("horizontal", partial["height_note"])
        json.dumps(partial, allow_nan=False)

    def test_storm_closure(self):
        data = build.load(FOLDER, "LC-040305-05")
        args = dict(profile="walk", weather="storm")
        trip = query.route(data, self.rules, data["example"], **args)
        self.assertEqual(trip["status"], "blocked")
        self.assertIsNone(trip["seconds"])
        self.assertIsNone(trip["distance_m"])
        self.assertFalse(trip["edges"] or trip["nodes"])
        self.assertIn("Landslide", {x["reason"] for x in trip["issues"]})
        self.assertIsNone(query.feature(data, trip)["geometry"])
        fixed = query.route(data, self.rules, data["example"], proposal=True, **args)
        self.assertEqual(fixed["status"], "accessible")
        self.assertAlmostEqual(fixed["seconds"], data["comparison"][1][1], places=4)

    def test_return_and_coordinates(self):
        data = self.orvan
        door = data["example"]
        home = next(row[0] for row in data["doors"] if row[1] == door)
        target = data["targets"][1][0]
        forward, back = [
            query.route(
                data, self.rules, door, target=1, profile="walk", return_trip=reverse
            )
            for reverse in [False, True]
        ]
        self.assertEqual(back["direction"], "target_to_door")
        self.assertNotEqual(forward["seconds"], back["seconds"])
        self.assertEqual(back["nodes"][0], target)
        self.assertEqual(back["nodes"][-1], home)
        rise = data["nodes"][home][2] - data["nodes"][target][2]
        self.assertAlmostEqual(back["ascent_m"] - back["descent_m"], rise, places=4)
        feature = query.feature(data, back)
        self.assertEqual(feature["type"], "Feature")
        self.assertEqual(feature["properties"], back)
        self.assertEqual(feature["geometry"]["type"], "LineString")
        for (lon, lat), n in zip(
            feature["geometry"]["coordinates"], back["nodes"], strict=True
        ):
            for x, y in zip(
                PROJECT.transform(lon, lat), data["nodes"][n][:2], strict=True
            ):
                self.assertAlmostEqual(x, y, places=3)

    def test_same_door_and_invalid_request(self):
        data = build.load(FOLDER, "ST-0905")
        trip = query.route(data, self.rules, "D-0905-16588")
        self.assertEqual(trip["distance_m"], 0)
        self.assertEqual(trip["seconds"], 0)
        self.assertEqual(query.feature(data, trip)["geometry"]["type"], "Point")
        for target in (-1, 2):
            with self.assertRaisesRegex(ValueError, "target"):
                query.route(data, self.rules, data["example"], target=target)
        with self.assertRaisesRegex(ValueError, "door"):
            query.route(data, self.rules, "missing")

    def test_cli_seal(self):
        arguments = [
            str(FOLDER),
            "ST-0904",
            self.orvan["example"],
            "--proposal",
            "--return-trip",
            "--geojson",
        ]
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            if (FOLDER / "SHA256SUMS").is_file():
                query.main(arguments)
                self.assertEqual(error.getvalue(), "")
                feature = json.loads(output.getvalue())
                self.assertEqual(feature["properties"]["direction"], "target_to_door")
            else:
                with self.assertRaises(SystemExit) as failure:
                    query.main(arguments)
                self.assertEqual(failure.exception.code, 2)
                self.assertIn("SHA256SUMS", error.getvalue())
                self.assertEqual(output.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
