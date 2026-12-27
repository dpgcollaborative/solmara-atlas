"""Read the nine authored January accounts and their actual G2 homes."""

import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from journey_cost_households import households  # noqa: E402


class January(unittest.TestCase):
    def test_registered_homes_and_monthly_controls(self):
        rows = households(ROOT)
        identity = ("name", "place", "door")
        funds = ("opening", "cash", "income", "spending", "end", "transport")
        for i, row in enumerate(rows, 1):
            self.assertEqual(set(row), {"id", *identity, *funds})
            self.assertEqual(row["id"], f"HH-{i:07d}")
        self.assertEqual(
            [tuple(row[k] for k in identity) for row in rows],
            [
                ("Corgan", "ST-0516", "D-0516-10584"),
                ("Salvane", "ST-0325", "D-0325-08725"),
                ("Tellen (Pyr)", "ST-0739", "D-0739-16230"),
                ("Santos", "ST-0516", "D-0516-10802"),
                ("Rask", "ST-0271", "D-0271-07796"),
                ("Tellen (Navaro)", "ST-0649", "D-0649-14504"),
                ("Peravel", "ST-0516", "D-0516-10571"),
                ("Aldaven", "ST-0516", "D-0516-11541"),
                ("Venn", "ST-0238", "D-0238-07070"),
            ],
        )
        # HOUSEHOLD-ECONOMY.md, opening cash from resources and transport from budgets.
        self.assertEqual(
            [tuple(row[k] for k in funds) for row in rows],
            [
                (1950, 650, 11000, 11250, 1700, 600),
                (950, 350, 7150, 7510, 590, 720),
                (600, 600, 3400, 3220, 780, 360),
                (12000, 600, 6300, 5200, 13100, 450),
                (7200, 1200, 15500, 11130, 11570, 1220),
                (9200, 400, 13800, 12910, 10090, 840),
                (4600, 1100, 3300, 5150, 2750, 320),
                (45900, 1900, 37600, 26300, 57200, 3200),
                (36000, 1200, 31000, 18000, 49000, 2100),
            ],
        )

    def changed(self, file, old, new):
        path = ROOT / "data/country" / file
        text = path.read_text()
        self.assertIn(old, text)
        original = Path.open

        def substitute(self, *args, **kwargs):
            if self == path:
                return io.StringIO(text.replace(old, new, 1))
            return original(self, *args, **kwargs)

        with patch.object(Path, "open", substitute):
            return households(ROOT)

    def test_no_cash_inference(self):
        row = self.changed("resources.csv", ",650,MCB,", ",,MCB,")[0]
        self.assertIsNone(row["cash"])
        self.assertEqual(row["opening"], 1950)

    def test_reject_unbalanced_or_misattributed_data(self):
        for file, old, new, message in [
            ("resources.csv", ",650,MCB,", ",651,MCB,", "opening"),
            ("livelihoods.csv", "11400,8600", "11400,8599", "closing"),
            ("budgets.csv", ",360,480,", ",720,480,", "closing"),
            ("livelihoods.csv", "L-004,", "L-003,", "duplicate"),
            ("households.csv", "HH-0000003,ST-0739", "HH-0000003,ST-0649", "home"),
        ]:
            with self.subTest(file=file), self.assertRaisesRegex(ValueError, message):
                self.changed(file, old, new)


if __name__ == "__main__":
    unittest.main()
