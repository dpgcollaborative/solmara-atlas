"""Check scene links independently of a particular mobility release."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

if __package__:
    from .access_links import link, register_rows
else:
    from access_links import link, register_rows

EXAMPLE = {
    "Door-A": {"structureId": "House", "approach": "clear"},
    "Door-B": {"structureId": "Shop", "approach": "water"},
}
REGISTER = {"Door-A": ("ST-0516", "House"), "Door-B": ("ST-0486", "Shop")}
PILOT = {
    "key": "ST-0516",
    "doors": [[4, "Door-A", "Somewhere", 12, 5, "House"]],
    "flights": [[2, 4, "ENTRY:Door-A", 4, 1.1, 0.56, 0.27, 0.12]],
}
NEIGHBOUR = {
    "key": "ST-0486",
    "doors": [[0, "Door-B", "Next place", 2, 3, "Shop"]],
    "flights": [],
    "entry_unknown": ["Door-B"],
}


class LinkTests(unittest.TestCase):
    def test_local_door_is_its_own_address_key_only_when_no_national_source_exists(
        self,
    ):
        row = ("local", "ST-0516", "house", None, None)
        self.assertEqual(
            register_rows({"local": {"addressId": "local"}}, [row]),
            {"local": ("ST-0516", "house")},
        )
        self.assertRaisesRegex(
            ValueError,
            "site or address",
            register_rows,
            {"local": {"addressId": "other"}},
            [row],
        )

    def test_same_building_is_not_enough_to_match_the_hall_and_atm(self):
        doors = {"east": {"siteId": "AT-002", "addressId": "cash"}}
        row = ("east", "ST-0516", "hall", "AT-002", "cash")
        self.assertEqual(register_rows(doors, [row]), {"east": ("ST-0516", "hall")})
        for swapped in (row[:3] + ("MK-001", "cash"), row[:4] + ("south",)):
            self.assertRaisesRegex(
                ValueError, "site or address", register_rows, doors, [swapped]
            )

    def test_place_is_registered_and_hypothetical_steps_are_labelled(self):
        rows = link(EXAMPLE, REGISTER, {"ST-0516": PILOT, "ST-0486": NEIGHBOUR})
        self.assertEqual(rows["Door-B"]["place"], "ST-0486")
        self.assertEqual(rows["Door-B"]["scene"], "water")
        self.assertEqual(rows["Door-B"]["entry"], "unknown")
        self.assertEqual(rows["Door-A"]["entry"], "hypothetical")
        self.assertEqual(rows["Door-A"]["risers"], 4)
        self.assertNotIn("Somewhere", json.dumps(rows))
        self.assertNotIn("households", json.dumps(rows))

    def test_a_pilot_can_leave_an_outside_door_unmatched(self):
        rows = link(EXAMPLE, REGISTER, {"ST-0516": PILOT})
        self.assertEqual(rows["Door-B"]["entry"], "outside study")
        self.assertEqual(rows["Door-B"]["place"], "ST-0486")

    def test_never_silently_switch_the_structure_or_drop_a_door(self):
        self.assertRaisesRegex(ValueError, "register", link, EXAMPLE, {}, {})
        self.assertRaisesRegex(
            ValueError,
            "structure",
            link,
            EXAMPLE,
            {**REGISTER, "Door-A": ("ST-0516", "Shop")},
            {},
        )
        for doors in (
            [],
            PILOT["doors"] * 2,
            [[4, "Door-A", "Somewhere", 12, 5, "Shop"]],
        ):
            with self.assertRaisesRegex(ValueError, "mobility"):
                link(EXAMPLE, REGISTER, {"ST-0516": {**PILOT, "doors": doors}})

    def test_cli_rejects_an_unrelated_index_before_loading_the_study(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(__file__).with_name("access_links.py")),
                str(Path(__file__).resolve().parents[1] / "data/atlas.json"),
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("G2 locations", result.stderr)


if __name__ == "__main__":
    unittest.main()
