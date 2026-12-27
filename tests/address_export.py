"""Decode every offline payload without a browser and compare it to the package."""

import argparse
import csv
from base64 import b64decode
import gzip
import json
from pathlib import Path
import sqlite3


def audit(root):
    db = sqlite3.connect(f"file:{root}/addresses.gpkg?mode=ro", uri=True)
    index = json.loads(
        (root / "index.js")
        .read_text()
        .split("window.addressIndex(")[-1]
        .removesuffix(");\n")
    )
    [(edition,)] = db.execute("select version from edition")
    assert {p["version"] for p in index} == {edition}
    assert len(index) == db.execute("select count(*) from localities").fetchone()[0]
    assert len(set(p["id"] for p in index)) == len(index)
    with (root / "settlements.csv").open() as source:
        counts = list(csv.DictReader(source))
    assert len(counts) == len(index)
    expected = db.execute("""SELECT count(*),sum(d.households),sum(d.residents)
        FROM doors d JOIN walks w ON d.id=w.door_id WHERE w.max_grade_pct IS NULL""").fetchone()
    assert tuple(
        sum(int(row[column]) for row in counts)
        for column in (
            "unknown_grade_walks",
            "unknown_grade_households",
            "unknown_grade_residents",
        )
    ) == tuple(n or 0 for n in expected)
    housing = root / "housing.gpkg"
    if housing.exists():
        db.execute("attach database ? as h", (housing.resolve().as_uri() + "?mode=ro",))
    points = 0
    for p in index:
        key = p["id"]
        args = json.loads(
            "["
            + (root / "places" / f"{key}.js")
            .read_text()
            .removeprefix("window.inflatePlace(")
            .removesuffix(");\n")
            + "]"
        )
        d = json.loads(gzip.decompress(b64decode(args[1])))
        assert args[0] == key == d["id"]
        ids = {
            r[0] for r in db.execute("select id from doors where place_id=?", (key,))
        }
        assert len(d["doors"]) == len(ids)
        assert ids == {r["id"] for r in d["doors"]}
        assert all(r[1] in ids for r in p["cases"])
        assert sum(r["households"] for r in d["doors"]) == p["households"]
        assert sum(r["residents"] for r in d["doors"]) == p["residents"]
        assert any(a[0] == "land" for a in d["areas"])
        assert all(len(b[1]) >= 6 and len(b[2]) >= 6 for b in d["buildings"])
        if housing.exists():
            expected = {
                r[0]: r[1:]
                for r in db.execute(
                    "select id,roof,kind,form,wall,base,finish,detail,roof_year,original_roof,extension_year,setting from h.homes where place_id=?",
                    (key,),
                )
            }
            assert all((b[5], *b[8]) == expected[b[0]] for b in d["buildings"])
            assert p["housing"] == "2026.7-H1"
            assert (
                bool(d.get("site"))
                == p["shelter"]
                == bool(
                    db.execute(
                        "select 1 from h.shelter_sites where place_id=?", (key,)
                    ).fetchone()
                )
            )
            revised = dict(
                db.execute(
                    "select door_id,label from h.directions where place_id=?", (key,)
                )
            )
            assert all(
                r["label"] == revised[r["id"]] and r["aliases"]
                for r in d["doors"]
                if r["id"] in revised
            )
        for r in d["doors"]:
            assert d["buildings"][r["b"]][0].startswith("B-")
            if r["path"]:
                assert r["path"][:4] == [r["x"], r["y"], r["gx"], r["gy"]]
            if r.get("site") == "MK-001":
                assert r["unitRefs"]["PR-001"] == "Stall 12"
                assert r["unitRefs"]["PR-006"] == "Locker 7"
        if key == "ST-0739":
            assert any(k[0] == "Pyr Landing" for k in d["stops"])
        points += len(ids)
    print(f"Checked {len(index)} offline files with {points} doors.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    audit(parser.parse_args().directory)
