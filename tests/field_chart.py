"""Audit the field chart, including the two self-contained viewer payloads."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from osgeo import ogr
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import field_chart as chart  # noqa: E402
from map_shores import read  # noqa: E402
from map_view import path, study_paths  # noqa: E402
import national_catalog as nc  # noqa: E402
import site_market  # noqa: E402

OLD = ROOT / "data/cartography"


def data(html):
    return json.loads(
        html.read_text()
        .split('<script id="data" type="application/json">')[1]
        .split("</script>")[0]
    )


def roads(package, name):
    with ogr.Open(str(package)) as db:
        return {r["id"]: g for r, g in zip(*read(db, name), strict=True)}


class FieldChart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.field = Path(work.name)
        for file in ("solmara.gpkg", "Simulations.html"):
            shutil.copyfile(FIELD / file, cls.field / file)
        cls.out = cls.field / "cartography"
        cls.patch = site_market.replacement()
        cls.old = roads(ROOT / "data/current/solmara.gpkg", "net_edges")
        cls.audit = chart.build(cls.field)
        cls.graph = roads(cls.field / "solmara.gpkg", "net_edges")
        cls.drawing = roads(cls.out / "chart.gpkg", "roads")

    def test_only_market_roads_changed(self):
        old = roads(OLD / "chart.gpkg", "roads")
        self.assertEqual(self.graph.keys(), self.drawing.keys())
        self.assertEqual(old.keys() - self.drawing.keys(), self.patch.remove_edges)
        self.assertEqual(self.drawing.keys() - old.keys(), self.patch.edges.keys())
        for key, g in self.drawing.items():
            if key in old:
                self.assertEqual(g, old[key], key)
            else:
                self.assertTrue(g.equals_exact(self.graph[key], 1e-5), key)
        with ogr.Open(str(self.field / "solmara.gpkg")) as db:
            buildings = sh.STRtree(read(db, "buildings", False)[1])
            ring = read(db, "market_perimeter", False)[1][0]
        self.assertTrue(
            sh.union_all(
                [
                    g
                    for r, g in self.patch.edges.values()
                    if r["name"] == "Market Square"
                ]
            ).equals(ring)
        )
        with ogr.Open(str(self.out / "chart.gpkg")) as db:
            rivers = sh.STRtree(read(db, "rivers", False)[1])
        for k, g in self.drawing.items():
            for i in buildings.query(g, predicate="intersects"):
                self.assertIn(k, self.patch.edges)
                self.assertEqual(self.patch.edges[k][0]["kind"], "approach")
                self.assertLess(
                    g.intersection(buildings.geometries[i]).hausdorff_distance(
                        sh.get_point(g, 0)
                    ),
                    1e-6,
                )
            if k in self.patch.edges:
                for i in rivers.query(g, predicate="intersects"):
                    self.assertLess(
                        g.intersection(rivers.geometries[i]).distance(
                            sh.get_point(g, 0)
                        ),
                        0.01,
                    )

    def test_compare_two_drawings_of_the_new_network(self):
        view = self.out / "Linework.html"
        self.assertIn("2026.8", view.read_text())
        for mapping in data(view)["maps"]:
            lines = mapping["roads"]
            self.assertEqual(sum(v.count("M") for v in lines.values()), 1280)
            for row, g in self.patch.edges.values():
                if row["name"] == "Market Square":
                    self.assertIn(path(g), lines["local road"])
            for key in self.patch.remove_edges:
                self.assertNotIn(path(self.old[key]), "".join(lines.values()))

    def test_simulation_keeps_numerical_inputs_and_ferries(self):
        raw = data(self.field / "Simulations.html")
        output = self.out / "Simulations.html"
        shown = data(output)
        self.assertEqual(shown["release"], "2026.8")
        self.assertNotIn("original 2026.7 inputs", output.read_text())
        with ogr.Open(str(self.out / "chart.gpkg")) as db:
            expected = study_paths(db)
        expected["roads"].append(raw["roads"][-1])
        self.assertEqual(shown, raw | expected)

    def test_qgis_keeps_ring_visible_and_portable(self):
        with ZipFile(self.out / "Chart.qgz") as archive:
            xml = ET.fromstring(
                archive.read(next(n for n in archive.namelist() if n.endswith(".qgs")))
            )
        # QGIS also writes a source-less annotation canvas.
        sources = {s.text for s in xml.findall(".//maplayer/datasource")}
        self.assertEqual(len(sources), 8)
        self.assertTrue(all(s.startswith("./chart.gpkg|layername=") for s in sources))
        rules = [
            r for r in xml.findall(".//rule") if "Market Square" in r.get("filter", "")
        ]
        self.assertEqual(len(rules), 2)
        self.assertTrue(any("scalemaxdenom" not in r.attrib for r in rules))

    def test_audit_and_refusal_to_overwrite(self):
        self.assertEqual(self.audit["parent"], "2026.8")
        self.assertEqual(self.audit["gpkg_sha256"], nc.sha(self.out / "chart.gpkg"))
        self.assertEqual(len(nc.check_files(self.out)), 5)
        with self.assertRaises(FileExistsError):
            chart.build(self.field)


if __name__ == "__main__":
    FIELD = Path(sys.argv.pop(1))
    unittest.main()
