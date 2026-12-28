"""Run unit tests, plus CLI and lookup checks when given an addresses.gpkg."""

import json
import sqlite3
import struct
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/address_search.py"
sys.path.insert(0, str(SCRIPT.parent))
import address_search as search  # noqa: E402


class Search(unittest.TestCase):
    def test_tokens(self):
        self.assertEqual(
            search.words("Árée, 1 North-east Row · ST-0649 / Flat 12"),
            {"aree", "1", "north", "east", "row", "st-0649", "flat 12"},
        )
        self.assertFalse(
            search.words("Stall 1") <= search.words("1 Market Sq Stall 12")
        )

    def test_projected_door(self):
        header = struct.pack("<2sBBi", b"GP", 0, 1, 32744)
        point = struct.pack("<BIdd", 1, 1, 12.25, 16.5)
        self.assertEqual(search.point(header + point), (12.25, 16.5))
        with self.assertRaisesRegex(ValueError, "32744"):
            search.point(struct.pack("<2sBBi", b"GP", 0, 1, 4326) + point)


def audit(package):
    def cli(*args):
        return subprocess.run(
            [sys.executable, "-B", SCRIPT, package, *args],
            text=True,
            capture_output=True,
        )

    with closing(search.open_package(package)) as db:
        with unittest.TestCase().assertRaisesRegex(
            sqlite3.OperationalError, "readonly"
        ):
            db.execute("UPDATE doors SET id=id WHERE 0")

        def lookup(text, limit=10):
            return search.lookup(db, text, limit=limit)

        def one(text):
            result = lookup(text)
            assert result["total"] == 1, (text, result["total"])
            return result["results"][0]

        if package.with_name("housing.gpkg").exists():
            home = one("D-010203-06-100097")
            assert "drying racks" in home["label"]
            assert "net racks" in home["aliases"][-1]["label"]
            for q in (
                "45 m south-east of the net racks",
                "45 m south-east of the drying racks",
            ):
                assert home["door_id"] in {
                    r["door_id"] for r in lookup(q + " Vescen")["results"]
                }
        home = one("pr-007")
        assert home["label"] == "6 Orchard Lane"
        assert home["postcode"] == "020205"
        assert home["map"].endswith("Addresses.html#ST-0516/PR-007")
        for text in (
            "6 Orchard Lane Marindi 020205",
            home["door_id"],
            home["source_id"],
        ):
            assert one(text)["door_id"] == home["door_id"]
        assert not lookup("6 Orchard Lane 030311 Marindi")["total"]
        assert not lookup("HH-0000007")["total"]
        assert "HH-" not in str(home)

        market = lookup("1 Market Square Marindi")
        assert {r["access_point"] for r in market["results"]} == {"atm", "main"}
        stall = one("1 market square, Stall 12, 020205")
        assert stall["site_id"] == "MK-001"
        assert stall["unit"] == "Stall 12" and stall["premises_id"] == "PR-001"
        assert stall["map"].endswith(f"#ST-0516/{stall['door_id']}/Stall%2012")
        for text in ("Corgan Produce", "MK-001 Stall 12", "PR-001", stall["unit_id"]):
            assert one(text)["unit_id"] == stall["unit_id"]
        for text in ("MK-001 Stall 1", "Corgan Locker 7", "PR-006 Stall 12"):
            assert lookup(text)["total"] == 0

        former = db.execute(
            "SELECT door_id,label FROM address_aliases WHERE kind='former' LIMIT 1"
        ).fetchone()
        hit = one(former[1] + ", Navaro")
        assert hit["door_id"] == former[0] and hit["label"] != former[1]
        assert hit["aliases"][0]["valid_to"] == "2025-07-01"
        conflict = lookup("7 Customs Lane Navaro", limit=1)
        assert conflict["total"] == 2 and len(conflict["results"]) == 1
        assert conflict["results"][0]["aliases"][0]["kind"] == "disputed"

        path = db.execute(
            "SELECT label FROM doors WHERE place_id='ST-0904' AND label LIKE '% m %' LIMIT 1"
        ).fetchone()[0]
        directions = lookup(path + " Orvan")
        assert (
            directions["total"]
            and directions["results"][0]["number_state"] == "inapplicable"
        )

    mail = cli("P.O. Box 417, Navaro", "--json")
    assert mail.returncode == 0 and not mail.stderr
    assert "postal" in mail.stdout.lower()
    assert (
        json.loads(mail.stdout)["results"] == [] and home["door_id"] not in mail.stdout
    )
    near = cli(
        "--near", str(stall["east"]), str(stall["north"]), "--json", "--limit", "1"
    )
    assert near.returncode == 0 and not near.stderr
    first = json.loads(near.stdout)["results"][0]
    assert first["door_id"] == stall["door_id"] and first["distance_m"] < 0.01
    text = cli("7 Customs Lane Navaro")
    assert text.returncode == 0 and not text.stderr
    assert "disputed" in text.stdout and "residence" in text.stdout
    invalid = cli("--near", "nan", "0")
    assert invalid.returncode == 2 and "finite" in invalid.stderr
    print("Address lookup and CLI checks passed.")


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        audit(Path(sys.argv[1]))
    else:
        unittest.main()
