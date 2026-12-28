"""Verify the offline section distances against the S1 GeoPackage in a built folder."""

from contextlib import closing
import json
from pathlib import Path
import sys
import unittest

import numpy as np
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from hillside import FIELD  # noqa: E402
from map_districts import shapes  # noqa: E402
import national_catalog as nc  # noqa: E402
from place_setting import grid  # noqa: E402
from site_terraces import ground  # noqa: E402

folder = Path(sys.argv.pop(1))


def cards(root):
    page = (root / "index.html").read_text()
    raw = page.split('<script id="data" type="application/json">')[1].split(
        "</script>"
    )[0]
    return {t["building_id"]: t for t in json.loads(raw)["terraces"]}


class Sections(unittest.TestCase):
    def test_open_section(self):
        page = (folder / "index.html").read_text()
        section = page.split("function stairSection(t){")[1].split(
            "function singleTerrace(){"
        )[0]
        self.assertNotIn("roof", section.lower())
        self.assertNotIn("ceiling", section)
        self.assertIn("100 m grid", section)

    def test_outdoor_risers(self):
        page = (folder / "index.html").read_text()
        self.assertEqual(page.count('class="outdoor-riser"'), 1)
        self.assertNotIn(
            "p.slice(1,-1)",
            page.split("function terraces(){")[1].split("function landmarks(){")[0],
        )
        homes = cards(folder)
        with closing(nc.read(folder / "terraces/terraces.gpkg")) as db:
            rows = db.execute("SELECT building_id, geom FROM approaches").fetchall()
        self.assertEqual(len(rows), len(homes))
        total = 0
        for key, blob in rows:
            road = np.asarray(shapes([blob])[0].coords)
            vertical = (np.linalg.norm(np.diff(road[:, :2], axis=0), axis=1) < 1e-6) & (
                np.abs(np.diff(road[:, 2])) > 1e-6
            )
            points = homes[key]["approach"][0]
            markers = [a for a, b in zip(points, points[1:]) if a == b]
            self.assertEqual(len(markers), homes[key]["steps"], key)
            self.assertEqual(markers, road[:-1, :2][vertical].round(3).tolist(), key)
            total += len(markers)
        self.assertEqual(total, 97)

    def test_navigation(self):
        page = (folder / "index.html").read_text()
        self.assertIn(
            '<footer id="more"><div class="links"><a href="Country.html">National overview</a>',
            next(line for line in page.splitlines() if line.startswith("<footer")),
        )

    def test_alignment(self):
        before, after = cards(FIELD), cards(folder)
        self.assertEqual(list(before), list(after))
        elevation = grid("elevation")
        with closing(nc.read(folder / "terraces/terraces.gpkg")) as db:
            rows = db.execute(
                """SELECT building_id,c.geom,b.geom,e.geom,r.geom FROM connections c
                   JOIN breaks b USING(building_id) JOIN platforms e USING(building_id)
                   JOIN platforms r USING(building_id) WHERE e.role='entry' AND r.role='rear'"""
            ).fetchall()
        self.assertEqual(len(rows), 13)
        for key, *blobs in rows:
            step, seam, entry, rear = shapes(blobs)
            design = after[key]["design"]
            self.assertEqual(after[key]["profile_role"], "previous_single_pad")
            axis = sh.LineString(design["axis"])
            self.assertAlmostEqual(axis.length, design["span_m"], delta=0.002)
            self.assertAlmostEqual(
                axis.project(axis.intersection(seam)), design["seam_m"], delta=0.002
            )
            self.assertLess(entry.boundary.distance(sh.Point(axis.coords[0])), 0.002)
            self.assertLess(rear.boundary.distance(sh.Point(axis.coords[-1])), 0.002)
            for (s, z), (x, y, height) in zip(
                design["stairs"], step.coords, strict=True
            ):
                self.assertLess(axis.interpolate(s).distance(sh.Point(x, y)), 0.002)
                self.assertAlmostEqual(z, height, places=4)
            x, z = np.array(design["ground"]).T
            self.assertLess(x[0], 0)
            self.assertGreater(x[-1], axis.length)
            start, end = np.array(axis.coords)
            xy = start + x[:, None] * (end - start) / axis.length
            np.testing.assert_allclose(z, ground(xy, *elevation), atol=0.001, rtol=0)
            for field in ("door", "gate", "approach", "profile", "pad", "house"):
                self.assertEqual(before[key][field], after[key][field])
        for key in before.keys() - {row[0] for row in rows}:
            self.assertEqual(before[key], after[key])


if __name__ == "__main__":
    unittest.main()
