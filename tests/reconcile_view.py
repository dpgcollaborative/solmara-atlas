"""Test the inputs to the interactive and portable national services view."""

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reconcile_view as view  # noqa: E402


class Viewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = view.payload(ROOT / "data/reference", STAGE)

    def test_after_project_shutdown(self):
        # The single-command build runs after the PyQGIS project exporter.
        from osgeo import gdal
        from climate_project import application
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as work:
            with application(Path(work) / "profile"):
                self.assertGreater(gdal.GetDriverCount(), 0)
        after = view.payload(ROOT / "data/reference", STAGE)
        self.assertEqual(self.img["relief"], after["relief"])

    def test_scenarios(self):
        d = self.img
        self.assertEqual(
            sum(c["rainy-official"][0] for c in d["capacity"].values()), 454790
        )
        self.assertEqual(
            sum(c["rainy-official"][1] for c in d["capacity"].values()), 390626
        )
        self.assertEqual(
            sum(
                c["rainy-official"] == "unknown_only_within60"
                and d["places"][k]["births"]
                or 0
                for k, c in d["counters"].items()
            ),
            1055,
        )
        self.assertEqual(
            d["handoffs"]["HF-002"]["rainy-official"]["civil_id"], "PS-002"
        )

    def test_country(self):
        d = self.img
        self.assertEqual(
            [len(d[k]) for k in ["communes", "areas", "places", "sites"]],
            [66, 83, 415, 283],
        )
        self.assertEqual(len(d["years"]["XS"]), 20)
        self.assertEqual(sum(bool(r["refers_to"]) for r in d["sites"].values()), 260)
        self.assertEqual(sum(r["status"] == "review" for r in d["sites"].values()), 29)
        self.assertEqual(
            sum(r["position"] == "centre" for r in d["sites"].values()), 257
        )

    def test_rollups(self):
        d = self.img
        for code, area in d["areas"].items():
            children = [r for k, r in d["places"].items() if code in r["parents"]]
            for key in (
                "residents",
                "male",
                "female",
                "age0_4",
                "births",
                "registered_by_one",
                "under5_registered",
            ):
                self.assertEqual(sum(r[key] for r in children), area[key], (code, key))
            self.assertEqual(
                sum(sum(row) for row in d["pyramids"][code]), area["residents"]
            )
        for k, r in d["places"].items():
            self.assertEqual(sum(sum(row) for row in d["pyramids"][k]), r["residents"])
            self.assertEqual(len(d["reach"][k]), 16)
        self.assertEqual(d["areas"]["XS-040204"]["age0_4"], 19884)
        self.assertEqual(d["areas"]["XS-040204"]["p1_u5"], 19143)
        self.assertEqual(
            sum(row["hospitals-rainy-official"][0] for row in d["reach"].values()),
            845416,
        )
        self.assertEqual(
            sum(row["hospitals-rainy-plus15"][0] for row in d["reach"].values()), 773729
        )


if __name__ == "__main__":
    STAGE = Path(sys.argv.pop(1))
    unittest.main()
