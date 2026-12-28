"""Exercise the register in memory or audit --package <path to addresses.gpkg>."""

import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import address_register as register  # noqa: E402


def fixture(source):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("""CREATE TABLE doors (
        id TEXT PRIMARY KEY, source_id TEXT, place_id TEXT, building_id TEXT,
        label TEXT, number TEXT, street TEXT, number_state TEXT, basis TEXT,
        access_point TEXT, site_id TEXT, households INTEGER, residents INTEGER,
        floors INTEGER, use TEXT)""")
    insert = "INSERT INTO doors VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
    for row in source.execute("""
        SELECT a.*, r.residents FROM addresses a
        LEFT JOIN residential_points r ON r.address_id=a.id AND r.kind='story'
        WHERE r.residents IS NOT NULL OR a.id IN (SELECT address_id FROM premises_links)
        ORDER BY a.id"""):
        db.execute(
            insert,
            (
                "D-" + str(row["fid"]),
                row["id"],
                row["place_id"],
                row["building_id"],
                row["address"].split(",")[0],
                row["number"],
                row["street"],
                "assigned",
                row["basis"],
                "main",
                row["site_id"],
                int(bool(row["residents"])),
                row["residents"] or 0,
                1,
                "housing" if row["residents"] else "office",
            ),
        )
    for i in range(1, 25):
        db.execute(
            insert,
            (
                f"N{i:02}",
                None,
                "ST-0649",
                f"B{i}",
                f"{i} Guild Road",
                str(i),
                "Guild Road",
                "assigned",
                "generated",
                "main",
                None,
                7,
                23,
                4,
                "mixed",
            ),
        )
    for i, (place, label) in enumerate(
        [
            ("ST-0904", "Above the spring"),
            ("ST-0739", "Net House"),
            ("ST-0516", "Blue Gate"),
            ("ST-0516", "Garden House"),
        ]
    ):
        db.execute(
            insert,
            (
                f"H{i}",
                None,
                place,
                f"BH{i}",
                label,
                None,
                None,
                "inapplicable",
                "generated",
                "main",
                None,
                1,
                4,
                1,
                "housing",
            ),
        )
    db.execute("ALTER TABLE doors ADD COLUMN neighbourhood TEXT")
    db.execute(
        "UPDATE doors SET neighbourhood='Western extension' WHERE id IN ('N23','N24')"
    )
    db.execute("""UPDATE doors SET label='Red Cedar House',number=NULL,street=NULL,
        number_state='inapplicable' WHERE id='N24'""")
    db.execute("""
        INSERT INTO doors VALUES
        ('E1',NULL,'ST-0012','BE','10A Fig Lane','10A','Fig Lane','assigned',
            'generated','main',NULL,2,7,2,'housing','New gardens')""")
    return db


