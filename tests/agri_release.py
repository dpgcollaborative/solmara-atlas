"""Verify the integrated agriculture kit and its relocated links."""

import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import agri_release  # noqa: E402

FOLDER = (
    Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "data/agriculture"
)


def rows(name):
    with (FOLDER / name).open() as fp:
        return list(csv.DictReader(fp))


class Kit(unittest.TestCase):
    def test_build(self):
        if not FOLDER.exists():
            agri_release.build(ROOT, FOLDER)
        agri_release.verify(FOLDER)
        with self.assertRaises(FileExistsError):
            agri_release.build(ROOT, FOLDER)
        summary = json.loads((FOLDER / "agriculture.json").read_text())
        self.assertEqual(summary["version"], "2026.8-AG1")
        self.assertEqual(summary["mapped_places"], 14)
        self.assertEqual(summary["snapshot"], "2026-01-01")
        self.assertEqual(len(rows("coverage/places.csv")), 415)
        self.assertEqual(
            sum(int(r["fields"]) for r in rows("coverage/places.csv")), 844
        )
        self.assertEqual(
            sum(int(r["candidates"]) for r in rows("coverage/places.csv")), 707
        )
        self.assertEqual(len(rows("registers/history.csv")), 7)
        self.assertEqual(len(rows("registers/ledger.csv")), 6)
        self.assertEqual(len(rows("registers/review.csv")), 3)
        self.assertEqual(len(rows("registers/claims.csv")), 9)
        self.assertEqual(len(rows("registers/beans.csv")), 3)
        self.assertEqual(len(rows("registers/statements.csv")), 9)
        self.assertEqual(
            {r["statement"] for r in rows("registers/ledger.csv")}
            & {r["statement"] for r in rows("registers/review.csv")},
            set(),
        )
        self.assertEqual(
            len(list((FOLDER / "registry-stack").glob("*/registry.yaml"))), 3
        )
        for doc in ("AGRICULTURE.md", "AGRICULTURE-COVERAGE.md", "AGRICULTURE-LAND.md"):
            for name in agri_release.links(FOLDER / doc):
                self.assertTrue((FOLDER / name).is_file(), name)
        markup = (FOLDER / "index.html").read_text()
        view = json.loads(markup.split('id="source">', 1)[1].split("</script>", 1)[0])
        self.assertEqual(len(view["fields"]), 844)
        self.assertEqual(len(view["places"]), 415)
        self.assertEqual(
            view["chart"],
            "719fb909a15516fd70d9c0755b04534bacc89c377f2b5c90bd3003b072fe4e26",
        )
        self.assertGreater(len(view["intermittent"]), 0)
        self.assertGreater(len(view["rivers"]), 0)
        # A cropped coastline must never produce an artificial stretch of sea at maximum zoom out.
        for axis, key in enumerate(("easting_m", "northing_m")):
            edge = [p[axis] for line in view["coast"] for p in line]
            pts = [float(f[key]) for f in view["fields"].values()]
            self.assertLess(min(edge), min(pts) - 6500)
            self.assertGreater(max(edge), max(pts) + 6500)
        self.assertNotIn("AGRICULTURE_DATA", markup)
        self.assertNotIn("D-0325", markup)
        self.assertNotIn("HH-0000002", markup)
        self.assertNotIn("/Users/", markup)


if __name__ == "__main__":
    unittest.main()
