"""Audit a rebuilt climate companion against its staged national geography."""

from collections import defaultdict
from contextlib import closing
import csv
import json
import runpy
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from zipfile import ZipFile

import networkx as nx
from osgeo import gdal, ogr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_climate as climate  # noqa: E402

SOURCE = ROOT / "data/climate"
gdal.UseExceptions()


def rows(file):
    with file.open(newline="") as stream:
        return list(csv.DictReader(stream))


class Review(unittest.TestCase):
    def test_partial_or_mismatched_review_rejected(self):
        raw = rows(SOURCE / "terrain_review.csv")
        with self.assertRaisesRegex(ValueError, "terrace"):
            climate.dispositions(raw, [])
        with self.assertRaisesRegex(ValueError, "terrace"):
            climate.dispositions(raw, raw + [raw[-1]])


class Companion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.root = Path(work.name)
        for key in ("solmara.gpkg", "summary.json", "terraces/terraces.csv"):
            (cls.root / key).parent.mkdir(exist_ok=True)
            shutil.copyfile(FIELD / key, cls.root / key)
        cls.out = cls.root / "climate"
        cls.result = climate.build(cls.root)
        cls.source = sqlite3.connect(
            (cls.root / "solmara.gpkg").as_uri() + "?mode=ro", uri=True
        )
        cls.addClassCleanup(cls.source.close)

    def test_integrity_edition_and_grid(self):
        with self.assertRaises(FileExistsError):
            climate.build(self.root)
        self.assertGreater(climate.verify(self.root), 40)
        cat = json.loads((self.out / "catalog.json").read_text())
        self.assertEqual(
            (cat["edition"], cat["parent"], cat["occupancy"]),
            ("2026.8-C2", "2026.8", "2026.8-A3"),
        )
        for name in cat["grids"]:
            with (
                gdal.Open(str(self.out / name)) as new,
                gdal.Open(str(SOURCE / name)) as old,
            ):
                self.assertEqual(new.GetMetadataItem("edition"), cat["edition"])
                self.assertEqual(
                    new.ReadAsArray().tobytes(), old.ReadAsArray().tobytes()
                )
        export = runpy.run_path(str(self.out / "climate_grid.py"))["build"]
        export(self.out, "ssp245_2040", "dry_mm", self.root / "check.tif")
        with (
            gdal.Open(str(self.root / "check.tif")) as check,
            gdal.Open(str(self.out / "projections/ssp245_2040_dry_mm.tif")) as expected,
        ):
            self.assertEqual(check.GetMetadataItem("edition"), cat["edition"])
            self.assertEqual(
                check.ReadAsArray().tobytes(), expected.ReadAsArray().tobytes()
            )
        for name in (
            "monthly.csv",
            "history.csv.gz",
            "coast/home_cells.csv",
            "storms/crossings.csv",
        ):
            self.assertEqual(
                (self.out / name).read_bytes(), (SOURCE / name).read_bytes()
            )
        with closing(sqlite3.connect(self.out / "climate.gpkg")) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_all_terrain_flags_link_to_real_pads(self):
        rows_before = rows(SOURCE / "terrain_review.csv")
        pads = {p["building_id"]: p for p in rows(self.root / "terraces/terraces.csv")}
        after = rows(self.out / "terrain_review.csv")
        self.assertEqual(len(after), 26)
        for original, r in zip(rows_before, after, strict=True):
            self.assertEqual({k: r[k] for k in original}, original)
            pad = pads.pop(r["building_id"])
            self.assertEqual(r["disposition"], "terraced_pad")
            for key in (
                "parcel_id",
                "door_id",
                "walk_id",
                "after_pct",
                "pad_m",
                "steps",
            ):
                self.assertEqual(r[key], pad[key])
        self.assertFalse(pads)

    def test_services_follow_incident_edges_in_csv_and_gis(self):
        with closing(sqlite3.connect(self.out / "climate.gpkg")) as db:
            gis = {
                r[0]: r[1:]
                for r in db.execute(
                    "SELECT service_id,edge_classes,dry_vehicle,rainy_vehicle,screened_1m FROM service_sites"
                )
            }
        sites = rows(self.out / "service_sites.csv")
        self.assertEqual(len(sites), 70)
        for s in sites:
            records = self.source.execute(
                "SELECT e.class,e.dry_vehicle,e.rainy_vehicle FROM net_stops s JOIN net_edges e ON s.node_id IN (e.from_node,e.to_node) WHERE s.id=?",
                (s["service_id"],),
            ).fetchall()
            classes, dry, rainy = zip(*records)
            status = (
                " | ".join(sorted(set(classes))),
                max(dry),
                max(rainy),
                int(s["screened_1m"]),
            )
            self.assertEqual(status, gis[s["service_id"]])
            self.assertEqual(
                (s["edge_classes"], int(s["dry_vehicle"]), int(s["rainy_vehicle"])),
                status[:3],
            )

    def test_market_atm_relocated_and_rescreened(self):
        with (
            ogr.Open(str(self.root / "solmara.gpkg")) as src,
            ogr.Open(str(self.out / "climate.gpkg")) as dst,
        ):
            stop = next(
                f for f in src.GetLayerByName("net_stops") if f["id"] == "AT-002"
            )
            marker = next(
                f
                for f in dst.GetLayerByName("service_sites")
                if f["service_id"] == "AT-002"
            )
            self.assertEqual(
                stop.geometry().GetPoint_2D(), marker.geometry().GetPoint_2D()
            )
            row = next(
                r
                for r in rows(self.out / "service_sites.csv")
                if r["service_id"] == "AT-002"
            )
            self.assertEqual(
                (float(row["longitude"]), float(row["latitude"])),
                marker.geometry().GetPoint_2D(),
            )
        evidence = json.loads((self.out / "coast/summary.json").read_text())[
            "service_check"
        ]
        self.assertEqual(evidence["cases"], 350)
        self.assertEqual(evidence["changed_cells"], ["AT-002"])
        self.assertEqual(evidence["changed_flags"], 0)

    def test_paired_storm_routes_in_tables_viewer_and_qgis(self):
        text = (self.out / "Climate.html").read_text()
        payload = json.loads(
            text.split('<script id="data" type="application/json">')[1].split(
                "</script>"
            )[0]
        )
        self.assertIn("2026.8-C2", text)
        self.assertNotEqual(
            payload["places"]["ST-0516"]["xy"], payload["places"]["ST-0516"]["stop"]
        )
        roads = self.source.execute(
            "SELECT count(*) FROM net_edges WHERE class IN ('main road','causeway') OR name='Market Square'"
        ).fetchone()[0]
        self.assertEqual(payload["roads"].count("M"), roads)
        storms = json.loads((self.out / "storms/summary.json").read_text())
        self.assertEqual(storms, payload["storms"])
        trips = defaultdict(list)
        for row in rows(self.out / "storms/hospital.csv"):
            trips[row["scenario"]].append(row)
        self.assertEqual(len(trips), 8)
        with ogr.Open(str(self.root / "solmara.gpkg")) as db:
            starts = {
                f["id"]: f.geometry().GetPoint_2D(0)
                for f in db.GetLayerByName("net_stops")
                if f["kind"] == "place"
            }
        stops = dict(self.source.execute("SELECT id,node_id FROM net_stops"))
        crossings = dict(self.source.execute("SELECT id,node_id FROM net_crossings"))
        hospitals = [
            stops[k] for k in ("HF-001", "HF-002", "HF-003", "HF-004", "HF-008")
        ]
        baseline = {}
        for case, report in storms["hospital"].items():
            graph = nx.Graph()
            blocked = {crossings[k] for k in report["paused"] if k in crossings}
            for a, b, minutes in self.source.execute(
                "SELECT from_node,to_node,rainy_mixed_min FROM net_edges WHERE ferry_id IS NULL AND rainy_mixed_min IS NOT NULL"
            ):
                if not blocked.intersection((a, b)):
                    graph.add_edge(
                        a,
                        b,
                        weight=min(
                            minutes,
                            graph.get_edge_data(a, b, {}).get("weight", minutes),
                        ),
                    )
            times = nx.multi_source_dijkstra_path_length(graph, hospitals)
            if report["increase_pct"] == 0:
                baseline[report["policy"]] = set(times)
            self.assertEqual(len(trips[case]), 415)
            for trip in trips[case]:
                key = trip["place_id"]
                self.assertEqual((float(trip["lon"]), float(trip["lat"])), starts[key])
                node = stops[key]
                minutes = times.get(node)
                if minutes is not None:
                    self.assertAlmostEqual(float(trip["minutes"]), minutes)
                else:
                    self.assertEqual(trip["minutes"], "")
                self.assertEqual(
                    trip["status"], "unreachable" if minutes is None else "reachable"
                )
                self.assertEqual(
                    int(trip["newly_unreachable"]),
                    int(node in baseline[report["policy"]] and node not in times),
                )
                self.assertEqual(
                    payload["places"][key]["trips"][case],
                    None if minutes is None else round(minutes, 2),
                )
        expected = {
            r["place_id"]: int(r["newly_unreachable"]) * int(r["residents"])
            for r in trips["combined_p14"]
        }
        with closing(sqlite3.connect(self.out / "climate.gpkg")) as db:
            self.assertEqual(
                dict(db.execute("SELECT place_id,stranded_14 FROM places")), expected
            )
        with ZipFile(self.out / "Climate.qgz") as archive:
            xml = archive.read(
                next(n for n in archive.namelist() if n.endswith(".qgs"))
            ).decode()
        self.assertIn(f"leaves {sum(expected.values()):,} more residents", xml)


if __name__ == "__main__":
    FIELD = Path(sys.argv.pop(1))
    unittest.main()