def audit(db, source):
    """Reconcile the published joins to the baseline independently of the builder."""
    places = {
        p: (n, r)
        for p, n, r in source.execute(
            "SELECT place_id,households,residents FROM places"
        )
    }
    counts = {
        p: (n, r)
        for p, n, r in db.execute("""
            SELECT d.place_id,count(*),sum(o.residents) FROM occupancy o
            JOIN address_units u ON o.unit_id=u.id JOIN doors d ON u.door_id=d.id
            WHERE o.valid_to IS NULL GROUP BY d.place_id""")
    }
    pilots = {"ST-0649", "ST-0904", "ST-0739", "ST-0516"}
    assert counts.keys() in (places.keys(), pilots), (
        "Expected all settlements or all pilots"
    )
    assert counts == {p: places[p] for p in counts}, (
        "Occupancy does not reconcile by place"
    )
    assert not db.execute("PRAGMA foreign_key_check").fetchone()
    mismatch = db.execute("""
        SELECT d.id FROM doors d LEFT JOIN address_units u ON u.door_id=d.id
        LEFT JOIN occupancy o ON o.unit_id=u.id AND o.valid_to IS NULL
        GROUP BY d.id HAVING count(o.household_id)<>d.households
            OR coalesce(sum(o.residents),0)<>d.residents LIMIT 1""").fetchone()
    assert not mismatch, f"Door totals differ at {mismatch[0]}"
    assert not db.execute("""
        SELECT household_id FROM occupancy GROUP BY household_id
        HAVING sum(valid_to IS NULL)!=1""").fetchone(), (
        "Expected one current home per household"
    )
    assert db.execute("""
        SELECT unit_id FROM occupancy WHERE valid_to IS NULL
        GROUP BY unit_id HAVING count(*)>1""").fetchone(), "Missing shared dwelling"
    assert db.execute("""
        SELECT a.household_id FROM occupancy a JOIN occupancy b
        ON a.household_id=b.household_id AND a.valid_to=b.valid_from
        WHERE a.unit_id<>b.unit_id AND b.valid_to IS NULL""").fetchone(), "Missing move"
    homes = {
        h: (a, n)
        for h, p, a, n in source.execute("""
        SELECT h.id,h.place_id,h.address_id,r.residents FROM household_links h
        JOIN residential_points r ON r.id=h.origin_id""")
        if p in counts
    }
    assert homes == {
        h: (a, n)
        for h, a, n in db.execute("""
        SELECT o.household_id,d.source_id,o.residents FROM occupancy o
        JOIN address_units u ON u.id=o.unit_id JOIN doors d ON d.id=u.door_id
        WHERE o.source='story' AND o.valid_to IS NULL""")
    }, "Story household changed"
    premises = {
        k: (a, u or "", s or "")
        for k, p, a, u, s in source.execute("""
        SELECT id,place_id,address_id,unit,site_id FROM premises_links""")
        if p in counts
    }
    assert premises == {
        k: (a, u or "", s or "")
        for k, a, u, s in db.execute("""
        SELECT p.id,d.source_id,u.label,p.site_id FROM premises p
        JOIN address_units u ON u.id=p.unit_id JOIN doors d ON d.id=u.door_id""")
    }, "Premises changed"
    cases = {
        "CARE",
        "E-026",
        "E-027",
        "E-028",
        "METER",
        "MAIL",
        "PATH",
        "FERRY",
        "MOVE",
        "STAY",
        "EDGE",
    }
    if "ST-0012" in counts:
        cases.add("SPLIT")
    actual = {k for (k,) in db.execute("SELECT id FROM address_cases")}
    assert cases <= actual, f"Missing address cases {sorted(cases - actual)}"
    assert not db.execute("""
        SELECT c.id FROM address_cases c LEFT JOIN occupancy o
        ON o.household_id=c.household_id AND o.valid_to IS NULL
        LEFT JOIN address_units u ON u.id=o.unit_id
        WHERE u.door_id IS NOT c.context_door_id""").fetchone(), "Case context changed"
    assert {k for (k,) in db.execute("SELECT DISTINCT kind FROM address_aliases")} >= {
        "former",
        "disputed",
    }
    print(
        f"Checked {len(counts)} places, {sum(n for n, _ in counts.values()):,} households, "
        f"{sum(r for _, r in counts.values()):,} residents, {len(homes)} story homes, "
        f"{len(premises)} premises and {len(actual)} case records."
    )


