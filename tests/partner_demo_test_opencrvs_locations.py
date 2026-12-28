"""Reconcile analytics and exercise the portable OpenCRVS checker end to end."""

import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "scripts"))
import partner_demo_opencrvs as demo  # noqa: E402


def source(path):
    with (DATA / "reconciled" / path).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


AREAS = source("population/area_services.csv")
SITES = source("directory/sites.csv")


def projection():
    # Build from the original P2 directory, independently of the emitted seeds.
    ids = {a["code"]: str(uuid4()) for a in AREAS if a["code"] != "XS"}
    ids.update({s["site_id"]: str(uuid4()) for s in SITES})
    return {
        "administrativeAreas": [
            dict(id=ids[a["code"]], externalId=a["code"], parentId=ids.get(a["parent"]))
            for a in reversed(AREAS)
            if a["code"] != "XS"
        ],
        "locations": [
            dict(
                id=ids[s["site_id"]],
                externalId=s["site_id"],
                administrativeAreaId=ids[s["commune_code"]],
                locationType="CRVS_OFFICE"
                if s["service"] == "civilOffices"
                else "HEALTH_FACILITY",
            )
            for s in reversed(SITES)
        ],
    }


class Readiness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = demo.build(DATA)

    def test_statistics_match_published_2026_rates(self):
        annual = {
            r["areaCode"]: r
            for r in source("registers/country/population-by-year.csv")
            if r["year"] == "2026"
        }
        rows = list(csv.DictReader(io.StringIO(self.files["statistics.csv"].decode())))
        self.assertEqual(
            list(rows[0]),
            [
                "adminPcode",
                "name",
                "male_population_2026",
                "female_population_2026",
                "population_2026",
                "crude_birth_rate_2026",
            ],
        )
        self.assertEqual(len(rows), 82)
        index = {r["adminPcode"]: r for r in rows}
        self.assertEqual(set(index), set(annual) - {"XS"})
        for a in AREAS:
            if a["level"] == "country":
                continue
            code = a["code"]
            self.assertEqual(
                list(index[code].values()),
                [
                    code,
                    a["name"],
                    a["male"],
                    a["female"],
                    a["residents"],
                    annual[code]["birthsPer1000"],
                ],
            )
            self.assertEqual(
                round(int(a["births"]) * 1000 / int(a["residents"]), 2),
                float(index[code]["crude_birth_rate_2026"]),
            )

    def test_statistics_refuse_unrelated_year_or_different_birth_estimate(self):
        annual = source("registers/country/population-by-year.csv")
        with self.assertRaisesRegex(ValueError, "2026"):
            demo.statistics(
                {a["code"]: a for a in AREAS},
                [r for r in annual if r["year"] != "2026"],
            )
        next(r for r in annual if r["year"] == "2026" and r["areaCode"] == "XS-030310")[
            "estimatedBirths"
        ] = "225"
        with self.assertRaisesRegex(ValueError, "XS-030310"):
            demo.statistics({a["code"]: a for a in AREAS}, annual)

    def test_portable_checker(self):
        doc = projection()
        index = {r["externalId"]: r for group in doc.values() for r in group}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in (
                "administrative-areas.csv",
                "locations.csv",
                "check-locations.py",
            ):
                (root / name).write_bytes(self.files[name])

            def check(text):
                return subprocess.run(
                    [sys.executable, "-I", "-B", str(root / "check-locations.py")],
                    text=True,
                    input=text,
                    capture_output=True,
                    check=False,
                )

            text = json.dumps(doc)
            ok = check(text)
            self.assertEqual((ok.returncode, ok.stderr), (0, ""))
            self.assertEqual(
                json.loads(ok.stdout),
                {
                    k: index[k]["id"]
                    for k in ("HF-002", "PS-002", "PS-004", "XS-030310")
                },
            )

            def changed(key, **values):
                row = index[key]
                return text.replace(json.dumps(row), json.dumps({**row, **values}))

            bad = {
                "duplicate externalId": changed("PS-004", externalId="PS-002"),
                "duplicate UUID": changed("HF-002", id=index["PS-004"]["id"].upper()),
                "missing office": json.dumps(
                    {
                        **doc,
                        "locations": [
                            r for r in doc["locations"] if r["externalId"] != "PS-004"
                        ],
                    }
                ),
                "visiting office": json.dumps(
                    {
                        **doc,
                        "locations": doc["locations"]
                        + [
                            {
                                **index["PS-004"],
                                "externalId": "PS-008",
                                "id": str(uuid4()),
                            }
                        ],
                    }
                ),
                "type": changed("HF-002", locationType="CRVS_OFFICE"),
                "commune": changed(
                    "PS-004", administrativeAreaId=index["XS-030310"]["id"]
                ),
                "district": changed("XS-030310", parentId=index["XS-0202"]["id"]),
                "province": changed("XS-0202", parentId=index["XS-03"]["id"]),
                "root": changed("XS-02", parentId=index["XS-03"]["id"]),
                "wrong UUID": changed("PS-002", id="PS-002"),
                "extra field": changed("HF-002", name="do not echo"),
                "extra section": json.dumps({**doc, "people": ["do not echo"]}),
                "duplicate field": text.replace(
                    '"locations":', '"locations":[],"locations":'
                ),
                "invalid JSON": "{",
                "wrong structure": '{"locations": [],"administrativeAreas": 1}',
            }
            for label, content in bad.items():
                with self.subTest(label=label):
                    result = check(content)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")
                    self.assertTrue(result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertNotIn("do not echo", result.stderr)


if __name__ == "__main__":
    unittest.main()
