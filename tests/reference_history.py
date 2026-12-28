"""Check the G2 timeline adapter or audit the entire exported offline file."""

import base64
from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import re
import sqlite3
import sys
import unittest

import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reference_history as history  # noqa: E402


class Timeline(unittest.TestCase):
    def test_trim_one_door_preserves_shared_suffix_and_gate(self):
        # A second walk shares the old suffix. The kerb meets the return leg.
        data = dict(origin=[100, 200], nodes=[[0, 0, 1], [0, 50, 2], [0, 10, -1]])
        visit = [0, "door", "test", 0, 7, None, 3]
        join = dict(
            easting="100", northing="203", edge_id="E", plan_m="9", effective_m="7"
        )
        route = sh.LineString([(100, 200), (100, 205), (100, 201)])
        history.trim(data, visit, join, route)
        self.assertEqual(data["nodes"][:3], [[0, 0, 1], [0, 50, 2], [0, 10, -1]])
        self.assertEqual(walk(data, visit), [(0, 0), (0, 50), (0, 30)])
        self.assertEqual(visit[6], 3)

    def test_unexpected_template_fails_closed(self):
        with self.assertRaises(ValueError):
            history.page("<html></html>")

    def test_reject_draft_and_wrong_parent(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE edition(version,parent)")
            db.execute("INSERT INTO edition VALUES('DRAFT-A4','2026.8-G2')")
            with self.assertRaisesRegex(ValueError, "A4"):
                history.check_edition(db)
            db.execute("UPDATE edition SET version='2026.8-A4',parent='2026.8'")
            with self.assertRaisesRegex(ValueError, "A4"):
                history.check_edition(db)
            for version in ("STAGED-A4", "2026.8-A4"):
                db.execute(
                    "UPDATE edition SET version=?,parent='2026.8-G2'", (version,)
                )
                history.check_edition(db)


def walk(data, visit):
    points = []
    i = visit[3]
    while i != -1:
        assert 0 <= i < len(data["nodes"]) and len(points) < len(data["nodes"])
        x, y, i = data["nodes"][i]
        points.append((x, y))
    return points


def verify(folder, path):
    html = path.read_text()
    for term in (
        "Field A3",
        "G2 A4",
        "Simulated history",
        "addresses/Addresses.html#",
        "2026.8-A4",
        "Current address",
        "year===2026?a[3]",
    ):
        assert term in html, term
    for term in (
        "original register",
        "original address",
        "Register reference",
        "G1</span>",
        "Six fictional",
    ):
        assert term not in html, term
    with gzip.open(folder / "walks/effective.csv.gz", "rt") as source:
        distances = {
            r["door_id"]: float(r["effective_m"]) for r in csv.DictReader(source)
        }
    with (folder / "walks/market_joins.csv").open() as source:
        joins = {r["door_id"]: r for r in csv.DictReader(source)}
    assert len(distances) == 252263 and len(joins) == 10
    uri = (folder / "addresses/addresses.gpkg").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        places = {k for (k,) in db.execute("SELECT id FROM localities")}
        assert len(places) == 415
        pattern = (
            r'<script type="application/octet-stream" id="([^"]+)">([^<]+)</script>'
        )
        for match in re.finditer(pattern, html):
            key, packed = match.groups()
            places.remove(key)
            data = json.loads(gzip.decompress(base64.b64decode(packed)))
            lanes = db.execute(
                "SELECT kind,name FROM lanes WHERE place_id=? ORDER BY fid", (key,)
            )
            assert [(r[0], r[3]) for r in data["lanes"]] == list(lanes)
            doors = {
                did: (bid, label)
                for did, bid, label in db.execute(
                    "SELECT id,building_id,label FROM doors WHERE place_id=?", (key,)
                )
            }
            for v in data["visits"]:
                assert doors.pop(v[1]) == (data["plots"][v[0]][0], v[2])
                assert v[4] == distances.pop(v[1])
                if join := joins.pop(v[1], None):
                    points = walk(data, v)
                    assert 2 <= v[6] <= len(points)
                    for i, axis in enumerate(("easting", "northing")):
                        assert (
                            abs(
                                points[-1][i] / 10
                                + data["origin"][i]
                                - float(join[axis])
                            )
                            < 0.056
                        )
            assert not doors
        assert not places and not joins and not distances
    print(
        "Verified 415 places, A4 lanes and visits, 252,263 distances and ten kerb joins."
    )


if __name__ == "__main__":
    if len(sys.argv) in (2, 3) and Path(sys.argv[1]).is_dir():
        folder = Path(sys.argv[1]).resolve()
        verify(
            folder, Path(sys.argv[2]) if len(sys.argv) == 3 else folder / "Growth.html"
        )
    else:
        unittest.main()
