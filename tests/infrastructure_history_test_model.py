"""Information available on the day, and the same day after a correction."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import infrastructure_history_model as model  # noqa: E402


def row(key, start, recorded, **options):
    return model.change(
        key, "HC-001", "power", "off", start, recorded, "Test", **options
    )


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, cls.sources = model.inputs(ROOT / "data")

    def test_p2(self):
        self.assertEqual(len(self.sites), 2393)
        self.assertEqual(self.sites["HC-001"]["connection"], "fixed")
        self.assertEqual(self.sources["E-005"]["site_id"], "SC-006")
        self.assertEqual(self.sources["E-157"]["phase"], "scenario")
        self.assertEqual(
            sum(bool(s.get("opening_year")) for s in self.sites.values()), 261
        )

    def test_revision_and_late_record(self):
        a, b, c, d = (f"2025-02-1{i}" for i in range(1, 5))
        rows = [
            row("K1", a, b),
            row("K2", a, c, replaces="K1"),
            row("K3", b, d),
            row("K4", b, b, kind="event"),
        ]
        model.validate(rows, self.sites, self.sources)

        def keys(on, known):
            return sorted(r["key"] for r in model.visible(rows[::-1], on, known))

        self.assertEqual(keys(a, a), [])
        self.assertEqual(keys(a, b), ["K1"])
        self.assertEqual(keys(a, d), ["K2"])
        self.assertEqual(keys(b, b), ["K1", "K4"])
        self.assertEqual(keys(c, c), ["K2"])
        self.assertEqual(keys(c, d), ["K3"])
        self.assertEqual(
            sorted(r["key"] for r in model.ledger(rows, c, d)), ["K2", "K3", "K4"]
        )

    def test_expiry_never_restores_prior_state(self):
        a, b, c = "2025-02-11", "2025-02-12", "2025-02-13"
        rows = [row("K1", a, a), row("K2", b, b, end=c)]
        self.assertEqual(model.visible(rows, b, b), [rows[1]])
        self.assertEqual(model.visible(rows, c, c), [])

    def test_invalid_facts(self):
        a, b, c = "2025-02-11", "2025-02-12", "2025-02-13"
        original = row("A", a, a)
        for bad in [
            original,
            row("B", a, a),
            row("B", b, b, end=a),
            row("B", b, c, replaces="A"),
            row("B", a, b, replaces="C"),
            row("B", "2025-02-30", c),
            row("B", b, c, source="E-005", basis="source"),
            row("B", b, b, source="E-999"),
            dict(original, key="B", site="unknown"),
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                model.validate([original, bad], self.sites, self.sources)
        with self.assertRaises(ValueError):
            model.validate(
                [original, row("B", a, b, replaces="A"), row("C", a, c, replaces="A")],
                self.sites,
                self.sources,
            )


if __name__ == "__main__":
    unittest.main()
