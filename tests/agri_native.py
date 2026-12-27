"""Generate real development projects and test their compiled BReg contracts."""

import json
from pathlib import Path
import subprocess
import tempfile
import sys
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import agri_registers as ag  # noqa: E402
import agri_native as native  # noqa: E402

OUT = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else None
LAND = (
    Path(sys.argv.pop(1)).resolve()
    if len(sys.argv) > 1
    else ROOT / "data/agriculture/land"
)


class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if OUT is None:
            tmp = tempfile.TemporaryDirectory()
            cls.addClassCleanup(tmp.cleanup)
            cls.out = Path(tmp.name) / "projects"
        else:
            cls.out = OUT
        src = ag.sources(ROOT / "data", ROOT / "agriculture", LAND)
        cls.expected = ag.prepare(src)["native"]
        native.build(ROOT / "agriculture", cls.expected, cls.out)

    def test_native(self):
        for folder, expected in self.expected.items():
            project = self.out / folder
            with self.subTest(project=folder):
                for args in [
                    ["breg", "check", project, "--deny-warnings"],
                    [
                        "breg",
                        "check",
                        project,
                        "--file",
                        project / "tests/journeys.yaml",
                        "--deny-warnings",
                    ],
                    ["dev", "check", project, "--deny-warnings"],
                ]:
                    result = subprocess.run(
                        ["rstack", *args], capture_output=True, text=True, timeout=60
                    )
                    self.assertEqual(
                        result.returncode, 0, result.stdout + result.stderr
                    )
                model = yaml.safe_load((project / "registry.yaml").read_text())
                self.assertEqual(set(model["recordTypes"]), set(expected))
                for kind, record in model["recordTypes"].items():
                    self.assertEqual(record["mutationMode"], "create-only")
                    self.assertTrue(
                        any(x["type"] == "unique" for x in record["constraints"])
                    )
                    self.assertIn("district", {x["id"] for x in record["fields"]})
                for access in model["accessProfiles"].values():
                    for grant in access["permissions"]["records"]:
                        self.assertEqual(
                            grant["rowBoundaries"],
                            [
                                dict(
                                    field="district",
                                    claim="district",
                                    operator="equals",
                                )
                            ],
                        )
                        self.assertFalse(
                            {"list", "delete", "patch"} & set(grant["operations"])
                        )
                http = [
                    step
                    for j in yaml.safe_load(
                        (project / "dev-journeys.yaml").read_text()
                    )["journeys"]
                    for step in j["steps"]
                ]
                for step in http:
                    if step["id"].startswith("create-c"):
                        get = next(
                            x for x in http if x["id"] == "read-" + step["id"][7:]
                        )
                        self.assertEqual(
                            step["body"]["data"]["parcelId"],
                            get["expect"]["json"]["/data/domainData/parcelId"],
                        )
                schema = yaml.safe_load((project / "tests/journeys.yaml").read_text())[
                    "journeys"
                ][0]["steps"]
                self.assertEqual(
                    sum(r["expect"]["status"] == 201 for r in http),
                    sum(map(len, expected.values())),
                )
                self.assertTrue(
                    all(
                        any(x["expect"]["status"] == code for x in schema)
                        for code in (201, 200, 409, 404)
                    )
                )
                for code in (404, 409):
                    self.assertEqual(
                        sum(r["expect"]["status"] == code for r in http), len(expected)
                    )
                self.assertNotIn("S05", json.dumps(http))
                self.assertNotIn("S06", json.dumps(http))
                for rec, rows in expected.items():
                    self.assertEqual(
                        [
                            x["request"]["data"]
                            for x in schema
                            if x["recordType"] == rec and x["expect"]["status"] == 201
                        ],
                        rows,
                    )

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            native.build(ROOT / "agriculture", self.expected, self.out)


if __name__ == "__main__":
    unittest.main()
