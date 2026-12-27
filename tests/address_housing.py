"""Audit housing profiles separately from the fixed population and emergency stock."""

import sqlite3
import sys
import unittest
from pathlib import Path
import shapely as s

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from address_build import geom  # noqa: E402


class Housing(unittest.TestCase):
    def test_island_and_inland(self):
        from address_housing import setting

        for zone, sea, z, expected in [
            ("coastal-fishing", 1360, 17, "coastal"),
            ("coastal-fishing", 4593, 654, "highland"),
            ("coastal-fishing", 8863, 45, "farm"),
            ("outer-island", 824, 10, "island"),
            ("remote-highland", 7997, 830, "highland"),
        ]:
            self.assertEqual(setting(zone, sea, z), expected)

    def test_profiles(self):
        from address_housing import profile

        def home(i, where, n=1, use="housing"):
            return profile(str(i), where, use, n, 1973, True)

        for setting in [
            "port",
            "highland",
            "island",
            "farm",
            "coastal",
            "extension",
            "town",
            "city",
            "suburb",
            "irrigated",
        ]:
            records = [home(i, setting) for i in range(1200)]
            self.assertEqual(records[0], home(0, setting))
            self.assertGreater(len({p["roof"] for p in records}), 1)
            for p in records:
                self.assertEqual(p["roof"] == "concrete", p["form"] == "flat")
                self.assertTrue(1973 <= p["roof_year"] <= 2025)
                if p["extension_year"]:
                    self.assertTrue(1973 < p["extension_year"] <= 2025)
                self.assertNotIn(p["kind"], ["tent", "tarp", "core"])
                if p["roof"] == "concrete":
                    self.assertEqual(p["wall"], "masonry")
            self.assertTrue(
                any(p["wall"] == "masonry" and p["roof"] == "metal" for p in records)
            )
        self.assertEqual(home(1, "city", 7)["kind"], "apartments")
        for key, material in [
            ("10584", "metal"),
            ("10571", "tile"),
            ("134805", "tile"),
        ]:
            p = profile("B-0516-" + key, "town", "housing", 1, 1980, False)
            self.assertEqual((p["roof"], p["wall"]), (material, "masonry"))
        self.assertEqual(
            profile("low", "city", "housing", 2, 1980, False, flats=6)["kind"],
            "apartments",
        )
        self.assertEqual(home(1, "town", 2, "mixed")["kind"], "shop-house")
        self.assertEqual(home(2, "town", 1, "market")["roof"], "tile")
        self.assertNotIn(home(3, "city", 1, "office")["roof"], ["thatch"])


def audit(folder):
    db = sqlite3.connect(
        (folder / "housing.gpkg").resolve().as_uri() + "?mode=ro", uri=True
    )
    db.row_factory = sqlite3.Row
    db.execute(
        "attach database ? as a",
        ((folder / "addresses.gpkg").resolve().as_uri() + "?mode=ro",),
    )

    def count(q):
        return db.execute(q).fetchone()[0]

    assert count("pragma integrity_check") == "ok"
    assert not count("""select count(*) from homes h join a.structures b using(id)
    where b.[use]='housing' and h.kind!='apartments' and h.id in
    (select d.building_id from a.address_units u join a.doors d on u.door_id=d.id
     where u.label like 'Flat %' group by 1 having count(*)>=4)""")
    assert not db.execute("pragma foreign_key_check").fetchall()
    assert count("select count(*) from homes") == count(
        "select count(*) from a.structures"
    )
    assert not count("""select count(*) from homes h left join a.structures b using(id)
    where b.id is null or h.geom!=b.geom or h.place_id!=b.place_id or h.built_year!=b.built_year or h.floors!=b.floors
    or h.roof_year not between h.built_year and 2025 or h.extension_year not between h.built_year+1 and 2025
    or (h.roof='concrete')!=(h.form='flat') or (h.roof='thatch' and h.floors>1)
    or h.kind in ('tent','tarp','core') or h.height_m<=0""")
    assert count("select count(*) from waymarks") == count(
        "select count(*) from a.landmarks"
    )
    assert not count(
        "select count(*) from waymarks where place_id in ('LC-010203-06','LC-010203-08','LC-010203-09','LC-040103-06') and name in ('The net racks','The boat shed')"
    )
    for row in db.execute("select * from directions"):
        assert (
            db.execute(
                "select label from a.doors where id=?", (row["door_id"],)
            ).fetchone()[0]
            == row["previous"]
        )
        assert row["label"] != row["previous"]
    n = count("select count(*) from a.localities")
    assert count("select count(distinct place_id) from homes") == n
    assert count("select count(*) from shelter_sites") == (9 if n == 415 else 4)
    for r in db.execute("select * from shelter_sites"):
        key = r["place_id"]
        pads = list(db.execute("select * from shelter_pads where place_id=?", (key,)))
        assert {"wash", "water"} <= {p["initial"] for p in pads}
        assert {"core", "removed"} <= {p["recovery"] for p in pads}
        assert not {p["id"] for p in pads} & {
            x[0] for x in db.execute("select id from a.doors where place_id=?", (key,))
        }
        shapes = [geom(p["geom"]) for p in pads]
        assert s.covers(geom(r["geom"]), shapes).all()
        assert len(s.STRtree(shapes).query(shapes, predicate="intersects")[0]) == len(
            pads
        )
    if n == 415:
        groups = dict(
            db.execute(
                "select setting,avg(roof='concrete') from homes where kind!='store' group by setting"
            )
        )
        assert groups["city"] > groups["suburb"] > groups["highland"]
        assert groups["city"] > groups["extension"]
        assert groups["port"] > groups["island"]
        assert count("select count(*) from directions") > 0
    print(
        n,
        "settlements,",
        count("select count(*) from homes"),
        "building profiles,",
        count("select count(*) from shelter_pads"),
        "scenario pads checked",
    )


if __name__ == "__main__":
    if len(sys.argv) == 2:
        audit(Path(sys.argv[1]))
    else:
        unittest.main()
