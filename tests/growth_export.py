"""Decode each offline payload and verify its event and comparison geometry."""

from pathlib import Path
import re
import json
import gzip
import base64
import csv
import sys
import shapely as s
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from growth_build import read, BASE
from growth_national import REGISTER
from growth_model import YEARS, KEYS


def audit(folder, national=False):
    html = (folder / "Growth.html").read_text()
    assert "<script src=" not in html and "https://" not in html
    with (folder / "phases.csv").open() as f:
        phases = {(r["place_id"], int(r["year"])): r for r in csv.DictReader(f)}
    if national:
        with (folder / "floor-review.csv").open() as f:
            small = list(csv.DictReader(f))
        assert len({r["building_id"] for r in small}) == len(small) == 103
        assert all(
            r["place_id"] == "ST-0516" and 32 < float(r["m2_per_household"]) < 48
            for r in small
        )
        assert sum(int(r["households"]) for r in small) == 206
        with (folder / "settlements.csv").open() as f:
            places = {r["place_id"]: r for r in csv.DictReader(f)}
        assert len(places) == 415
        assert sum(int(p["buildings"]) for p in places.values()) == 276936
        assert sum(int(p["doors"]) for p in places.values()) == 252263
        assert sum(int(p["steep_homes"]) for p in places.values()) == 26
        catalog = json.loads(re.search(r"const catalog=(\{[^\n]+\});", html)[1])
        assert (
            len(catalog) == 415
            and sum(p["households"] for p in catalog.values()) == 313233
        )
        assert sum(p["residents"] for p in catalog.values()) == 1318200
        keys = sorted(catalog)
    else:
        keys = KEYS
    assert len(phases) == len(keys) * 5
    packages = dict(
        re.findall(
            '<script type="application/octet-stream" id="([^"]+)">([^<]+)</script>',
            html,
        )
    )
    assert set(packages) == set(keys)
    with (
        closing(read(folder / "growth.gpkg")) as db,
        closing(read(REGISTER if national else BASE)) as base,
    ):
        for k in keys:
            raw = packages[k]
            data = json.loads(gzip.decompress(base64.b64decode(raw)))
            if national:
                loc = base.execute(
                    "select * from localities where id=?", (k,)
                ).fetchone()
                assert data["name"] == loc["name"]
                assert places[k]["postcode"] == loc["postcode"]
                assert places[k]["sites"] == phases[k, 2026]["sites"]
                assert places[k]["court_sites"] == phases[k, 2026]["court_sites"]
                assert all(
                    catalog[k][field] == loc[field]
                    for field in (
                        "district",
                        "commune",
                        "zone",
                        "residents",
                        "households",
                        "name",
                    )
                )
                assert catalog[k]["foot"] is (
                    loc["zone"] in ("outer-island", "remote-highland")
                )
                assert catalog[k]["style"]
            plots = data["plots"]
            if k == "ST-0904":
                for name, n in (("nights", 32), ("gardens", 6)):
                    with (folder / f"orvan-{name}.csv").open() as f:
                        records = list(csv.DictReader(f))
                    assert len(records) == n and records == [
                        {k: str(v) for k, v in row.items()}
                        for row in data["exercises"][name]
                    ]
            else:
                assert data["exercises"] is None
            assert (
                len(plots)
                == db.execute(
                    "select count(*) from structures where place_id=?", (k,)
                ).fetchone()[0]
            )
            assert {p[0] for p in plots} == {
                r[0]
                for r in base.execute(
                    "select id from structures where place_id=?", (k,)
                )
            }
            assert all(
                len(p[1]) >= 6 and (len(p[2]) >= 6 if not p[9] else p[2] is None)
                for p in plots
            )
            assert all(p[11] is None or plots[p[11]][3] < p[3] for p in plots)
            routes = s.STRtree(
                [
                    s.LineString(list(zip(a[-1][::2], a[-1][1::2])))
                    for a in data["axes"] + data["lanes"]
                ]
            )
            joins = []
            assert (
                len(data["visits"])
                == base.execute(
                    "select count(*) from doors where place_id=?", (k,)
                ).fetchone()[0]
            )
            for i, door in enumerate(data["visits"]):
                assert plots[door[0]][6] != "store"
                assert len(door) == 7 and door[6] >= 2, "Missing approach"
                j = door[3]
                count = 0
                while j >= 0:
                    count += 1
                    if count == door[6]:
                        joins.append(data["nodes"][j][:2])
                    nxt = data["nodes"][j][2]
                    assert nxt < j
                    j = nxt
            assert len(joins) == len(data["visits"])
            assert len(
                set(routes.query(s.points(joins), predicate="dwithin", distance=1.5)[0])
            ) == len(joins)
            for y in YEARS:
                phase = phases[k, y]
                assert int(phase["sites"]) == sum(
                    p[3] <= y and p[6] != "store" for p in plots
                )
                assert int(phase["standing"]) == sum(
                    p[4] <= y and p[6] != "store" for p in plots
                )
            print(k, len(plots), "plans, both layouts and five snapshots verified")


if __name__ == "__main__":
    audit(Path(sys.argv[1]), "--national" in sys.argv)
