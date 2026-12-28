"""Build the standalone pilot exercise on the verified Atlas reference."""

from base64 import b64encode
import argparse
import csv
import gzip
import io
import json
from pathlib import Path
import shutil
import sys
import subprocess
import numpy as np
from PIL import Image
import shapely as sh
import mobility_terrain as terrain
from mobility_gis import Writer
from growth_build import read
from mobility_graph import (
    PILOTS,
    ORVAN,
    TAMVA,
    ARNYR,
    PYR,
    MARINDI,
    NAVARO,
    construct,
    shapes,
)
from mobility_route import Network
from mobility_profiles import PROFILES, WEATHER, STATUSES, rules
from reference_release import resolve
from mobility_data import load as load, verify

HERE = Path(__file__).resolve().parent
VERSION = "2026.8-M1"
FILES = {
    "mobility_index.html": "index.html",
    "mobility_view.js": "view.js",
    "mobility_view.css": "view.css",
    "mobility_cost.js": "cost.js",
}


def compact(x):
    return json.dumps(x, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def encode(data, folder):
    payload = gzip.compress(compact(data).encode(), compresslevel=5, mtime=0)
    (folder / "places" / (data["key"] + ".js")).write_text(
        'receive("' + b64encode(payload).decode() + '");\n'
    )


def context(key, region):
    """Relief beyond the fine pilot patch, sampled from the underlying G2 terrain."""
    west, b, r, t = region.bounds
    step = 40
    x, y = np.meshgrid(np.arange(west + 20, r, step), np.arange(t - 20, b, -step))
    z = terrain.parent(key, x, y)
    dy, dx = np.gradient(z, step)
    hill = np.nan_to_num(np.clip((dx + dy) * 300, -58, 51))
    lines = z % 50 < np.minimum(4, np.hypot(dx, dy) * 30)
    shade = hill - lines * 20
    rgba = np.zeros((*z.shape, 4), np.uint8)
    rgba[:, :, :3] = np.clip([220, 226, 200] + shade[:, :, None], 0, 255)
    rgba[:, :, 3] = np.isfinite(z) * 213
    out = io.BytesIO()
    Image.fromarray(rgba).save(out, format="PNG")
    return [
        west,
        t,
        x.shape[1] * step,
        x.shape[0] * step,
        b64encode(out.getvalue()).decode(),
    ]


def paint(data, buildings, folder):
    db = read(terrain.G2 / "addresses/housing.gpkg")
    profiles = {
        i: (form, color)
        for i, form, color in db.execute(
            "select id,form,finish from homes where place_id=?", (data["key"],)
        )
    }
    db.close()
    data["roofs"] = [
        [
            r["id"],
            r["roof"],
            np.round(sh.get_coordinates(g.exterior).ravel(), 2).tolist(),
            *profiles[r["id"]],
        ]
        for r, g in zip(buildings, shapes(r["geom"] for r in buildings))
    ]
    xy = np.array(data["nodes"])[:, :2]
    region = sh.box(*np.r_[xy.min(axis=0) - 12000, xy.max(axis=0) + 12000])
    data["region"] = list(region.bounds)
    data["context"] = context(data["key"], region)
    data["land"] = [
        np.round(sh.get_coordinates(g.exterior).ravel(), 2).tolist()
        for g in sh.get_parts(terrain.land().intersection(region))
        if g.geom_type == "Polygon"
    ]
    rivers = terrain.projected("water_reaches")
    rivers = sh.get_parts(
        sh.intersection(rivers[sh.intersects(rivers, region)], region)
    )
    data["water"] = [
        np.round(sh.get_coordinates(g).ravel(), 2).tolist() for g in rivers
    ]
    bridges = terrain.projected("net_crossings")
    bridges = bridges[sh.intersects(bridges, region)]
    data["bridges"] = np.round(sh.get_coordinates(bridges), 3).tolist()
    if len(rivers):
        lines = sh.linestrings(xy[np.array([e[:2] for e in data["edges"]])])
        river = sh.union_all(rivers)
        sh.prepare(river)
        for i in np.flatnonzero(sh.intersects(river, lines)):
            touch = sh.intersection(river, lines[i])
            if not len(bridges) or not sh.union_all(sh.buffer(bridges, 0.05)).covers(
                touch
            ):
                raise ValueError(f"{data['name']} lacks a crossing at {i}")
            data["edges"][i][2] = "bridge"
    tile = terrain.Grid(folder / "terrain" / (data["key"] + ".tif"))
    z = tile.z
    dy, dx = np.gradient(z, 2)
    # North-west hillshade with fine contours. Feather the margins.
    h, w = z.shape
    y, x = np.indices(z.shape)
    alpha = np.clip(np.minimum.reduce([y, x, h - y, w - x]) / 45, 0, 1) * tile.valid
    shade = np.clip((dx + dy) * 180, -45, 45)
    contour = (z % 2) < np.minimum(0.18, np.hypot(dx, dy) * 2)
    rgb = np.zeros((h, w, 4), np.uint8)
    rgb[:, :, :3] = (
        np.array([219, 223, 191]) + shade[:, :, None] - contour[:, :, None] * 21
    )
    rgb[:, :, 3] = alpha * 205
    out = io.BytesIO()
    Image.fromarray(rgb).save(out, format="PNG")
    data["relief"] = [
        tile.x,
        tile.y,
        w * tile.dx,
        -h * tile.dy,
        b64encode(out.getvalue()).decode(),
    ]


def analyse(data, writer, comparison, doors_out, contacts):
    net = Network(data)
    targets = [n for n, _ in data["targets"]]
    doors = np.array([row[0] for row in data["doors"]])
    people = np.array([row[3] for row in data["doors"]])
    data["counts"] = {}
    data["paired"] = {}
    data["contact"] = {r[1]: contacts[r[1]] for r in data["doors"]}
    key = data["key"]
    for profile in PROFILES:
        for weather in WEATHER:
            original = []
            for proposal in range(2):
                paths = net.solve(targets, profile, weather, proposal)
                for i, path in enumerate(paths):
                    stats = (
                        np.bincount(path.status[doors], weights=people, minlength=4)
                        .astype(int)
                        .tolist()
                    )
                    if sum(stats) != sum(people):
                        raise ValueError("Control mismatch")
                    data["counts"][f"{i}/{profile}/{weather}/{proposal}"] = stats
                    writer.writerow(
                        [
                            key,
                            i,
                            data["targets"][i][1],
                            profile,
                            weather,
                            proposal,
                            *stats,
                        ]
                    )
                    severity = path.status[doors]
                    seconds = path.seconds[doors]
                    if not proposal:
                        original.append((severity, seconds))
                        continue
                    old, cost = original[i]
                    known = (severity < 2) & (old == severity)
                    masks = [
                        (old >= 2) & (severity < 2),
                        (old == 1) & (severity == 0),
                        known & (cost > seconds + 0.001),
                        known & (seconds > cost + 0.001),
                        (old < 2) & (severity >= 2),
                        (old == 0) & (severity == 1),
                    ]
                    totals = [int(people[mask].sum()) for mask in masks]
                    data["paired"][f"{i}/{profile}/{weather}"] = totals
                    comparison.writerow([key, i, profile, weather, *totals])
    p, wx = {
        ORVAN: ("chair", "dry"),
        TAMVA: ("walk", "storm"),
        ARNYR: ("chair", "dry"),
        PYR: ("chair", "dry"),
        MARINDI: ("chair", "dry"),
        NAVARO: ("chair", "dry"),
    }[key]
    data["default"] = [p, wx]
    before, after = [net.solve(targets[:1], p, wx, j)[0] for j in (0, 1)]
    for node, ident, _, residents, households, building in data["doors"]:
        values = []
        for path in (before, after):
            values.extend(
                [
                    STATUSES[path.status[node]],
                    round(path.seconds[node], 3) if path.status[node] != 3 else "",
                ]
            )
        doors_out.writerow(
            [
                key,
                ident,
                building,
                households,
                residents,
                data["contact"][ident],
                0,
                p,
                wx,
                *values,
            ]
        )
    if key == ORVAN:
        valid = np.flatnonzero(
            (people > 0)
            & (after.status[doors] < 2)
            & (before.seconds[doors] > after.seconds[doors] + 5)
        )
        ix = valid[
            np.argmax(before.seconds[doors[valid]] - after.seconds[doors[valid]])
        ]
    elif key == MARINDI:
        ix = next(i for i, row in enumerate(data["doors"]) if row[1] == "D-0516-10584")
    else:
        valid = np.flatnonzero((people > 0) & (after.status[doors] < 2))
        ordered = valid[np.argsort(after.seconds[doors[valid]])]
        ix = ordered[min(50, len(ordered) // 2)]
    data["example"] = data["doors"][ix][1]
    data["comparison"] = [
        [
            int(path.status[doors[ix]]),
            round(path.seconds[doors[ix]], 4)
            if np.isfinite(path.seconds[doors[ix]])
            else None,
        ]
        for path in (before, after)
    ]


def generate(folder):
    if folder.exists():
        raise FileExistsError(folder)
    if resolve() != terrain.G2:
        raise ValueError("Unexpected Atlas root")
    terrain.build(folder)
    (folder / "places").mkdir()
    with gzip.open(terrain.G2 / "walks/effective.csv.gz", "rt") as source:
        contacts = {
            r["door_id"]: float(r["effective_m"])
            for r in csv.DictReader(source)
            if r["place_id"] in PILOTS
        }
    with (
        Writer(folder) as writer,
        (folder / "scenarios.csv").open("x", newline="") as out,
        (folder / "paired.csv").open("x", newline="") as pairs,
        (folder / "doors.csv").open("x", newline="") as homes,
    ):
        comparison = csv.writer(pairs)
        comparison.writerow(
            [
                "place_id",
                "target",
                "profile",
                "weather",
                "now_feasible",
                "now_unassisted_from_assisted",
                "faster_same_known_tier",
                "slower_same_known_tier",
                "lost_feasibility",
                "now_assisted_from_unassisted",
            ]
        )
        doors_out = csv.writer(homes)
        doors_out.writerow(
            [
                "place_id",
                "door_id",
                "building_id",
                "households",
                "residents",
                "g2_contact_m",
                "target",
                "profile",
                "weather",
                "today",
                "today_s",
                "proposal",
                "proposal_s",
            ]
        )
        report = csv.writer(out)
        report.writerow(
            [
                "place_id",
                "target",
                "destination",
                "profile",
                "weather",
                "proposal",
                *STATUSES,
            ]
        )
        for key in PILOTS:
            print("Building", key, flush=True)
            data, buildings = construct(folder, key)
            paint(data, buildings, folder)
            analyse(data, report, comparison, doors_out, contacts)
            print(data["example"], data["comparison"], flush=True)
            writer.add(data)
            encode(data, folder)
    (folder / "rules.js").write_text("const rules=" + compact(rules()) + ";\n")


def seal(folder):
    if (folder / "SHA256SUMS").exists():
        raise FileExistsError("Already sealed")
    if not (folder / "Mobility.qgz").is_file():
        subprocess.run(
            [sys.executable, "-B", str(HERE / "mobility_project.py"), str(folder)],
            check=True,
        )
    for src, dst in FILES.items():
        shutil.copyfile(HERE / src, folder / dst)
    portable = folder / "simulation"
    portable.mkdir(exist_ok=True)
    for module in ("data", "profiles", "route", "query"):
        shutil.copyfile(
            HERE / f"mobility_{module}.py", portable / f"mobility_{module}.py"
        )
    for doc in ("MOBILITY.md", "MOBILITY-SOURCES.md"):
        text = (
            (HERE.parent / doc)
            .read_text()
            .replace("](data/mobility/", "](")
            .replace("[G2 reference geography](REFERENCE.md)", "G2 reference geography")
            .replace(
                "[steps inside a split-level home](HILLSIDE.md)",
                "steps inside a split-level home",
            )
            .replace(
                "[Market Square journey](data/reference/addresses/Addresses.html#ST-0516/D-0516-10948/Stall%2012)",
                "Market Square journey",
            )
        )
        (folder / doc).write_text(text)
    (folder / "edition.json").write_text(
        json.dumps(
            dict(
                edition=VERSION,
                parent="2026.8-G2",
                manifest_sha256=terrain.SEAL,
                pilots=list(PILOTS),
                type="hypothetical pedestrian scenarios",
            ),
            indent=2,
        )
        + "\n"
    )
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    (folder / "SHA256SUMS").write_text(
        "".join(f"{terrain.digest(p)}  {p.relative_to(folder)}\n" for p in files)
    )
    verify(folder)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["build", "generate", "seal", "verify"])
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    folder = args.folder.resolve()
    if args.command in ("build", "generate"):
        generate(folder)
    if args.command in ("build", "seal"):
        seal(folder)
    if args.command == "verify":
        verify(folder)
