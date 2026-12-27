"""Reproduce the sealed field studies, then move only the weighted origins to G2."""

from contextlib import closing
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from osgeo import ogr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import g2_studies as study  # noqa: E402
import national_catalog as nc  # noqa: E402

FIELD = ROOT / "data/field"
GROWTH = ROOT / "data/growth/national/growth.gpkg"
LAYERS = (
    "care_access",
    "care_barriers",
    "care_capacity",
    "care_flows",
    "care_sites",
    "care_steps",
    "current_places",
)


def read(path):
    return json.loads(path.read_text())


class CareStudy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH"))
        self.addCleanup(tmp.cleanup)
        national = Path(tmp.name) / "national"
        national.mkdir()
        for name in ("elevation_100m", "water_100m", "landcover", "visibility"):
            source = ROOT / "data/national" / (name + ".tif")
            shutil.copyfile(source, national / source.name)
        self.package = national / "national.gpkg"
        shutil.copyfile(FIELD / "solmara.gpkg", self.package)
        self.field = Path(tmp.name) / "reference"
        self.field.mkdir()

    def compare_layers(self, changed):
        with (
            closing(nc.read(self.package)) as after,
            closing(nc.read(FIELD / "solmara.gpkg")) as before,
        ):
            for layer in (
                *LAYERS,
                "water_pressure",
                "operational_access",
                "service_readiness",
                "hospital_access",
                "district_supply",
                "model_layers",
                "model_releases",
            ):
                self.assertEqual(
                    list(nc.rows(after, layer)) != list(nc.rows(before, layer)),
                    layer in changed,
                    layer,
                )

    def test_rejects_mismatched_surface(self):
        (self.package.parent / "visibility.tif").write_bytes(b"wrong grid")
        with self.assertRaisesRegex(ValueError, "visibility.tif"):
            study.check_inputs(self.field, self.package.parent)

    def test_rolls_back_if_centre_time_changes(self):
        with ogr.Open(str(self.package)) as db:
            access = [f.items() for f in db.GetLayerByName("care_access")]
        access[0]["served"] += 1
        access[-1]["graph_minutes"] = -1
        with self.assertRaisesRegex(ValueError, "graph_minutes"):
            study.update(self.package, {"care_access": access})
        with ogr.Open(str(self.package)) as db:
            original = next(iter(db.GetLayerByName("care_access")))
            self.assertEqual(original["served"], access[0]["served"] - 1)

    def test_control(self):
        study.build(self.field)
        self.compare_layers(set())
        for topic in ("care", "barriers"):
            for path in (FIELD / "studies" / topic).glob("*.csv"):
                self.assertEqual(
                    nc.sha(path), nc.sha(self.field / path.relative_to(FIELD)), path
                )
        self.assertEqual(
            nc.sha(self.field / "current_places.csv"),
            nc.sha(FIELD / "current_places.csv"),
        )
        for path, key in (
            ("studies/care/summary.json", "results"),
            ("studies/barriers/audit.json", "scenarios"),
        ):
            self.assertEqual(read(self.field / path)[key], read(FIELD / path)[key])
        self.assertEqual(
            read(self.field / "summary.json"),
            read(FIELD / "summary.json") | {"release": "2026.8-G2"},
        )

    def test_g2_doors(self):
        # Independently join G2 to the sealed address IDs, without using the new bake.
        with closing(nc.read(FIELD / "addresses/addresses.gpkg")) as db:
            db.execute("ATTACH ? AS g", (GROWTH.as_uri() + "?mode=ro",))
            db.execute(
                "ATTACH ? AS n", ((FIELD / "solmara.gpkg").as_uri() + "?mode=ro",)
            )
            doors = dict(
                db.execute("""
                SELECT p.id,g.fid FROM doors d
                CROSS JOIN n.residential_points p ON p.address_id=d.source_id AND p.place_id=d.place_id
                CROSS JOIN g.doors g ON g.id=d.id AND g.place_id=p.place_id
                WHERE d.residents>0 AND d.site_id IS NULL
            """)
            )
        self.assertEqual(len(doors), 16326)
        with ogr.Open(str(self.package), 1) as db, ogr.Open(str(GROWTH)) as growth:
            samples = db.GetLayerByName("residential_points")
            points = growth.GetLayerByName("doors")
            db.StartTransaction()
            for row in list(samples):
                point = points.GetFeature(doors[row["id"]])
                row.SetGeometry(point.geometry())
                samples.SetFeature(row)
            db.CommitTransaction()
        study.build(self.field)
        self.compare_layers(set(LAYERS) - {"care_steps"})
        report = read(self.field / "summary.json")
        self.assertNotEqual(
            report["hospital"], read(FIELD / "summary.json")["hospital"]
        )
        self.assertEqual(report["release"], "2026.8-G2")
        self.assertEqual(
            read(self.field / "studies/care/summary.json")["edition"], report["release"]
        )
        with closing(nc.read(self.package)) as db:
            # Compare the exported resident counts with each of the 415 map points.
            with (self.field / "current_places.csv").open(newline="") as stream:
                exported = {
                    row["id"]: (
                        int(row["homes_within_hour"]),
                        int(row["screened_homes"]),
                        int(row["served"]),
                    )
                    for row in csv.DictReader(stream)
                }
            measured = {
                row[0]: row[1:]
                for row in db.execute(
                    "SELECT id,homes_within_hour,screened_homes,served FROM current_places"
                )
            }
            self.assertEqual(len(measured), 415)
            self.assertEqual(exported, measured)
            for key, value in report["hospital"].items():
                self.assertEqual(
                    db.execute(
                        f"SELECT sum({nc.qi(key)}) FROM current_places"
                    ).fetchone()[0],
                    value,
                )
            rows = db.execute("""
                SELECT a.layout,a.scenario,sum(a.residents),sum(a.homes_within_hour),sum(a.served),
                       c.homes_60,c.served,c.maximum_served
                FROM care_access a JOIN care_capacity c USING (layout,scenario)
                GROUP BY a.layout,a.scenario
            """).fetchall()
            self.assertEqual(len(rows), 8)
            for layout, run, residents, homes, served, hour, allocated, maximum in rows:
                self.assertEqual((residents, homes, served), (1318200, hour, allocated))
                self.assertLessEqual(served, maximum)
                flow = db.execute(
                    """
                    SELECT sum(nearest_within_hour),sum(served) FROM care_flows
                    WHERE layout=? AND scenario=?
                """,
                    (layout, run),
                ).fetchone()
                self.assertEqual(flow, (hour, allocated))
            self.assertEqual(
                db.execute("""
                SELECT count(*) FROM current_places p JOIN care_barriers b USING (id)
                WHERE p.homes_within_hour != b.reference OR p.screened_homes != b.screened
                   OR b.screened > b.reference OR b.loss != b.reference-b.screened
            """).fetchone()[0],
                0,
            )
        with self.assertRaises(FileExistsError):
            study.build(self.field)


if __name__ == "__main__":
    unittest.main()
