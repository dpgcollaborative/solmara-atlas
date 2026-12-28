"""Exercise the same dataValueSets check an operator runs after a rehearsal."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import partner_demo as bundle  # noqa: E402
import partner_demo_values as check  # noqa: E402


class StoredValues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = bundle.files()
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        for key, body in cls.out.items():
            if key.startswith("dhis2/"):
                (cls.folder / Path(key).name).write_bytes(body)
        values = {}
        for name in (
            "health",
            "education",
            "cyclone-first",
            "cyclone-corrected",
            "cyclone-monthly",
            "islands-climate",
            "islands-service",
        ):
            for cell in json.loads(cls.out[f"dhis2/{name}.json"])["dataValues"]:
                uid = (cell["period"], cell["orgUnit"], cell["dataElement"])
                values[uid] = dict(
                    cell,
                    categoryOptionCombo="A0123456789",
                    attributeOptionCombo="A0123456789",
                )
        cls.cells = list(values.values())

    def call(self, items, *args):
        return subprocess.run(
            [sys.executable, "-B", str(self.folder / "check-values.py"), *args],
            input=json.dumps({"dataValues": items}),
            text=True,
            capture_output=True,
            cwd=self.folder.parent,
        )

    def test_deployed_checker_accepts_the_last_value_and_island_extension(self):
        for cells, flags, count in [
            (self.cells[:899], [], 899),
            (self.cells, ["--islands"], 997),
        ]:
            copy = deepcopy(cells)
            copy[3]["value"] = str(copy[3]["value"]) + ".00"
            res = self.call(list(reversed(copy)), *flags)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stderr, "")
            self.assertIn(str(count), res.stdout)

    def test_missing_unknown_zero_and_duplicated_cells_are_distinct(self):
        expected = check.expected(self.folder, True)
        fake = dict(self.cells[0], orgUnit="Unexpected")
        for changed in (
            self.cells[:-1],
            self.cells + [fake],
            self.cells + [self.cells[0]],
            self.cells[1:] + [dict(self.cells[0], value="unknown")],
            self.cells[1:] + [dict(self.cells[0], value="NaN")],
            self.cells[1:] + [dict(self.cells[0], attributeOptionCombo="B0000000000")],
        ):
            with self.assertRaises(ValueError):
                check.verify({"dataValues": changed}, expected)

    def test_reversed_tamor_is_detected_without_echoing_input(self):
        before = json.loads(self.out["dhis2/cyclone-first.json"])["dataValues"]
        bad = deepcopy(self.cells)
        for cell in bad:
            if cell["orgUnit"] == "S4d2d3b692b" and cell["period"] == "20250214":
                cell["value"] = next(
                    x["value"]
                    for x in before
                    if x["orgUnit"] == cell["orgUnit"]
                    and x["dataElement"] == cell["dataElement"]
                )
                cell["comment"] = "operator-private"
        r = self.call(bad, "--islands")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("operator-private", r.stderr + r.stdout)
        self.assertIn("HF-173", r.stderr)
        self.assertIn("XS_OPEN", r.stderr)
