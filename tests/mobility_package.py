"""Cross-check the exported GIS, viewer payloads and sensitivity table."""

import sys
import csv
import json
import subprocess
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from growth_build import read
import mobility_build as build
from mobility_graph import PILOTS, TAMVA, ARNYR, ORVAN, PYR, MARINDI
from mobility_route import Network


def check(folder):
    assert (folder / "Mobility.qgz").is_file()
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            str(folder / "simulation/mobility_query.py"),
            str(folder),
            "ST-0904",
            "D-0904-100808",
            "--proposal",
            "--geojson",
        ],
        capture_output=True,
        check=True,
        text=True,
    )
    assert (
        not result.stderr
        and round(json.loads(result.stdout)["properties"]["seconds"], 2) == 53.04
    )
    build.verify(folder)
    con = read(folder / "mobility.gpkg")
    assert con.execute("pragma integrity_check").fetchone()[0] == "ok"
    assert tuple(
        con.execute(
            "select count(distinct id),sum(residents),sum(households) from doors"
        ).fetchone()
    ) == (47925, 317005, 84972)
    assert con.execute("select count(*) from step_edges").fetchone()[0] == 17
    assert con.execute("select count(*) from landings").fetchone()[0] == 6
    with (folder / "scenarios.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 576
    with (folder / "paired.csv").open() as f:
        paired = list(csv.DictReader(f))
    assert len(paired) == 288
    (orvan,) = [
        x
        for x in paired
        if (x["place_id"], x["target"], x["profile"], x["weather"])
        == (ORVAN, "0", "chair", "dry")
    ]
    assert int(orvan["faster_same_known_tier"]) == 764
    with (folder / "doors.csv").open() as f:
        door_rows = list(csv.DictReader(f))
    assert len(door_rows) == 47925
    assert sum(int(r["residents"]) for r in door_rows) == 317005
    assert len({r["door_id"] for r in door_rows}) == 47925
    for r in door_rows:
        assert (r["today"] == "blocked") == (r["today_s"] == "")
        assert (r["proposal"] == "blocked") == (r["proposal_s"] == "")
    for key in PILOTS:
        data = build.load(folder, key)
        assert data["region"][2] - data["region"][0] >= 24000
        assert all(len(r) == 5 and r[4].startswith("#") for r in data["roofs"])
        assert (
            data["relief"][0]
            == json.loads((folder / "terrain/terrain.json").read_text())["patches"][
                key
            ]["extent"][0]
        )
        assert data["context"][4] and data["land"]
        assert data["key"] == key
        assert len(data["paired"]) == 48
        assert all(data["contact"][r[1]] >= 0 for r in data["doors"])
        net = Network(data)
        assert (
            len(data["edges"])
            == con.execute(
                "select count(*) from links where place_id=?", (key,)
            ).fetchone()[0]
        )
        ids = {row[1]: row[0] for row in data["doors"]}
        people = np.array([row[3] for row in data["doors"]])
        homes = np.array(list(ids.values()))
        assert len(homes) == len(data["doors"])
        assert len(set(homes)) == len(homes)
        assert np.all(
            np.bincount(
                np.r_[net.a[net.phase != 2], net.b[net.phase != 2]], minlength=net.size
            )[homes]
            == 1
        )
        targets = [t[0] for t in data["targets"]]
        for weather, profile in [("dry", "chair"), ("storm", "walk")]:
            for upgrade in (False, True):
                for i, path in enumerate(net.solve(targets, profile, weather, upgrade)):
                    (row,) = [
                        r
                        for r in rows
                        if (
                            r["place_id"],
                            r["target"],
                            r["profile"],
                            r["weather"],
                            r["proposal"],
                        )
                        == (key, str(i), profile, weather, str(int(upgrade)))
                    ]
                    counts = np.bincount(
                        path.status[homes], weights=people, minlength=4
                    )
                    assert [int(row[x]) for x in build.STATUSES] == counts.tolist()
                    if i == 0 and weather == "storm":
                        if key == TAMVA:
                            assert counts[3] == (0 if upgrade else 45)
                        if key == PYR:
                            assert counts[3] == 3780
                    if i == 0 and weather == "dry" and key in (ARNYR, MARINDI):
                        assert (counts[3] < people.sum()) == upgrade
                    if key == ORVAN and i == 0 and weather == "dry":
                        route = path.path(ids[data["example"]])
                        assert (
                            any(min(homes) - 4 <= j < min(homes) for j in route)
                            == upgrade
                        )
        if data["flights"]:
            xy = np.asarray(data["nodes"])[:, :2]
            assert (
                max(
                    np.linalg.norm(xy[a] - xy[b])
                    for a, b, kind, *_ in data["edges"]
                    if kind not in ("stairs", "ramp", "landing")
                )
                < 2.001
            )
        if key == "ST-0649":
            assert len(data["missing"]) == 10
            assert all(e[5] is None for e in data["edges"] if e[3] in data["missing"])
        if key == MARINDI:
            route = net.solve(targets, "walk", "dry", False)[0].path(
                ids["D-0516-10584"]
            )
            length = np.linalg.norm(
                np.diff(np.array(data["nodes"])[route, :2], axis=0), axis=1
            ).sum()
            assert 700 < length < 720 and route[-1] == ids["D-0516-10948"]
        assert len([r for r in rows if r["place_id"] == key]) == 96
        print(key, "passed", len(homes), len(data["edges"]))
    con.close()


if __name__ == "__main__":
    check(Path(sys.argv[1]))
