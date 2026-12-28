"""Cross-check the drawing package after copying it away from its sources."""

from pathlib import Path
import sys
import hashlib
import unittest
import json
import tempfile

import numpy as np
from osgeo import ogr
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import map_linework as chart  # noqa: E402
import map_shores as shore  # noqa: E402
import study_catalog as source  # noqa: E402


class Drawing(unittest.TestCase):
    def test_new_building_register_is_on_land(self):
        with (
            ogr.Open(str(FOLDER / "chart.gpkg")) as chart_db,
            ogr.Open(str(ROOT / "data/addresses/addresses.gpkg")) as db,
        ):
            land = sh.union_all(shore.read(chart_db, "islands")[1])
            sh.prepare(land)
            for name in ("doors", "structures"):
                with self.subTest(layer=name):
                    layer = db.GetLayerByName(name)
                    self.assertEqual(
                        layer.GetSpatialRef().GetAuthorityCode(None), "32744"
                    )
                    parts = sh.from_wkb(
                        [bytes(f.geometry().ExportToWkb()) for f in layer]
                    )
                    self.assertEqual(int((~sh.covers(land, parts)).sum()), 0)

    def test_coastal_join_keeps_inland_segment(self):
        coast = {"island": sh.box(0, 0, 1500, 1800)}
        source_line = sh.LineString([(10, 170), (1500, 1670)])
        arcs = chart.join_coast(
            coast, [(3, "unit", source_line)], {}, {"rings": {"island": {}}}
        )
        path = arcs[0][2]
        self.assertEqual(path.coords[0], (0, 170))
        self.assertLess(path.distance(source_line.interpolate(45)), 1e-6)

    def test_existing_directory_untouched(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            file = folder / "chart.gpkg"
            file.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                chart.build(folder)
            self.assertEqual(file.read_bytes(), b"keep")

    def test_footpaths_have_their_own_symbol_even_in_cities(self):
        html = (FOLDER / "Linework.html").read_text()
        payload = json.loads(
            html.split('<script id="data" type="application/json">')[1].split(
                "</script>"
            )[0]
        )
        for version in payload["maps"]:
            lines = version["roads"]
            self.assertEqual(lines["trail"].count("M"), 585)
            self.assertEqual(lines["street"].count("M"), 128)
            self.assertEqual(sum(v.count("M") for v in lines.values()), 1272)

    def test_companion_map_keeps_scenario_records(self):
        def read_payload(folder):
            html = (folder / "Simulations.html").read_text()
            return json.loads(
                html.split('<script id="data" type="application/json">')[1].split(
                    "</script>"
                )[0]
            )

        src = read_payload(ROOT / "data/current")
        map_data = read_payload(FOLDER)
        # Permitted differences are the four painted SVG groups only.
        for key in ("coast", "lakes", "roads", "streams"):
            a, b = src.pop(key), map_data.pop(key)
            self.assertNotEqual(a, b)
            if isinstance(a, str):
                self.assertEqual(a.count("Z"), b.count("Z"))
                self.assertGreater(len(b), len(a) * 10)
            else:
                self.assertEqual([k.count("M") for k in a], [k.count("M") for k in b])
                if key == "roads":
                    self.assertEqual(a[-1], b[-1])
        self.assertEqual(map_data, src)
        with ogr.Open(str(FOLDER / "chart.gpkg")) as db:
            land = shore.read(db, "islands")[1]
            from osgeo import gdal

            with gdal.Open(str(ROOT / "data/national/elevation_100m.tif")) as dem:
                gt = gdal.InvGeoTransform(dem.GetGeoTransform())
            # Every drawn coastline vertex should land within one metre of its
            # true position in the original 100 m study grid.
            coast = read_payload(FOLDER)["coast"]
            observed = np.fromstring(
                coast.replace("M", " ").replace("Z", " ").replace(",", " "), sep=" "
            ).reshape(-1, 2)
            lon, lat = shore.FROM_UTM(*sh.get_coordinates(land).T)
            expected = np.column_stack([gt[0] + lon * gt[1], gt[3] + lat * gt[5]])
            np.testing.assert_allclose(observed, expected, atol=0.0051, rtol=0)

    def test_export(self):
        folder = FOLDER
        self.assertEqual(source.verify(ROOT / "data/current"), 7)
        stats = json.loads((folder / "audit.json").read_text())
        self.assertEqual(stats["parent"], "2026.7")
        for key, digest in stats["inputs"].items():
            with (ROOT / key).open("rb") as stream:
                self.assertEqual(
                    hashlib.file_digest(stream, "sha256").hexdigest(), digest
                )
        self.assertEqual(stats["shores"]["changed_relations"], 0)
        self.assertEqual(stats["shores"]["checked"]["boundaries"], 128)
        self.assertEqual(stats["shores"]["checked"]["mapped_roads"], 1272)
        with (
            ogr.Open(str(folder / "chart.gpkg")) as db,
            ogr.Open(str(ROOT / "data/current/solmara.gpkg")) as src,
        ):
            self.assertEqual(db.GetLayerCount(), 8)
            for name, count in {
                "islands": 3,
                "lakes": 2,
                "rivers": 332,
                "roads": 1272,
                "places": 415,
                "contours": 192,
                "boundaries": 128,
                "crossings": 173,
            }.items():
                layer = db.GetLayerByName(name)
                self.assertEqual(layer.GetFeatureCount(), count, name)
                self.assertEqual(
                    layer.GetSpatialRef().GetAuthorityCode(None), "32744", name
                )
                rows, geoms = shore.read(db, name)
                self.assertTrue(sh.is_valid(geoms).all(), name)
                self.assertFalse(sh.is_empty(geoms).any(), name)
                self.assertEqual(len(set(r["id"] for r in rows)), count)
            land = sh.MultiPolygon(list(shore.read(db, "islands")[1]))
            self.assertTrue(land.is_valid)
            sh.prepare(land)
            for key in ["places", "contours"]:
                self.assertTrue(sh.covers(land, shore.read(db, key)[1]).all())
            self.assertTrue(
                sh.is_simple(sh.multilinestrings(shore.read(db, "contours")[1]))
            )
            for src_name, refined, key, mask in [
                ("places", "places", "place_id", None),
                ("net_crossings", "crossings", "id", None),
                ("water_reaches", "rivers", "reach_id", "river"),
                ("net_edges", "roads", "id", None),
            ]:
                rows, geo = shore.read(db, refined)
                plotted = {r["id"]: g for r, g in zip(rows, geo)}
                records, values = shore.read(src, src_name)
                for record, g in zip(records, values):
                    if mask and record["kind"] != mask:
                        continue
                    other = plotted[record[key]]
                    for end in (0, -1):
                        self.assertTrue(
                            np.allclose(
                                other.coords[end], g.coords[end], rtol=0, atol=0.00001
                            )
                        )
            _, houses = shore.read(src, "buildings", False)
            self.assertTrue(sh.covers(land, houses).all())
            self.assertTrue(
                sh.covers(land, shore.read(src, "residential_points", False)[1]).all()
            )
            coast = sh.MultiPolygon(
                [sh.Polygon(k.exterior) for k in shore.read(db, "islands")[1]]
            ).boundary
            arcs = shore.read(db, "boundaries")[1]
            tips, degree = np.unique(
                np.vstack([sh.get_coordinates(sh.get_point(arcs, i)) for i in (0, -1)]),
                return_counts=True,
                axis=0,
            )
            self.assertEqual(sum(degree == 1), 61)
            self.assertTrue(sh.covers(coast, sh.points(tips[degree == 1])).all())
        self.assertEqual(
            hashlib.sha256((folder / "chart.gpkg").read_bytes()).hexdigest(),
            stats["gpkg_sha256"],
        )


if __name__ == "__main__":
    FOLDER = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else ROOT / "data/cartography"
    unittest.main()
