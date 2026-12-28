"""Check the island extension against G2 climate, P2 sites and dated history."""

import csv
from io import StringIO
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import partner_demo_dhis2 as main  # noqa: E402
import partner_demo_islands as islands  # noqa: E402

DATA = ROOT / "data"


class IslandExtension(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = islands.build(DATA)
        cls.rows = list(
            csv.DictReader(StringIO(cls.files["islands-readback.csv"].decode()))
        )

    def test_metadata_and_value_sets_use_installed_units(self):
        main_files = main.build(DATA)
        existing = json.loads(main_files["metadata.json"])
        meta = json.loads(self.files["islands-metadata.json"])
        self.assertEqual(set(meta), {"dataElements", "dataSets"})
        self.assertTrue(all(k.startswith("islands-") for k in self.files))
        self.assertEqual(
            main_files["readback.csv"].splitlines()[0],
            self.files["islands-readback.csv"].splitlines()[0],
        )
        old_ids = {r["id"] for group in existing.values() for r in group}
        new_ids = {r["id"] for group in meta.values() for r in group}
        self.assertEqual(len(new_ids), 6)
        self.assertTrue(old_ids.isdisjoint(new_ids))
        units = {r["id"]: r["code"] for r in existing["organisationUnits"]}
        elements = {r["id"]: r for r in meta["dataElements"]}
        sets = {r["id"]: r for r in meta["dataSets"]}
        for kind, period, value_type in (
            ("climate", "Monthly", "NUMBER"),
            ("service", "Daily", "INTEGER_ZERO_OR_POSITIVE"),
        ):
            name = f"islands-{kind}.json"
            body = json.loads(self.files[name])
            ds = sets[body["dataSet"]]
            self.assertEqual(ds["periodType"], period)
            want = [r for r in self.rows if r["file"] == name]
            self.assertEqual(
                {s["id"] for s in ds["organisationUnits"]}, {r["orgUnit"] for r in want}
            )
            self.assertEqual(
                {s["dataElement"]["id"] for s in ds["dataSetElements"]},
                {r["dataElement"] for r in want},
            )
            for row, cell in zip(want, body["dataValues"], strict=True):
                self.assertEqual(row["dataSet"], ds["id"])
                self.assertEqual(row["site_id"], units[row["orgUnit"]])
                field = elements[row["dataElement"]]
                self.assertEqual(field["code"], row["code"])
                self.assertEqual(field["valueType"], value_type)
                self.assertEqual(
                    cell,
                    {k: row[k] for k in ("dataElement", "orgUnit", "period", "value")},
                )

    def test_only_baseline_places_and_service_evidence(self):
        self.assertEqual(len(self.rows), 98)
        sites = {
            "ST-0739": "HF-012",
            "ST-0271": "HF-004",
            "ST-0187": "HF-011",
            "ST-0516": "HC-001",
        }
        with (DATA / "reference/climate/monthly.csv").open() as f:
            expected = {
                (
                    sites[r["place_id"]],
                    f"2024{int(r['month']):02d}",
                    "XS_" + field.upper(),
                    r[field],
                )
                for r in csv.DictReader(f)
                if r["case"] == "baseline" and r["place_id"] in sites
                for field in ("rain_mm", "temp_c")
            }
        self.assertEqual(len(expected), 96)
        expected.update(
            {
                ("HF-012", "20260209", "XS_CARGO_HELD", "1"),
                ("HF-012", "20260421", "XS_CATCH_UP", "1"),
            }
        )
        self.assertEqual(
            {(r["site_id"], r["period"], r["code"], r["value"]) for r in self.rows},
            expected,
        )
        self.assertIn("1995–2014", self.files["islands-guide.md"].decode())
        self.assertIn(
            "HF-012 → HF-004 → HF-001", self.files["islands-guide.md"].decode()
        )

    def test_reject_duplicate_missing_and_forecast_months(self):
        place = {"ST-0739": "HF-012"}
        rows = [
            dict(
                case="baseline",
                place_id="ST-0739",
                month=str(n),
                temp_c="27",
                rain_mm="45",
            )
            for n in range(1, 13)
        ]
        for wrong in (
            rows + [rows[0]],
            rows[1:],
            rows[1:] + [dict(rows[0], case="ssp245")],
        ):
            with self.assertRaisesRegex(ValueError, "month"):
                list(islands.climate(wrong, place))

    def test_reject_an_unconfirmed_or_changed_cargo_record(self):
        history = main.read(DATA / "infrastructure-history/changes.csv")
        events = main.read(DATA / "reconciled/registers/health/timeline.csv")
        event = next(r for r in history if r["source"] == "E-157")
        event["value"] = "delivered"
        with self.assertRaisesRegex(ValueError, "E-157"):
            list(islands.service(history, events))
