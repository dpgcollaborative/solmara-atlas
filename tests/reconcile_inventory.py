"""Exercise the combined service inventory against the sealed I1 and staged P2 inputs."""

from collections import Counter
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_inventory as inventory  # noqa: E402

DATA = ROOT / "data"
STAGE = Path(os.getenv("SOLMARA_RECONCILED", DATA / "reconciled"))


def read(path):
    with path.open(encoding="utf-8", newline="") as fp:
        return list(csv.DictReader(fp))


def inputs(out):
    for name in (
        "directory/sites.csv",
        "directory/i1_crosswalk.csv",
        "population/schools/places.csv",
        "population/schools/named.csv",
    ):
        (out / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(STAGE / name, out / name)


class Inventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.out = Path(tmp.name)
        inputs(cls.out)
        cls.summary = inventory.build(DATA, cls.out)
        cls.folder = cls.out / "directory"
        cls.old = {r["site_id"]: r for r in read(DATA / "infrastructure/sites.csv")}
        cls.new = {r["site_id"]: r for r in read(cls.folder / "combined.csv")}
        cls.offers = read(cls.folder / "offerings.csv")
        cls.register = {r["site_id"]: r for r in read(cls.folder / "sites.csv")}

    def test_schema_unique_ids_and_every_district_quota(self):
        self.assertEqual(
            list(next(iter(self.old.values()))), list(next(iter(self.new.values())))
        )
        self.assertEqual(
            list(self.offers[0]), list(read(DATA / "infrastructure/offerings.csv")[0])
        )
        self.assertEqual(len(read(self.folder / "combined.csv")), len(self.new))
        self.assertEqual((len(self.new), len(self.offers)), (2393, 2394))
        self.assertEqual(len({(r["site_id"], r["service"]) for r in self.offers}), 2394)
        self.assertEqual(set(self.new), {r["site_id"] for r in self.offers})
        self.assertEqual(
            {r["site_id"] for r in self.new.values() if r["source"] == "authored"},
            {r["id"] for r in read(DATA / "country/services.csv")},
        )
        for site in self.new.values():
            for key in ("link", "host_site_id"):
                if site[key]:
                    self.assertIn(site[key], self.new)
        actual = Counter(
            (r["district_code"], r["service"])
            for r in self.offers
            if r["district_control"] == "1"
        )
        self.assertEqual(sum(actual.values()), 2334)
        for d in read(DATA / "country/districts.csv"):
            for key in {k[1] for k in actual}:
                self.assertEqual(actual[d["districtCode"], key], int(d[key]))

    def test_public_directory_replaces_slots_without_adopting_private_details(self):
        self.assertEqual(len(self.register), 283)
        for x in read(self.folder / "i1_crosswalk.csv"):
            key = x["site_id"]
            row = self.new[key]
            source = self.register[key]
            for field in (
                "name",
                "place_id",
                "place",
                "service",
                "kind",
                "district_code",
                "operator",
                "stop_id",
            ):
                self.assertEqual(row[field], source[field], (key, field))
            if source["service"] != "civilOffices":
                self.assertEqual(
                    (row["link"], row["power"], row["water"], row["mobile"]),
                    (
                        source["refers_to"],
                        source["power"],
                        source["water"],
                        source["connection"],
                    ),
                )
            if x["relation"] == "retained":
                for field in (
                    "days",
                    "opens",
                    "closes",
                    "appointment_slots",
                    "door_id",
                    "address_id",
                    "building_id",
                    "longitude",
                    "latitude",
                ):
                    self.assertEqual(row[field], self.old[key][field])
            else:
                self.assertNotIn(x["i1_site_id"], self.new)
                for field in (
                    "days",
                    "opens",
                    "closes",
                    "appointment_slots",
                    "door_id",
                    "address_id",
                    "building_id",
                    "host_building_id",
                    "label",
                    "edge_id",
                    "unit_id",
                    "special_hours",
                ):
                    self.assertEqual(row[field], "", (key, field))
                self.assertEqual(row["position"], "point")
                self.assertEqual(
                    (row["longitude"], row["latitude"]),
                    (source["longitude"], source["latitude"]),
                )

    def test_all_other_examples_cash_and_non_school_sites_are_intact(self):
        replaced = {r["i1_site_id"] for r in read(self.folder / "i1_crosswalk.csv")}
        for k, r in self.old.items():
            if k not in replaced and not k.startswith("I1-SC-"):
                self.assertEqual(self.new[k], r, k)

    def test_school_plan_preserves_pyr_and_accounts_for_every_placement(self):
        school = [r for r in self.offers if r["band"]]
        self.assertEqual(len(school), 862)
        self.assertEqual(
            {r["band"] for r in school if r["site_id"] == "SC-005"},
            {"primary", "lower"},
        )
        counts = Counter((r["place_id"], r["service"]) for r in school)
        upper = Counter(r["place_id"] for r in school if r["band"] == "lower_upper")
        for p in read(self.out / "population/schools/places.csv"):
            pid = p["place_id"]
            for level in ("primary", "secondary"):
                self.assertEqual(
                    counts[pid, level + "Schools"], int(p[level + "_offerings"])
                )
            self.assertEqual(upper[pid], int(p["upper_offerings"]))
        changes = read(self.folder / "school_changes.csv")
        self.assertEqual(
            Counter(r["action"] for r in changes),
            {"retained": 804, "retired": 48, "added": 48},
        )
        for r in changes:
            k = r["site_id"]
            if r["action"] == "retired":
                self.assertIn(k, self.old)
                self.assertNotIn(k, self.new)
            elif r["action"] == "added":
                self.assertNotIn(k, self.old)
                self.assertEqual(self.new[k]["days"], "")
            else:
                self.assertEqual(self.new[k], self.old[k])

    def test_fail_closed_on_inconsistent_crosswalk(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            inputs(out)
            path = out / "directory/i1_crosswalk.csv"
            path.write_text(path.read_text().replace("same-place", "retained", 1))
            with self.assertRaisesRegex(ValueError, "crosswalk"):
                inventory.build(DATA, out)
            self.assertFalse((out / "directory/combined.csv").exists())

    def test_cannot_duplicate_one_named_school_to_replace_another(self):
        # Both primary schools are in Marindi. Place totals cannot catch this substitution.
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            inputs(out)
            path = out / "population/schools/named.csv"
            rows = path.read_text().splitlines()
            rows[2] = rows[1]
            path.write_text("\n".join(rows) + "\n")
            with self.assertRaisesRegex(ValueError, "Named school"):
                inventory.build(DATA, out)
            self.assertFalse((out / "directory/combined.csv").exists())

    def test_determinism_and_no_overwrites(self):
        self.assertEqual(
            json.loads((self.folder / "inventory.json").read_text()), self.summary
        )
        with self.assertRaises(FileExistsError):
            inventory.build(DATA, self.out)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            inputs(out)
            inventory.build(DATA, out)
            for name in (
                "combined.csv",
                "offerings.csv",
                "school_changes.csv",
                "inventory.json",
            ):
                self.assertEqual(
                    (self.folder / name).read_bytes(),
                    (out / "directory" / name).read_bytes(),
                )


if __name__ == "__main__":
    unittest.main()
