"""Test the OpenCRVS countryconfig seed contract against Solmara P2."""

import csv
import io
import json
from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "scripts"))
import partner_demo_opencrvs as demo  # noqa: E402


def source(path):
    with (DATA / "reconciled" / path).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class OpenCRVS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = demo.build(DATA)
        cls.cases = json.loads(cls.files["rehearsals.json"])

    def rows(self, name):
        return list(csv.DictReader(io.StringIO(self.files[name].decode())))

    def test_seed_tree(self):
        rows = self.rows("administrative-areas.csv")
        self.assertEqual(len(rows), 66)
        self.assertEqual(
            list(rows[0]),
            [
                f"admin{n}{field}"
                for n in (3, 2, 1, 0)
                for field in ("Name_en", "Name_alias", "Pcode")
            ],
        )
        areas = {r["code"]: r for r in source("population/area_services.csv")}
        parents = {}
        for row in rows:
            self.assertEqual(
                (row["admin0Pcode"], row["admin0Name_en"]), ("XSM", "Solmara")
            )
            for n in (1, 2, 3):
                code = row[f"admin{n}Pcode"]
                self.assertEqual(areas[code]["name"], row[f"admin{n}Name_en"])
                self.assertEqual(
                    areas[code]["parent"], row[f"admin{n - 1}Pcode"] if n > 1 else "XS"
                )
                parents[code] = row[f"admin{n - 1}Pcode"] if n > 1 else "0"
        self.assertEqual(set(parents), set(areas) - {"XS"})
        self.assertEqual(len(parents), 82)

    def test_seeds_match_every_site(self):
        rows = self.rows("locations.csv")
        self.assertEqual(list(rows[0]), ["id", "name", "partOf", "locationType"])
        self.assertEqual(
            Counter(r["locationType"] for r in rows),
            {"CRVS_OFFICE": 22, "HEALTH_FACILITY": 261},
        )
        sites = {s["site_id"]: s for s in source("directory/sites.csv")}
        self.assertEqual({r["id"] for r in rows}, set(sites))
        links = self.rows("crosswalk.csv")
        self.assertEqual(len(links), 286)
        index = {r["site_id"]: r for r in links}
        for r in rows:
            site, link = sites[r["id"]], index[r["id"]]
            self.assertEqual(r["name"], site["name"])
            self.assertEqual(r["partOf"], "Location/" + site["commune_code"])
            self.assertEqual(
                r["locationType"] == "CRVS_OFFICE", site["service"] == "civilOffices"
            )
            self.assertEqual(link["seed_id"], r["id"])
            for key in ("place_id", "position", "stop_id", "door_id", "commune_code"):
                self.assertEqual(link[key], site[key])
        self.assertEqual(
            {r["site_id"]: r["reporting_office"] for r in links if not r["seed_id"]},
            {"PS-008": "PS-004", "PS-009": "PS-006", "CR-001": "PS-003"},
        )
        self.assertEqual(index["PS-004"]["role"], "counter")
        self.assertEqual(index["PS-008"]["role"], "visiting")

    def test_single_birth_and_later_registration(self):
        m = self.cases["marindi"]
        self.assertEqual(
            (m["case_ref"], m["birth_ref"], m["mother_id"]),
            ("NELA-01", "BIRTH-01", "P-001"),
        )
        self.assertEqual(
            m["birth"],
            {
                "date": "2026-03-12",
                "place": "HEALTH_FACILITY",
                "site_id": "HF-002",
                "source_ids": ["E-012", "E-159"],
                "child": "Nela Corgan",
                "person_id": None,
                "sex": None,
            },
        )
        self.assertEqual(m["notification"], {"sent": "2026-03-12", "received": None})
        self.assertEqual(
            m["registration"],
            {
                "date": "2026-03-17",
                "source_id": "E-013",
                "office": "PS-002",
                "registrar": "STF-24",
                "number": None,
            },
        )

    def test_offline_case(self):
        p = self.cases["pyr"]
        self.assertEqual(
            (p["case_ref"], p["place"], p["commune_code"]),
            ("PYR-01", "PRIVATE_HOME", "XS-030310"),
        )
        self.assertEqual(
            (p["worker"], p["visiting_site"], p["registrar"], p["office"]),
            ("STF-55", "PS-008", "STF-26", "PS-004"),
        )
        steps = p["steps"]
        self.assertEqual(
            [s["action"] for s in steps],
            [
                "draft_offline",
                "submit",
                "retry",
                "check_role",
                "edit",
                "retry_edit",
                "review",
            ],
        )
        self.assertEqual([s["declarations"] for s in steps], [0, 1, 1, 1, 1, 1, 1])
        self.assertEqual(steps[1]["operation"], steps[2]["operation"])
        self.assertNotEqual(steps[1]["operation"], steps[4]["operation"])
        self.assertEqual(steps[4]["operation"], steps[5]["operation"])
        self.assertEqual([s["version"] for s in steps], [1, 1, 1, 1, 2, 2, 2])
        self.assertTrue(all(not s["registered"] for s in steps))
        self.assertEqual(steps[3]["actor"], "STF-55")
        self.assertEqual(steps[3]["result"], "record.register denied")
        self.assertEqual(steps[-1]["actor"], "STF-26")
        self.assertNotEqual(steps[4]["before"], steps[4]["after"])
        self.assertNotIn("P-001", json.dumps(p))

    def test_role_assignment_requires_a_registrar_at_the_reporting_office(self):
        staff = {r["id"]: r for r in source("population/registration/staff.csv")}
        for change in ({"role": "Registration officer"}, {"siteId": "PS-002"}):
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "STF-26"),
            ):
                demo.check_registrar({**staff["STF-26"], **change}, "PS-004")

    def test_rebuild_and_boundary(self):
        self.assertEqual(
            self.files.keys(),
            {
                "README.md",
                "locations.csv",
                "administrative-areas.csv",
                "crosswalk.csv",
                "rehearsals.json",
                "statistics.csv",
                "check-locations.py",
            },
        )
        self.assertEqual(self.files, demo.build(DATA))
        for filename in ("locations.csv", "administrative-areas.csv"):
            self.assertNotRegex(
                self.files[filename].decode(), r"Nela|P-001|STF-|PS-008|E-012"
            )


if __name__ == "__main__":
    unittest.main()
