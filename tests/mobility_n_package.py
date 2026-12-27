"""Cross-check M2 package, stand-alone query, population controls and G2 joins."""

import csv
import json
from pathlib import Path
import sys
import subprocess
from collections import Counter
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mobility_n_data as api
import mobility_n_graph as m
from growth_build import read
from mobility_n_build import gate_nodes
from map_districts import shapes
import shapely as sh


def check(folder):
    api.verify(folder)
    src = m.Inputs()
    catalog = api.catalogue(folder)
    assert set(src.places) == set(catalog)
    assert len(catalog) == 415 and sum(p["pilot"] for p in catalog.values()) == 6
    db = read(folder / "mobility.gpkg")
    assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
    assert tuple(
        db.execute(
            "select count(distinct id),sum(households),sum(residents) from doors"
        ).fetchone()
    ) == (252263, 313233, 1318200)
    assert db.execute("select count(*) from destinations").fetchone()[0] == 830
    assert (folder / "Mobility.qgz").is_file()
    with (folder / "doors.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(set(r["door_id"] for r in rows)) == len(src.walks)
    g2 = {
        r["id"]: tuple(r)[1:]
        for r in src.db.execute(
            "select id,place_id,building_id,households,residents from doors"
        )
    }
    for r in rows:
        i = r["door_id"]
        assert (
            r["place_id"],
            r["building_id"],
            int(r["households"]),
            int(r["residents"]),
        ) == g2[i]
        assert float(r["g2_contact_m"]) == src.walks[i][0]
        for col in ("today", "proposal"):
            assert (r[col] == "blocked") == (r[col + "_s"] == "")
    del rows
    totals = Counter()
    for name, n in [("scenarios", 96), ("stops", 48), ("paired", 48)]:
        with (folder / (name + ".csv")).open() as f:
            seen = set()
            for row in csv.DictReader(f):
                key = row["place_id"]
                ident = (
                    key,
                    row.get("target"),
                    row["profile"],
                    row["weather"],
                    row.get("proposal"),
                )
                assert ident not in seen
                seen.add(ident)
                if name == "paired":
                    assert not any(
                        int(row[j])
                        for j in (
                            "slower_same_known_tier",
                            "lost_feasibility",
                            "now_assisted_from_unassisted",
                        )
                    )
                else:
                    values = [
                        int(row[j])
                        for j in ("accessible", "assistance", "unknown", "blocked")
                    ]
                    assert sum(values) == catalog[key]["residents"]
                    if name == "stops":
                        totals[ident[2:]] += sum(values)
            assert len(seen) == 415 * n
    assert len(totals) == 48 and set(totals.values()) == {1318200}
    status = ["accessible", "assistance", "unknown", "blocked"]

    def measures(name):
        with (folder / (name + ".csv")).open() as f:
            for r in csv.DictReader(f):
                yield (
                    r,
                    (r["profile"], r["weather"], r["proposal"]),
                    np.array([int(r[j]) for j in status]),
                )

    counts = {(r["place_id"], k): v for r, k, v in measures("stops")}
    gates = list(measures("gates"))
    assert len(gates) == len(counts) == len({(r["place_id"], k) for r, k, _ in gates})
    national = Counter()
    for r, k, v in gates:
        base = counts[r["place_id"], k]
        assert sum(v) == sum(base) and np.all(v.cumsum() >= base.cumsum())
        assert sum(v[:2]) - sum(base[:2]) == int(r["resolved_from_gate_only"])
        national[k] += base
    results = list(measures("national"))
    assert len(results) == len({k for _, k, _ in results}) == 48
    for _, k, v in results:
        np.testing.assert_array_equal(v, national[k])
    steps = Counter()
    s1 = set()
    missing = set()
    for key, p in catalog.items():
        d = api.load(folder, key)
        assert len(d["doors"]) == p["doors"]
        walks = {r["door_id"]: r["geom"] for r in src.rows(key, "walks")}
        expected = sh.get_coordinates(
            sh.get_point(shapes(walks[r[1]] for r in d["doors"]), 1)
        )
        actual = np.array(d["nodes"], float)[gate_nodes(d), :2]
        assert np.max(np.linalg.norm(expected - actual, axis=1)) <= 0.04, key
        assert len(d["edges"]) == p["links"]
        assert len(d["flights"]) == p["flights"]
        assert (
            len(d["targets"]) == 2
            and len(d["benchmark"]) == 48
            and len(d["counts"]) == 96
        )
        assert (
            np.linalg.norm(np.array(d["nodes"][d["stop"]][:2]) - [p["x"], p["y"]])
            <= 0.04
        )
        if not p["pilot"]:
            assert d["targets"][0][0] == d["stop"]
        for a, b, source, count, *_ in d["flights"]:
            steps[key] += count
            if source in src.sites:
                r = src.sites[source]
                assert r["steps"] == count
                assert (
                    d["nodes"][a][2] == r["pad_m"]
                    or abs(d["nodes"][a][2] - r["pad_m"]) < 0.0001
                )
        for e in d["edges"]:
            if e[3] in src.sites:
                s1.add(e[3])
            if e[3] in src.walks and src.walks[e[3]][1] and e[5] is None:
                missing.add(e[3])
        if key == m.MARINDI:
            assert set(d["bridge_checks"]) == m.BRIDGE_CHECKS
    assert missing == {i for i, v in src.walks.items() if v[1]}
    assert s1 == set(src.sites)
    assert (
        sum(steps.values())
        == db.execute("select count(*) from step_edges").fetchone()[0]
    )
    db.close()
    src.close()
    for args, status in [
        (["ST-0904", "D-0904-100808", "--proposal", "--geojson"], "unknown"),
        (["LC-040303-01", "D-040303-01-04743", "--stop"], "blocked"),
    ]:
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(folder / "simulation/mobility_n_query.py"),
                str(folder),
                *args,
            ],
            capture_output=True,
            check=True,
            text=True,
        )
        assert not result.stderr
        item = json.loads(result.stdout)
        assert item.get("properties", item)["status"] == status
    print(
        len(catalog),
        "places verified,",
        sum(steps.values()),
        "risers and",
        len(missing),
        "unresolved G2 grades",
    )


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
