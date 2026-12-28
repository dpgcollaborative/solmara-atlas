"""M2 single-door CLI checks with distinct local and benchmark destinations."""

from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
import gzip
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mobility_n_data as api  # noqa: E402
import mobility_n_query as query  # noqa: E402
from mobility_profiles import rules  # noqa: E402


class NationalQuery(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT / "fixture"
        self.key = "LC-040303-01"
        self.args = [str(self.folder), self.key, "front"]
        place = dict(
            key=self.key,
            name="Village",
            doors=[[0, "front"]],
            targets=[[1, "Market"], [2, "School"]],
            stop=3,
            nodes=[[500000 + i * 5, 8000000, 3] for i in range(4)],
            edges=[
                [0, 1, "path", "a", 5, 0, 2, 0, 1, 1, 1, 0, 0],
                [1, 2, "path", "b", 5, 0, 2, 0, 1, 1, 1, 0, 0],
                [2, 3, "steps", "c", 5, 0, 2, 1, 1, 1, 1, 0, 1],
                [2, 3, "ramp", "c", 5, 0, 2, 0, 1, 1, 1, 0, 2],
            ],
        )
        assumptions = rules()
        assumptions["profiles"]["walk"]["speed_mps"] = 1
        payload = b64encode(gzip.compress(json.dumps(place).encode())).decode()
        files = {
            "catalogue.js": "const catalogue=" + json.dumps([{"key": self.key}]) + ";",
            "rules.js": "const rules=" + json.dumps(assumptions) + ";",
            self.key + ".js": f'receive("{payload}");',
        }
        self.enterContext(
            patch.object(Path, "read_text", lambda path: files[path.name])
        )
        self.verify = self.enterContext(patch.object(api, "verify"))

    def invoke(self, *args, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            if error:
                with self.assertRaises(SystemExit) as failure:
                    query.main(list(args))
                self.assertEqual(failure.exception.code, 2)
                self.assertIn(error, err.getvalue())
                self.assertEqual(out.getvalue(), "")
                return
            query.main(list(args))
        self.assertEqual(err.getvalue(), "")
        return json.loads(out.getvalue())

    def test_default_and_local_target(self):
        trip = self.invoke(*self.args)
        self.verify.assert_called_once_with(self.folder)
        self.assertEqual((trip["profile"], trip["weather"]), ("chair", "dry"))
        self.assertEqual((trip["target"], trip["target_label"]), (0, "Market"))
        self.assertEqual(trip["nodes"], [0, 1])
        trip = self.invoke(*self.args, "--target", "1", "--profile", "walk")
        self.assertEqual(trip["target_label"], "School")
        self.assertEqual(trip["seconds"], 10)

    def test_stop_and_proposed_return(self):
        item = self.invoke(*self.args, "--stop", "--geojson")
        self.assertEqual(item["properties"]["status"], "blocked")
        self.assertIsNone(item["geometry"])
        item = self.invoke(
            *self.args,
            "--stop",
            "--proposal",
            "--return-trip",
            "--weather",
            "rain",
            "--geojson",
        )
        trip = item["properties"]
        self.assertEqual(trip["target"], "stop")
        self.assertIn("settlement stop", trip["target_label"])
        self.assertEqual(trip["nodes"], [3, 2, 1, 0])
        self.assertEqual(trip["weather"], "rain")
        self.assertEqual(item["geometry"]["type"], "LineString")

    def test_invalid_queries(self):
        self.invoke(*self.args, "--target", "0", "--stop", error="--target")
        self.invoke(*self.args, "--target", "2", error="invalid choice")
        self.verify.assert_not_called()
        self.invoke(str(self.folder), "ST-9999", "front", error="Unknown place")
        self.invoke(str(self.folder), self.key, "absent", error="Unknown door")
        self.verify.side_effect = ValueError("Incomplete package")
        self.invoke(*self.args, error="Incomplete package")


if __name__ == "__main__":
    unittest.main()