class RegisterTests(unittest.TestCase):
    def setUp(self):
        path = ROOT / "data/current/solmara.gpkg"
        self.source = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        self.source.row_factory = sqlite3.Row
        self.addCleanup(self.source.close)
        self.db = fixture(self.source)
        self.addCleanup(self.db.close)

    def test_sizes(self):
        for n in (1, 2, 8, 217):
            for people in (n, n + 1, n * 4, n * 7):
                sizes = register.household_sizes("sample", n, people)
                self.assertEqual(len(sizes), n)
                self.assertEqual(sum(sizes), people)
                self.assertGreaterEqual(min(sizes), 1)
        self.assertGreater(len(set(register.household_sizes("block", 32, 128))), 2)
        with self.assertRaisesRegex(ValueError, "households"):
            register.household_sizes("bad", 10, 9)

    def test_population_and_history(self):
        tables = register.populate(self.db, self.source)
        self.assertTrue(self.db.in_transaction)
        expected = {
            r[0]
            for r in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name<>'doors'"
            )
        }
        self.assertEqual(set(tables), expected)
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertFalse(
            self.db.execute("""
            SELECT d.id FROM doors d LEFT JOIN address_units u ON u.door_id=d.id
            LEFT JOIN occupancy o ON o.unit_id=u.id AND o.valid_to IS NULL
            GROUP BY d.id HAVING count(o.household_id)<>d.households
                OR coalesce(sum(o.residents),0)<>d.residents""").fetchall()
        )
        self.assertTrue(
            self.db.execute("""
            SELECT unit_id FROM occupancy WHERE valid_to IS NULL
            GROUP BY unit_id HAVING count(*)>1""").fetchall()
        )
        self.assertTrue(
            self.db.execute("""
            SELECT a.household_id FROM occupancy a JOIN occupancy b
            ON a.household_id=b.household_id AND a.valid_to=b.valid_from
            WHERE a.unit_id<>b.unit_id AND b.valid_to IS NULL""").fetchall()
        )
        self.assertEqual(
            tuple(
                self.db.execute("""
            SELECT count(*),sum(residents) FROM occupancy
            WHERE source='story' AND valid_to IS NULL""").fetchone()
            ),
            (9, 24),
        )
        self.assertFalse(
            self.db.execute("""
            SELECT u.id FROM address_units u JOIN doors d ON d.id=u.door_id
            WHERE u.level >= d.floors OR u.level < 0
                OR (d.use='mixed' AND u.kind='dwelling' AND u.level=0)""").fetchall()
        )

    def test_story_and_search(self):
        register.populate(self.db, self.source)
        rows = self.db.execute("""
            SELECT p.id, d.source_id, coalesce(u.label,''), coalesce(p.site_id,'')
            FROM premises p JOIN address_units u ON u.id=p.unit_id
            JOIN doors d ON d.id=u.door_id ORDER BY p.id""")
        original = self.source.execute("""
            SELECT id,address_id,coalesce(unit,''),coalesce(site_id,'')
            FROM premises_links ORDER BY id""")
        self.assertEqual(list(map(tuple, rows)), list(map(tuple, original)))
        self.assertEqual(
            self.db.execute("""
            SELECT household_id FROM premises p JOIN occupancy o
            ON o.unit_id=p.unit_id WHERE p.id='PR-007'""").fetchone()[0],
            "HH-0000007",
        )
        marindi = register.details(self.db, "ST-0516")
        (market,) = [v for v in marindi.values() if "PR-001" in v["refs"]]
        self.assertCountEqual(
            market["units"], ["Stall 12", "Locker 7", "Council desk", "Counter 4"]
        )
        self.assertNotIn("Favina", str(marindi))
        (home,) = [v for v in marindi.values() if "PR-007" in v["refs"]]
        self.assertIn("HH-0000007", home["refs"])
        self.assertIn("SCN-03", home["case"])
        self.assertEqual(
            [
                tuple(r)
                for r in self.db.execute("""
            SELECT id, recorded_on, status, number_state FROM address_cases
            WHERE case_id='SCN-03' ORDER BY recorded_on""")
            ],
            [
                ("E-026", "2026-02-04", "submitted", "missing"),
                ("E-027", "2026-02-05", "refused", "missing"),
                ("E-028", "2026-02-09", "recorded", "assigned"),
            ],
        )
        self.assertEqual(
            self.db.execute("""
            SELECT count(*) FROM address_cases WHERE case_id='SCN-03'
            AND target_door_id IS NOT NULL""").fetchone()[0],
            1,
        )
        self.assertEqual(register.details(self.db, "absent"), {})

    def test_cases_and_aliases(self):
        register.populate(self.db, self.source)
        self.assertEqual(
            {r[0] for r in self.db.execute("SELECT DISTINCT role FROM address_cases")},
            {"declared", "postal", "usual", "residential", "temporary"},
        )
        self.assertTrue(
            self.db.execute("""
            SELECT reported_address FROM address_cases WHERE role='postal'
            AND reported_address LIKE 'PO Box %' AND target_door_id IS NULL""").fetchall()
        )
        self.assertTrue(
            self.db.execute("""
            SELECT id FROM address_cases WHERE role='temporary'
            AND target_door_id<>context_door_id AND valid_to>valid_from""").fetchall()
        )
        self.assertTrue(
            self.db.execute("""
            SELECT label FROM address_aliases WHERE kind='disputed'
            GROUP BY label HAVING count(DISTINCT door_id)>1""").fetchall()
        )
        self.assertTrue(
            self.db.execute("""
            SELECT label FROM address_aliases WHERE kind='former'
            AND valid_to<='2026-01-01'""").fetchall()
        )
        navaro = register.details(self.db, "ST-0649")
        self.assertIn("PO Box 417, Navaro", {v.get("postal") for v in navaro.values()})
        self.assertIn(
            "One meter, two households", {v.get("case") for v in navaro.values()}
        )
        self.assertIn(
            "A separate postal address", {v.get("case") for v in navaro.values()}
        )
        self.assertTrue(any("7 Customs Lane" in v["aliases"] for v in navaro.values()))
        self.assertTrue(all("PO Box" not in str(v["aliases"]) for v in navaro.values()))
        self.assertTrue(any("PO Box " in str(v["notes"]) for v in navaro.values()))
        self.assertTrue(any(v["aliases"] for v in navaro.values()))
        self.assertTrue(
            any(
                "Shop" in str(v["units"]) and "Flat" in str(v["units"])
                for v in navaro.values()
            )
        )

    def test_pilots_and_renaming(self):
        pilots = fixture(self.source)
        self.addCleanup(pilots.close)
        pilots.execute("""DELETE FROM doors
            WHERE place_id NOT IN ('ST-0649','ST-0904','ST-0739','ST-0516')""")
        pilots.execute(
            "UPDATE doors SET street='Pier Road',label=number||' Pier Road' WHERE street='Guild Road'"
        )
        register.populate(pilots, self.source)
        register.populate(self.db, self.source)
        query = """SELECT o.household_id,u.door_id,u.id,o.residents FROM occupancy o
            JOIN address_units u ON u.id=o.unit_id JOIN doors d ON d.id=u.door_id
            WHERE d.place_id IN ('ST-0649','ST-0904','ST-0739','ST-0516')
            ORDER BY o.household_id,u.id"""
        self.assertEqual(list(pilots.execute(query)), list(self.db.execute(query)))

    def test_expansion(self):
        register.populate(self.db, self.source)
        edge = register.details(self.db, "ST-0649")["N24"]
        self.assertIn("no title", str(edge["notes"]))
        gardens = register.details(self.db, "ST-0012")["E1"]
        self.assertIn("subdivision", gardens["case"])
        self.assertIn("New gardens", str(gardens["notes"]))

    def test_broken_source_link_fails(self):
        self.db.execute("UPDATE doors SET source_id=NULL WHERE label='6 Orchard Lane'")
        with self.assertRaisesRegex(ValueError, "HH-0000007|PR-007"):
            register.populate(self.db, self.source)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--package"] and len(sys.argv) == 3:
        package = Path(sys.argv[2]).resolve().as_uri()
        baseline = (ROOT / "data/current/solmara.gpkg").as_uri()
        with (
            closing(sqlite3.connect(package + "?mode=ro", uri=True)) as db,
            closing(sqlite3.connect(baseline + "?mode=ro", uri=True)) as source,
        ):
            audit(db, source)
    else:
        unittest.main()
