"""Audit the local edition independently of its placement and path algorithms."""

import argparse
from pathlib import Path
import sqlite3
import sys
import unittest

import numpy as np
import shapely as s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from address_model import allocate, frontage, identity, layout, PILOTS  # noqa: E402


class Geometry(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(identity("D", "ST-0516", 24), identity("D", "ST-0516", 24))
        self.assertNotEqual(identity("D", "ST-0516", 24), identity("D", "ST-0516", 25))
        self.assertNotIn("301917", identity("D", "ST-0516", 24))

    def test_reserve_and_capacity(self):
        counts = allocate(12, [1, 3, 7, 9])
        self.assertEqual(sum(counts), 12)
        self.assertTrue(all(counts > 0))
        self.assertGreater(counts[-1], counts[0])
        with self.assertRaises(ValueError):
            allocate(2, [1, 2, 3])

    def test_numbering(self):
        from address_model import numbers

        self.assertEqual(
            numbers(
                [("A", 1, 22), ("A", 1, 10), ("A", -1, 15), ("B", 1, 2)], {("A", "2")}
            ),
            ["6", "4", "1", "2"],
        )

    def test_inherited_door_near_corner(self):
        from address_model import outward_gate

        # The nearest parcel side would take the path along the wall.
        lot = s.box(-1, -5, 28, 30)
        wall = s.box(2, 3, 14, 15)
        door = s.Point(4, 15)
        gate = outward_gate(wall, lot, door)
        self.assertAlmostEqual(lot.boundary.distance(gate), 0)
        self.assertEqual(wall.intersection(s.LineString([door, gate])), door)

    def test_recessed_door(self):
        from address_model import outward_gate

        house = s.box(0, 0, 20, 20).difference(s.box(10, 9, 21, 11))
        door = s.Point(12, 9)
        gate = outward_gate(house, house.buffer(0.7), door)
        path = s.LineString([door, gate])
        self.assertEqual(house.intersection(path), door)

    def test_lot_ids_survive_an_infill_edit(self):
        domain = s.box(0, 0, 400, 410)

        def plan(clear):
            stock, _ = layout("ST-0516", domain, clear, 26, 125, True, False, False)
            return {r[1]: r[6] for r in stock}

        before = plan(domain)
        after = plan(domain.difference(next(iter(before)).centroid.buffer(1)))
        common = before.keys() & after.keys()
        self.assertGreater(len(common), 100)
        self.assertTrue(all(before[k] == after[k] for k in common))

    def test_components(self):
        from address_build import missing_links

        lines = [s.LineString([(0, i), (4, i)]) for i in (0, 15, 20)]
        lines.append(s.LineString([(3, 15), (3, 20)]))
        roads = [s.LineString([(1, 0), (1, 4)])]
        links = missing_links(lines, roads)
        self.assertEqual(len(links), 1)
        self.assertAlmostEqual(links[0][1].y, 15)
        self.assertFalse(missing_links(lines[:1], roads))

    def test_gate(self):
        lot = s.box(0, 0, 20, 30)
        wall = s.box(7, 4, 14, 16)
        door, gate = frontage(wall, lot, s.Point(8, -7))
        self.assertAlmostEqual(door.y, 4)
        self.assertAlmostEqual(gate.y, 0)
        self.assertTrue(lot.covers(s.LineString([door, gate])))

    def test_district(self):
        for key in PILOTS:
            area = s.box(0, 0, 400, 410).difference(s.box(40, 40, 140, 200))
            lots, lanes = layout(
                key,
                area,
                area,
                26,
                125,
                key == "ST-0649",
                key == "ST-0904",
                key == "ST-0739",
            )
            self.assertGreater(len(lots), 45)
            self.assertGreater(len(lanes), 2)
            pads = np.array([r[1] for r in lots])
            self.assertTrue(s.covers(area, pads).all())
            self.assertTrue(s.contains_properly(pads, [r[0] for r in lots]).all())
            self.assertEqual(
                len(s.STRtree(pads).query(pads, predicate="intersects")[0]), len(pads)
            )


def check(directory, pilot):
    source = sqlite3.connect(f"file:{ROOT}/data/current/solmara.gpkg?mode=ro", uri=True)
    db = sqlite3.connect(f"file:{directory}/addresses.gpkg?mode=ro", uri=True)
    assert db.execute("pragma integrity_check").fetchall() == [("ok",)]
    assert not db.execute("pragma foreign_key_check").fetchall()
    controls = {
        p: (h, n)
        for p, h, n in source.execute(
            "select place_id,households,residents from places"
        )
        if not pilot or p in PILOTS
    }
    assert len(controls) == (4 if pilot else 415)
    assert controls == {
        p: (h, n)
        for p, h, n in db.execute(
            "select place_id,sum(households),sum(residents) from doors group by place_id"
        )
    }
    assert not db.execute(
        "select 1 from doors where label like '%Sector %' or label is null or (number is null)!=(number_state!='assigned')"
    ).fetchall()
    old = dict(source.execute("select id,place_id from addresses"))
    assert {k for k, p in old.items() if p in controls} == set(
        x
        for (x,) in db.execute(
            "select source_id from doors where source_id is not null"
        )
    )
    eligible = {
        r[0] for r in source.execute("select address_id from residential_points")
    }
    assert {
        r[0]
        for r in db.execute(
            "select source_id from doors where source_id is not null and residents>0"
        )
    } <= eligible, "Excluded source roofs acquired residents"
    assert not db.execute(
        "select id from doors where residents>0 and (slope_pct is null or slope_pct>25 or elevation_m is null)"
    ).fetchall()
    assert not db.execute(
        "select id from doors where place_id='ST-0516' and exposure like '%Low coast%'"
    ).fetchall(), "Lake Indara is not the ocean"
    assert (
        db.execute(
            "select count(*) from doors where label='6 Orchard Lane' and households=1"
        ).fetchone()[0]
        >= 1
    )
    assert db.execute(
        "select count(*) from structures group by parcel_id having count(*)>1"
    ).fetchone()
    assert (
        db.execute(
            "select count(*) from lanes where place_id='ST-0904' and kind='steps'"
        ).fetchone()[0]
        > 0
    )
    assert not db.execute(
        "select 1 from lanes where place_id='ST-0904' and kind in ('lane','road')"
    ).fetchone()
    assert (
        db.execute(
            "select count(*) from structures where place_id='ST-0649' and use='mixed' and floors>=3"
        ).fetchone()[0]
        > 20
    )
    print("Validated controls and address hierarchy", len(controls))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("directory", type=Path, nargs="?")
    a.add_argument("--pilot", action="store_true")
    args = a.parse_args()
    if args.directory:
        check(args.directory, args.pilot)
    else:
        unittest.main(argv=[sys.argv[0]])
