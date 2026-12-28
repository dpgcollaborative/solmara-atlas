"""Check G2 scenario coverage, access metrics and effective kerb joins."""

from pathlib import Path
import csv
import gzip
import json
import sys
from contextlib import closing
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from shapely import Point  # noqa: E402
from address_build import geom  # noqa: E402


def verify(folder):
    walks = folder / "walks"
    report = json.loads((walks / "summary.json").read_text())
    assert report["edition"] == "2026.8-A4" and report["site_revision"] == "2026.8-S1"
    assert (report["walks"], report["households"], report["residents"]) == (
        252263,
        313233,
        1318200,
    )
    assert report["terrace_walks"] == 26 and report["step_lane_walks"] == 0
    assert "unknown" in report["assumptions"]["steps"]
    assert "Orvan" in report["assumptions"]["grade"]
    with (walks / "market_joins.csv").open() as f:
        kerbs = {r["walk_id"]: r for r in csv.DictReader(f)}
    assert len(kerbs) == report["ring_joins"] > 0
    with (folder / "terraces/terraces.csv").open() as f:
        terraces = {r["walk_id"]: r for r in csv.DictReader(f)}
    total = 0
    with (
        closing(
            sqlite3.connect(
                (folder / "addresses/addresses.gpkg").resolve().as_uri() + "?mode=ro",
                uri=True,
            )
        ) as db,
        gzip.open(walks / "effective.csv.gz", "rt") as f,
    ):
        records = db.execute("""select w.id,w.door_id,w.edge_id,w.fraction,w.geom,d.residents,d.households
          from walks w join doors d on w.door_id=d.id order by w.fid""")
        for (key, door, edge, fraction, blob, people, homes), row in zip(
            records, csv.DictReader(f), strict=True
        ):
            assert (key, door, people, homes) == (
                row["walk_id"],
                row["door_id"],
                int(row["residents"]),
                int(row["households"]),
            )
            path = geom(blob)
            length = path.length
            if key in kerbs:
                r = kerbs.pop(key)
                location = Point(float(r["easting"]), float(r["northing"]))
                assert path.distance(location) < 1e-5
                length = path.project(location)
                assert r["edge_id"] == row["edge_id"]
            else:
                assert (
                    row["edge_id"] == edge
                    and abs(float(row["fraction"]) - fraction) < 1e-10
                )
            if key in terraces:
                t = terraces.pop(key)
                length += float(t["length_m"]) - Point(path.coords[0]).distance(
                    Point(path.coords[1])
                )
                assert int(t["steps"]) == int(row["steps"])
            assert abs(float(row["effective_m"]) - length) < 0.000101, key
            for season, speed in [("dry", 3), ("rainy", 2)]:
                assert (
                    abs(float(row[f"{season}_walk_min"]) - length * 0.06 / speed) < 1e-6
                )
                assert float(row[f"{season}_hospital_min"]) >= 0
            total += people
    assert not kerbs and not terraces and total == 1318200
    print("All walks, effective lengths and seasonal approach times verified")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
