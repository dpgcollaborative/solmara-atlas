"""Check temporary staging geometry against the actual permanent address layers."""

from pathlib import Path
import sqlite3
import sys
import unittest

import numpy as np
from osgeo import gdal, ogr
import shapely as s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from address_build import Atlas, SOURCE, geom, mask, projected, rows, sample  # noqa: E402
from address_sites import layout, sites  # noqa: E402


class Sites(unittest.TestCase):
    def check_layout(self, outline, path, slots):
        self.assertTrue(outline.is_valid and path.is_simple)
        self.assertTrue(outline.contains(s.Point(path.coords[-1])))
        kinds = [k for k, _ in slots]
        self.assertEqual(kinds.count("water"), 1)
        self.assertEqual(kinds.count("wash"), 1)
        self.assertIn("tarp", kinds)
        self.assertIn("tent", kinds)
        for i, (kind, ring) in enumerate(slots):
            self.assertTrue(outline.contains(ring))
            self.assertAlmostEqual(
                ring.area, dict(water=9, wash=12, tent=16, tarp=20)[kind]
            )
            corners = list(ring.exterior.coords)
            self.assertEqual(len(corners), 5)
            front = s.LineString(corners[:2])
            self.assertAlmostEqual(front.length, 3 if kind in ("water", "wash") else 4)
            self.assertGreaterEqual(ring.distance(path), 1.99)
            self.assertAlmostEqual(front.centroid.distance(path), ring.distance(path))
            for _, other in slots[:i]:
                self.assertGreaterEqual(ring.distance(other), 2.99)

    def test_pads_face_both_sides_of_spine(self):
        for count in (2, 5, 12):
            outline, path, slots = layout(count)
            self.assertEqual(count + 2, len(slots))
            self.check_layout(outline, path, slots)

    def test_sites_in_clear_ground(self):
        gdal.UseExceptions()
        ogr.UseExceptions()
        source = sqlite3.connect(f"file:{SOURCE}?mode=ro", uri=True)
        self.addCleanup(source.close)
        db = sqlite3.connect(
            f"file:{ROOT}/data/addresses/addresses.gpkg?mode=ro", uri=True
        )
        self.addCleanup(db.close)
        db.row_factory = source.row_factory = sqlite3.Row
        atlas = Atlas(source)
        places = {p["place_id"]: p for p, _ in projected(source, "places")}
        results = list(sites(db, atlas))
        self.assertEqual(
            {r["place_id"] for r in results},
            {
                "ST-0907",
                "ST-0904",
                "ST-0739",
                "ST-0649",
                "ST-0516",
                "ST-0012",
                "LC-020203-02",
                "LC-040102-02",
                "LC-010202-01",
            },
        )
        self.assertEqual(len(results), 9)
        self.assertEqual(len({places[r["place_id"]]["zone"] for r in results}), 9)
        counts = {
            r["place_id"]: sum(k == "tarp" for k, _ in r["slots"]) for r in results
        }
        self.assertGreater(counts["ST-0904"] / 3, counts["ST-0649"] / 12)
        for r in results:
            key = r["place_id"]
            with self.subTest(place=key):
                outline, path, slots = r["outline"], r["path"], r["slots"]
                self.check_layout(outline, path, slots)
                _, clear, _, _ = mask(
                    atlas, places[key], atlas.zones[key]["residential"]
                )
                self.assertTrue(clear.covers(outline.union(path)))
                probes = s.segmentize(outline.exterior, 5)
                grades = 100 * np.tan(np.radians(sample(atlas.slope, probes)))
                self.assertTrue((grades < 12).all())
                if outline.distance(atlas.coast) < 300:
                    self.assertTrue((sample(atlas.elevation, probes) >= 10).all())
                self.assertFalse(atlas.streams.within(outline.buffer(150)))
                self.assertTrue(
                    atlas.admin[places[key]["commune_code"]].covers(outline)
                )
                lanes = [
                    geom(row["geom"])
                    for row in rows(db, "lanes", key)
                    if row["kind"] in ("lane", "path", "steps")
                ]
                self.assertLess(
                    min(s.Point(path.coords[0]).distance(g) for g in lanes), 1e-6
                )
                print(key, len(slots) - 2, "shelters", round(max(grades), 2), "% grade")
        # A neighbouring settlement's walk or lot can also reach the site.
        pads = s.union_all([g for r in results for _, g in r["slots"]])
        footprint = s.union_all([r["outline"] for r in results])
        access = s.union_all([r["path"] for r in results])
        for table, area in [
            ("lots", footprint.union(access)),
            ("walks", pads),
            ("lanes", footprint),
            ("landmarks", footprint),
        ]:
            s.prepare(area)
            self.assertFalse(
                any(area.intersects(geom(r["geom"])) for r in rows(db, table)), table
            )
        self.assertFalse(
            any(footprint.intersects(g) for _, g in projected(source, "services"))
        )


if __name__ == "__main__":
    unittest.main()
