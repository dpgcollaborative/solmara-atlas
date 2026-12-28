"""Rebuild the decision comparisons without changing the selected national editions."""

import argparse
from collections import defaultdict
from contextlib import closing
from importlib import import_module
import json
import re
from pathlib import Path
import sqlite3
import subprocess

from population_households import read_csv, write_json, open_db
from reconcile_verify import check_files, sha
from baseline_sources import EMERGENCY, SOURCES

ROOT = Path(__file__).resolve().parents[1]
EDITION = "2026.8-Q1"
MODULES = (
    "series",
    "assignment",
    "hospital",
    "outreach",
    "water",
    "drainage",
    "stress",
)


def parents(data):
    for pointer, edition, name in [
        ("atlas", "2026.8-G2", "reference"),
        ("services", "2026.8-P2", "reconciled"),
    ]:
        p = json.loads((data / (pointer + ".json")).read_text())
        if (p["current"], p["root"], p["manifest_sha256"]) != (
            edition,
            name,
            SOURCES[name],
        ):
            raise ValueError(f"Check the {pointer} selection")
    for package, stamp in SOURCES.items():
        check_files(data / package, stamp)
    for name, digest in EMERGENCY.items():
        if sha(data / "emergency" / name) != digest:
            raise ValueError(f"Reconcile changed emergency inputs first ({name})")


def paths(root):
    return sorted(
        str(p.relative_to(root))
        for p in root.rglob("*")
        if p.is_file() and p.name != "SHA256SUMS"
    )


def verify(folder):
    count = check_files(folder)
    names = [
        line.split("  ", 1)[1]
        for line in (folder / "SHA256SUMS").read_text().splitlines()
    ]
    meta = json.loads((folder / "options.json").read_text())
    if (
        paths(folder) != names
        or meta["parents"] != SOURCES
        or meta["emergency"] != EMERGENCY
        or meta["edition"] != EDITION
    ):
        raise ValueError("Check scenario files and edition")
    return count


