"""Pedestrian studies in every G2 settlement, with one common benchmark per place."""

import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing, ExitStack
import mobility_n_data as api
import json
from pathlib import Path
import shutil
import subprocess
import sys
import numpy as np
from scipy.spatial import cKDTree

from mobility_build import compact, encode, paint
from mobility_profiles import PROFILES, WEATHER, STATUSES, rules
from mobility_route import Network
import mobility_n_graph as graph
from mobility_n_gis import Writer
import mobility_n_terrain as terrain
from reference_release import resolve

HERE = Path(__file__).resolve().parent
VERSION = "2026.8-M2"
MASKS = [
    "now_feasible",
    "now_unassisted_from_assisted",
    "faster_same_known_tier",
    "slower_same_known_tier",
    "lost_feasibility",
    "now_assisted_from_unassisted",
]


def calculate(d, src):
    key = d["key"]
    place = src.places[key]
    d["contact"] = {r[1]: src.walks[r[1]][0] for r in d["doors"]}
    nodes = np.array([r[0] for r in d["doors"]])
    people = np.array([r[3] for r in d["doors"]])
    if (
        sum(people) != place["residents"]
        or sum(r[4] for r in d["doors"]) != place["households"]
    ):
        raise ValueError(f"{key} G2 control mismatch")
    if key in graph.PILOTS:
        gap, stop = cKDTree(np.array(d["nodes"], float)[:, :2]).query(
            [place["x"], place["y"]]
        )
        if gap > 0.04:
            raise ValueError("G2 stop missing")
        d["stop"] = int(stop)
        d["design"] = "pilot"
    else:
        d["stop"] = d["targets"][0][0]
        d["default"] = {
            "drainage": ["walk", "storm"],
            "retaining": ["walk", "storm"],
            "pavement": ["chair", "dry"],
            "mountain": ["crutches", "rain"],
            "surface": ["pushchair", "rain"],
        }[d["design"]]
    d["counts"], d["paired"], d["benchmark"] = {}, {}, {}
    targets = [x[0] for x in d["targets"]]
    goals = list(dict.fromkeys([*targets, d["stop"]]))
    net = Network(d)
    sample = []
    for p in PROFILES:
        for wx in WEATHER:
            original = []
            for phase in range(2):
                paths = net.solve(goals, p, wx, phase)
                for i, node in enumerate(goals):
                    path = paths[i]
                    severity = path.status[nodes]
                    seconds = path.seconds[nodes]
                    counts = (
                        np.bincount(severity, weights=people, minlength=4)
                        .astype(int)
                        .tolist()
                    )
                    if node == d["stop"]:
                        d["benchmark"][f"{p}/{wx}/{phase}"] = counts
                    if i >= 2:
                        continue
                    d["counts"][f"{i}/{p}/{wx}/{phase}"] = counts
                    if i == 0 and [p, wx] == d["default"]:
                        sample.append((severity, seconds))
                    if not phase:
                        original.append((severity, seconds))
                        continue
                    old, cost = original[i]
                    known = (severity < 2) & (old == severity)
                    moves = [
                        (old >= 2) & (severity < 2),
                        (old == 1) & (severity == 0),
                        known & (cost > seconds + 0.001),
                        known & (seconds > cost + 0.001),
                        (old < 2) & (severity >= 2),
                        (old == 0) & (severity == 1),
                    ]
                    d["paired"][f"{i}/{p}/{wx}"] = [int(people[m].sum()) for m in moves]
    (old, today), (new, proposal) = sample
    if key not in graph.PILOTS or "entry_unknown" in d and key != graph.MARINDI:
        # Pick an occupied example where the intervention is visible, preferring
        # a resolved journey to an optimistic time.
        eligible = np.flatnonzero(people > 0)
        if not len(eligible):
            raise ValueError(f"{key} has no occupied door")
        score = np.select(
            [
                (old >= 2) & (new < 2),
                (old == 1) & (new == 0),
                (new < 2) & (today > proposal + 1),
                (new < 2),
                (new == 2),
            ],
            [5, 4, 3, 2, 1],
            default=0,
        )
        best = eligible[score[eligible] == score[eligible].max()]
        selected = best[np.argsort(proposal[best], kind="stable")[len(best) // 2]]
        d["example"] = d["doors"][selected][1]
    ix = next(i for i, row in enumerate(d["doors"]) if row[1] == d["example"])
    d["comparison"] = [
        [int(s[ix]), round(float(t[ix]), 4) if np.isfinite(t[ix]) else None]
        for s, t in sample
    ]
    return sample


def make(folder, src, key):
    if key in graph.PILOTS:
        d = graph.original(key)
    else:
        d, buildings = graph.construct(src, folder, key)
        nodes = d["nodes"]
        d["nodes"] = np.asarray(nodes, float)[:, :2]
        paint(d, buildings, folder)
        d["nodes"] = nodes
    graph.entries(src, d)
    graph.bridge_widths(d)
    sample = calculate(d, src)
    # Materialise the default door comparison with its own local graph.
    d["outcomes"] = [
        [
            [int(s[i]), round(float(t[i]), 3) if np.isfinite(t[i]) else None]
            for s, t in sample
        ]
        for i in range(len(d["doors"]))
    ]
    encode(d, folder)
    return key, len(d["edges"]), len(d["flights"])


def batch(params):
    folder, keys = params
    results = []
    with closing(graph.Inputs()) as src:
        for k in keys:
            try:
                results.append(make(folder, src, k))
            except Exception as exc:
                print(k, "failed", repr(exc), flush=True)
                results.append((k, None, None))
            if len(results) % 25 == 0:
                print(k, len(results), "done", flush=True)
    return results


def run_places(folder, keys, jobs):
    (folder / "places").mkdir(exist_ok=True)
    parts = [(folder, keys[i::jobs]) for i in range(jobs)]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        results = [entry for part in pool.map(batch, parts) for entry in part]
    failed = [k for k, count, _ in results if count is None]
    if failed:
        raise ValueError(f"Unfinished places {failed}")
    print(
        len(results),
        "places",
        sum(t[1] for t in results),
        "links",
        sum(t[2] for t in results),
        "flights",
    )


def web(folder):
    for filename in ["index.html", "view.js", "view.css", "cost.js"]:
        prefix = "mobility_" if filename == "cost.js" else "mobility_n_"
        shutil.copyfile(HERE / (prefix + filename), folder / filename)
    (folder / "rules.js").write_text("const rules=" + compact(rules()) + ";\n")


def assemble(folder, src):
    if (folder / "SHA256SUMS").exists():
        raise FileExistsError("Already sealed")
    catalog = []
    totals = {
        f"{p}/{w}/{i}": np.zeros(4, dtype=int)
        for p in PROFILES
        for w in WEATHER
        for i in range(2)
    }
    with ExitStack() as stack:

        def table(name, columns):
            f = stack.enter_context((folder / (name + ".csv")).open("x", newline=""))
            writer = csv.writer(f)
            writer.writerow(columns)
            return writer.writerow

        door = table(
            "doors",
            "place_id door_id building_id households residents g2_contact_m target profile weather today today_s proposal proposal_s".split(),
        )
        scenario = table(
            "scenarios",
            [
                "place_id",
                "target",
                "destination",
                "profile",
                "weather",
                "proposal",
                *STATUSES,
            ],
        )
        paired = table("paired", ["place_id", "target", "profile", "weather", *MASKS])
        stop = table(
            "stops",
            ["place_id", "stop_node", "profile", "weather", "proposal", *STATUSES],
        )
        national = table("national", ["profile", "weather", "proposal", *STATUSES])
        for key, p in sorted(src.places.items()):
            d = api.load(folder, key)
            catalog.append(
                dict(
                    p,
                    design=d["design"],
                    work=d["work"],
                    title=d["title"],
                    links=len(d["edges"]),
                    doors=len(d["doors"]),
                    flights=len(d["flights"]),
                    risers=sum(f[3] for f in d["flights"]),
                    raised=sum(f[2].startswith("ENTRY:") for f in d["flights"]),
                    unresolved_entries=len(d["entry_unknown"]),
                    example=d["example"],
                    profile=d["default"][0],
                    weather=d["default"][1],
                )
            )
            for (_, ident, _, residents, households, building), ((a, t), (b, u)) in zip(
                d["doors"], d["outcomes"], strict=True
            ):
                door(
                    [
                        key,
                        ident,
                        building,
                        households,
                        residents,
                        d["contact"][ident],
                        0,
                        *d["default"],
                        STATUSES[a],
                        t,
                        STATUSES[b],
                        u,
                    ]
                )
            for k, counts in d["counts"].items():
                i, *rest = k.split("/")
                scenario([key, i, d["targets"][int(i)][1], *rest, *counts])
            for k, counts in d["paired"].items():
                paired([key, *k.split("/"), *counts])
            for k, counts in d["benchmark"].items():
                stop([key, d["stop"], *k.split("/"), *counts])
                totals[k] += counts
        for k, counts in totals.items():
            if counts.sum() != 1318200:
                raise ValueError(f"Population mismatch for {k}")
            national([*k.split("/"), *counts])
        places = table(
            "settlements", ["place_id", *(k for k in catalog[0] if k != "key")]
        )
        for p in catalog:
            places([p["key"], *(v for k, v in p.items() if k != "key")])
    (folder / "catalogue.js").write_text("const catalogue=" + compact(catalog) + ";\n")
    web(folder)
    print("National comparisons and offline viewer ready", flush=True)
    with Writer(folder) as writer:
        for key in sorted(src.places):
            writer.add(api.load(folder, key))
    print("GeoPackage ready", flush=True)


def gate_nodes(d):
    # The last vertex of each sampled private approach is its public gate.
    # Raised flights alone run in reverse. Threshold projects keep both endpoints.
    gates = {}
    for a, b, _, ref, *_ in d["edges"]:
        if ref.startswith("ENTRY:"):
            gates[ref[6:]] = a
        elif ref.startswith("D-"):
            gates[ref] = b
    return np.array([gates[row[1]] for row in d["doors"]])


def gate_cases(params):
    folder, key = params
    d = api.load(folder, key)
    network = Network(d)
    gate = gate_nodes(d)
    people = np.array([r[3] for r in d["doors"]])
    doors = np.array([r[0] for r in d["doors"]])
    result = []
    for tag, counts in d["benchmark"].items():
        p, w, phase = tag.split("/")
        (path,) = network.solve([d["stop"]], p, w, int(phase))
        before = path.status[doors]
        after = path.status[gate]
        if (
            np.any(before < after)
            or np.bincount(before, weights=people, minlength=4).tolist() != counts
        ):
            raise ValueError(f"{key} inconsistent gate outcome {tag}")
        results = np.bincount(after, weights=people, minlength=4).astype(int).tolist()
        result.append(
            [
                key,
                p,
                w,
                phase,
                *results,
                int(people[(before >= 2) & (after < 2)].sum()),
                int(people[(before == 1) & (after == 0)].sum()),
            ]
        )
    return result


def gates(folder, jobs):
    with (
        (folder / "gates.csv").open("x", newline="") as out,
        ProcessPoolExecutor(max_workers=jobs) as pool,
    ):
        report = csv.writer(out)
        report.writerow(
            [
                "place_id",
                "profile",
                "weather",
                "proposal",
                *STATUSES,
                "resolved_from_gate_only",
                "unassisted_from_assisted",
            ]
        )
        for rows in pool.map(gate_cases, [(folder, k) for k in api.catalogue(folder)]):
            report.writerows(rows)


def sources():
    if resolve() != graph.ROOT or api.digest(graph.ROOT / "SHA256SUMS") != api.PARENT:
        raise ValueError("M2 needs the verified G2 reference")
    if api.digest(terrain.M1 / "SHA256SUMS") != terrain.M1_SEAL:
        raise ValueError("Six-pilot release mismatch")
    graph.pilot.verify(terrain.M1)


def seal(folder):
    if (folder / "SHA256SUMS").exists():
        raise FileExistsError("Already sealed")
    if not (folder / "Mobility.qgz").is_file():
        subprocess.run(
            [sys.executable, "-B", str(HERE / "mobility_n_project.py"), str(folder)],
            check=True,
        )
    web(folder)
    portable = folder / "simulation"
    portable.mkdir(exist_ok=True)
    for module in ("data", "profiles", "route", "query", "n_data", "n_query"):
        f = "mobility_" + module + ".py"
        shutil.copyfile(HERE / f, portable / f)
    guide = "MOBILITY-NATIONAL.md"
    (folder / guide).write_text(
        (HERE.parent / guide).read_text().replace("](data/mobility-national/", "](")
    )
    shutil.copyfile(terrain.M1 / "MOBILITY-SOURCES.md", folder / "MOBILITY-SOURCES.md")
    catalog = api.catalogue(folder)
    info = dict(
        edition=VERSION,
        parent="2026.8-G2",
        manifest_sha256=api.PARENT,
        pilot_manifest_sha256=terrain.M1_SEAL,
        pilots=list(graph.PILOTS),
        type="hypothetical pedestrian scenarios",
        crs="EPSG:32744",
        places=len(catalog),
        totals={
            k: sum(p[k] for p in catalog.values())
            for k in (
                "doors",
                "residents",
                "households",
                "links",
                "flights",
                "raised",
                "risers",
                "unresolved_entries",
            )
        },
    )
    (folder / "edition.json").write_text(json.dumps(info, indent=2) + "\n")
    files = sorted(
        p for p in folder.rglob("*") if p.is_file() and not p.name.startswith(".")
    )
    with (folder / "SHA256SUMS").open("x") as out:
        for path in files:
            out.write(f"{api.digest(path)}  {path.relative_to(folder)}\n")
    api.verify(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "verify"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.command == "build":
        if args.jobs < 1:
            parser.error("--jobs must be positive")
        sources()
        folder.mkdir(parents=True)
        with closing(graph.Inputs()) as src:
            terrain.build(folder, src.places)
            run_places(folder, sorted(src.places), args.jobs)
            assemble(folder, src)
        gates(folder, args.jobs)
        seal(folder)
    else:
        api.verify(folder)
    print(VERSION, api.digest(folder / "SHA256SUMS"))


if __name__ == "__main__":
    main()
