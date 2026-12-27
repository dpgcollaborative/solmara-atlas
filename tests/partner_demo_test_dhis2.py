"""Rehearse the aggregate import offline against the installed Atlas editions."""

import csv
from io import StringIO
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import partner_demo_dhis2 as demo  # noqa: E402

DATA = ROOT / "data"


class AggregateImport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = demo.build(DATA)
        cls.meta = json.loads(cls.files["metadata.json"])
        cls.codes = {
            obj["id"]: obj["code"] for group in cls.meta.values() for obj in group
        }

    def rows(self, file):
        return list(csv.DictReader(StringIO(self.files[file].decode())))

    def cells(self, stem):
        payload = json.loads(self.files[stem + ".json"])
        return {
            (self.codes[r["orgUnit"]], r["period"], self.codes[r["dataElement"]]): int(
                r["value"]
            )
            for r in payload["dataValues"]
        }

    def test_p2_hierarchy(self):
        tree = {u["code"]: u for u in self.meta["organisationUnits"]}
        cross = self.rows("crosswalk.csv")
        self.assertEqual(len(tree), 346)
        self.assertEqual(len(cross), 346)
        self.assertEqual(len(self.codes), sum(map(len, self.meta.values())))
        for uid in self.codes:
            self.assertRegex(uid, r"^[A-Za-z][A-Za-z0-9]{10}$")
        for r in cross:
            unit = tree[r["code"]]
            self.assertEqual(unit["id"], r["uid"])
            self.assertEqual(unit["openingDate"], "2015-01-01")
            if r["code"] == "XS":
                self.assertNotIn("parent", unit)
            else:
                self.assertEqual(self.codes[unit["parent"]["id"]], r["parent"])
        self.assertEqual(sum(bool(r["opening_year"]) for r in cross), 261)
        with (DATA / "reconciled/directory/sites.csv").open() as f:
            for r in csv.DictReader(f):
                if r["service"] == "civilOffices":
                    self.assertNotIn(r["site_id"], tree)
                    continue
                unit = tree[r["site_id"]]
                self.assertEqual(self.codes[unit["parent"]["id"]], r["commune_code"])
                self.assertEqual(unit["name"], r["name"])
        self.assertEqual(self.codes[tree["SC-005"]["parent"]["id"]][:7], "XS-0303")
        self.assertNotIn("SC-006", tree)

    def test_offline_roundtrip_and_assignments(self):
        self.assertEqual(demo.build(DATA), self.files)
        self.assertNotIn(b"Nela", b"".join(self.files.values()))
        self.assertEqual(len(self.meta["dataElements"]), 13)
        self.assertEqual(len(self.meta["dataSets"]), 4)
        sets = {ds["id"]: ds for ds in self.meta["dataSets"]}
        for el in self.meta["dataElements"]:
            self.assertTrue(el["zeroIsSignificant"])
            self.assertEqual(el["domainType"], "AGGREGATE")
        rows = self.rows("readback.csv")
        for name, body in self.files.items():
            if not name.endswith(".json") or name == "metadata.json":
                continue
            payload = json.loads(body)
            ds = sets[payload["dataSet"]]
            elements = {entry["dataElement"]["id"] for entry in ds["dataSetElements"]}
            sites = {entry["id"] for entry in ds["organisationUnits"]}
            self.assertLessEqual(
                sites, {u["id"] for u in self.meta["organisationUnits"]}
            )
            self.assertLessEqual(elements, {e["id"] for e in self.meta["dataElements"]})
            want = [r for r in rows if r["file"] == name]
            self.assertEqual(len(want), len(payload["dataValues"]))
            keys = set()
            for v, r in zip(payload["dataValues"], want, strict=True):
                self.assertIn(v["orgUnit"], sites)
                self.assertIn(v["dataElement"], elements)
                self.assertEqual(
                    len(v["period"]), {"Daily": 8, "Monthly": 6}[ds["periodType"]]
                )
                key = (v["orgUnit"], v["period"], v["dataElement"])
                self.assertNotIn(key, keys)
                keys.add(key)
                self.assertEqual(key, (r["orgUnit"], r["period"], r["dataElement"]))
                self.assertEqual(r["value"], v["value"])
                self.assertEqual(r["site_id"], self.codes[v["orgUnit"]])
                self.assertEqual(r["code"], self.codes[v["dataElement"]])
                self.assertEqual(r["dataSet"], payload["dataSet"])

    def test_operator_readback_query_uses_exported_ids(self):
        codes = {code: uid for uid, code in self.codes.items()}
        query = f"/api/dataValueSets.json?dataSet={codes['XS_CYCLONE']}&period=20250214&orgUnit={codes['HF-173']}"
        self.assertIn(query, self.files["README.md"].decode())

    def test_health_and_school_capacity(self):
        health = self.cells("health")
        self.assertEqual(len(health), 794)
        for code, total in [("BEDS", 938), ("NURSES", 1606), ("MIDWIVES", 445)]:
            self.assertEqual(
                sum(
                    v
                    for (_, date, element), v in health.items()
                    if date == "20260101" and element == "XS_" + code
                ),
                total,
            )
        self.assertEqual(
            [health["HF-002", d, "XS_SLOTS"] for d in ("20250804", "20250818")],
            [16, 24],
        )
        self.assertEqual(health["HC-001", "20260101", "XS_SLOTS"], 24)
        schools = self.cells("education")
        self.assertEqual(len(schools), 72)
        with (DATA / "infrastructure-history/school_capacity.csv").open() as f:
            for r in csv.DictReader(f):
                site, period = r["site_id"], r["as_of"].replace("-", "")
                self.assertEqual(
                    schools[site, period, "XS_PRIMARY"], int(r["primary_seats"])
                )
                self.assertEqual(
                    schools[site, period, "XS_LOWER"], int(r["lower_secondary_seats"])
                )
                self.assertEqual(
                    schools[site, period, "XS_ROOMS"] * 30, int(r["seats_per_shift"])
                )

    def test_correction_updates_existing_keys_without_imputing_missing_reports(self):
        first = self.cells("cyclone-first")
        revised = self.cells("cyclone-corrected")
        self.assertEqual((len(first), len(revised)), (13, 15))
        self.assertEqual(first | revised | revised, revised)
        self.assertEqual(
            {k: v for k, v in revised.items() if first.get(k) != v},
            {
                ("HF-173", "20250214", "XS_OPEN"): 1,
                ("HF-171", "20250214", "XS_OPEN"): 1,
                ("HF-171", "20250214", "XS_CHANNEL"): 0,
            },
        )
        self.assertEqual(first["HF-173", "20250214", "XS_OPEN"], 0)
        self.assertNotIn(("HF-175", "20250214", "XS_OPEN"), revised)
        self.assertEqual(revised["HF-173", "20250214", "XS_WEEKLY"], 0)
        monthly = self.cells("cyclone-monthly")
        self.assertEqual(len(monthly), 18)
        self.assertEqual(
            [
                sum(
                    v for (_, p, e), v in monthly.items() if e == code and p == "202502"
                )
                for code in ("XS_ON_TIME", "XS_LATE", "XS_OUTSTANDING")
            ],
            [3, 2, 1],
        )

    def test_reject_duplicate_and_negative_cells(self):
        values = [("HF-002", "20260101", "BEDS", "115")]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            demo.payload("HEALTH", values * 2)
        with self.assertRaisesRegex(ValueError, "negative"):
            demo.payload("HEALTH", [("HF-002", "20260101", "BEDS", "-1")])