def base(data):
    from hillside_overview import project, xy, chart, UTM
    from population_view import hillshade

    reference = data / "reference"
    with closing(open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        rows = list(
            db.execute(
                "select place_id, geom, residents, name from places order by place_id"
            )
        )
        towns = [
            dict(id=r["place_id"], name=r["name"], n=r["residents"], p=xy(g.coords[0]))
            for r, g in zip(rows, project(rows), strict=True)
        ]
        shapes = chart(db)
    if len(towns) != 415 or sum(t["n"] for t in towns) != 1318200:
        raise ValueError("Unexpected national total")
    shapes.pop("bands")
    shapes["relief"] = hillshade(reference)
    shapes["points"] = {
        r["crossing_id"]: xy(UTM(float(r["lon"]), float(r["lat"])))
        for r in read_csv(reference / "climate/storms/crossings.csv")
    }
    shapes["hospitals"] = {
        r["site_id"]: dict(
            name=r["name"],
            location=r["position"],
            point=xy(UTM(float(r["stop_lon"]), float(r["stop_lat"]))),
        )
        for r in read_csv(data / "reconciled/directory/sites.csv")
        if r["service"] == "hospitals"
    }
    return shapes, towns


def lookup(folder, name):
    return json.loads((folder / name).read_text())


def table(folder, name):
    from population_view import numbers

    return [numbers(r) for r in read_csv(folder / name)]


def payload(data, folder):
    shapes, towns = base(data)
    idx = {t["id"]: i for i, t in enumerate(towns)}
    points = list(shapes["points"])
    storms = table(folder, "hospital/storms.csv")
    off = defaultdict(list)
    totals = defaultdict(set)
    for r in read_csv(folder / "hospital/storm_places.csv"):
        key = r["scenario"]
        i = idx[r["place_id"]]
        if i in totals[key] or int(r["residents"]) != towns[i]["n"]:
            raise ValueError(f"Inconsistent storm place {key}")
        totals[key].add(i)
        if not r["minutes"]:
            off[key].append(i)
    for r in storms:
        key = r["scenario"]
        r.update(
            off=off[key],
            x=[points.index(k) for k in r.pop("paused_crossings").split("|") if k],
        )
        if (
            len(totals[key]) != 415
            or sum(towns[i]["n"] for i in r["off"]) != r["isolated"]
            or len(r["x"]) != r["crossings"]
        ):
            raise ValueError(f"Inconsistent storm comparison {key}")
    access = table(folder, "hospital/access.csv")
    reached = {r["scenario"]: [None] * 415 for r in access}
    for r in read_csv(folder / "hospital/access_places.csv"):
        reached[r["scenario"]][idx[r["place_id"]]] = int(r["within60"])
    for r in access:
        r["reached"] = reached[r["scenario"]]
        if sum(r["reached"]) != r["within60"]:
            raise ValueError("Access counts disagree")
    return dict(
        base=shapes,
        places=towns,
        storms=storms,
        access=access,
        proxy=table(folder, "hospital/proxies.csv"),
        walk=lookup(folder, "routes/walks.json"),
        registration=lookup(folder, "outreach/summary.json"),
        outreach=[
            r
            for r in table(folder, "outreach/calendars.csv")
            if r["cancel_months"] == "02+11"
        ],
        assignment=lookup(folder, "assignment/summary.json"),
        school=table(folder, "assignment/school_fit.csv"),
        population=lookup(folder, "population/summary.json"),
        cohorts=table(folder, "population/cohorts.csv"),
        history=lookup(folder, "population/replay.json"),
        **supplements(folder),
        files=[
            f
            for f in paths(folder)
            if f.endswith((".csv", ".csv.gz", ".json", ".geojson"))
            and f != "options.json"
        ],
    )


def supplements(folder):
    result = {}
    for name in ("water", "stress", "drainage"):
        if (folder / name / "summary.json").exists():
            result[name] = lookup(folder, name + "/summary.json")
    if "water" in result:
        result["supply"] = table(folder, "water/places.csv")
    if "drainage" in result:
        from hillside_overview import xy, UTM

        rows = lookup(folder, "drainage/changes.geojson")["features"]

        def line(points):
            return "M" + " ".join(
                f"{x:.1f},{y:.1f}" for x, y in (xy(UTM(*p)) for p in points)
            )

        result["riverLines"] = {
            k: "".join(
                line(f["geometry"]["coordinates"])
                for f in rows
                if f["properties"]["layer"] == k
                and f["geometry"]["type"] == "LineString"
            )
            for k in ("current", "terrain")
        }
        result["catchments"] = table(folder, "drainage/places.csv")
    if "stress" in result:
        result["years"] = table(folder, "stress/dry_years.csv")
    return result


def page(data, folder):
    tpl = (ROOT / "scripts/baseline_options.html").read_text()
    if tpl.count("__ARCHIVE__") != 1:
        raise ValueError("Missing or repeated scenario data")
    value = json.dumps(
        payload(data, folder),
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    return tpl.replace("__ARCHIVE__", value.replace("<", r"\u003c"))


def finish(data, folder):
    if (folder / "SHA256SUMS").exists():
        raise ValueError("Use a fresh folder")
    for module in (*MODULES, "routes"):
        folder_name = "population" if module == "series" else module
        if not (folder / folder_name / "summary.json").is_file():
            raise ValueError(f"Missing comparison for {module}")
    for document in ("LICENSE", "licenses/Azgaar-MIT.txt"):
        with (folder / Path(document).name).open("xb") as target:
            target.write((ROOT / document).read_bytes())
    for name in (
        "BASELINE-OPTIONS",
        "HOSPITAL-SCENARIOS",
        "OUTREACH-SCENARIOS",
        "ASSIGNMENT-SCENARIOS",
        "STRESS-SCENARIOS",
        "DRAINAGE-SCENARIOS",
        "WATER-SCENARIOS",
    ):
        guide = name + ".md"
        with (folder / guide).open("x") as f:
            text = (ROOT / guide).read_text().replace("](data/baseline-options/", "](")

            def local_link(match):
                label, doc = match.groups()
                if doc.endswith("-SCENARIOS.md") or doc == "BASELINE-OPTIONS.md":
                    return match[0]
                return f"{label} (Atlas source guide, `{doc}`)"

            f.write(re.sub(r"\[([^\]]+)\]\(([A-Z0-9-]+\.md)\)", local_link, text))
    with (folder / "index.html").open("x") as f:
        f.write(page(data, folder))
    write_json(
        folder / "options.json",
        dict(
            edition=EDITION,
            parents=SOURCES,
            emergency=EMERGENCY,
            as_of="2026-01-01",
            open="index.html",
            scope="Fictional alternatives on G2 and P2. No change to geography, policy or service rosters.",
        ),
    )
    with (folder / "SHA256SUMS").open("x") as f:
        for name in paths(folder):
            print(sha(folder / name), name, sep="  ", file=f)
    return verify(folder)


def build(data, folder):
    if (
        folder.exists()
        or folder.is_symlink()
        or any((p / "SHA256SUMS").exists() for p in folder.parents)
    ):
        raise ValueError("Choose a fresh output directory outside any sealed edition")
    parents(data)
    folder.mkdir()
    for module in MODULES:
        print("Building", module, flush=True)
        import_module("baseline_" + module).build(data, folder)
    subprocess.run(
        [
            "mise",
            "exec",
            "--",
            "node",
            str(ROOT / "scripts/baseline_access.cjs"),
            str(data),
            str(folder / "routes"),
        ],
        check=True,
        cwd=ROOT,
    )
    return finish(data, folder)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["build", "verify"])
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    target = args.folder.absolute()
    n = verify(target) if args.command == "verify" else build(ROOT / "data", target)
    print(f"Verified {n} files for {EDITION}")
