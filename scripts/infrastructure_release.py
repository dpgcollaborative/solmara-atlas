"""Replay the national I1 scenario in a fresh directory, separate from all parent data."""

import argparse
from contextlib import closing
import json
from importlib import import_module
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import zipfile

from population_release import workspace, check_manuals
import population_verify
import population_households as ph
import infrastructure_verify as iv

STAGES = (
    "banks",
    "markets",
    "public",
    "setting",
    "accounts",
    "sites",
    "access",
    "payday",
    "fallback",
    "local",
    "comparison",
    "economy",
)
SHARED = {"access", "payday", "fallback", "comparison"}
SITES = "b600fb8bfc1f44ffb96ef9e34a778fd7ab3aabf7378eaef73e650d1e248cac43"


def inputs():
    g = ph.selected()
    p = ph.ROOT / "data/population"
    m = ph.ROOT / "data/mobility-national"
    for folder, key in [(g, "reference"), (p, "population"), (m, "mobility")]:
        if iv.digest(folder / "SHA256SUMS") != iv.IDENTITY[key + "_manifest_sha256"]:
            raise ValueError("Unexpected parent " + folder.name)
    population_verify.verify(p)
    return g, p, m


def sources():
    """Record replay inputs separately from the packaged products."""
    files = [
        ph.COUNTRY / n
        for n in (
            "indicators.json",
            "budgets.csv",
            "resources.csv",
            "livelihoods.csv",
            "businesses.csv",
        )
    ]
    scripts = ph.ROOT / "scripts"
    files.extend(
        p
        for p in scripts.glob("infrastructure_*")
        if p.suffix in (".py", ".js", ".html")
    )
    files.extend(
        scripts / (s + ".py")
        for s in (
            "national_transport",
            "reference_release",
            "map_districts",
            "place_setting",
            "hillside_overview",
            "hillside",
            "population_households",
            "population_inventory",
            "population_events",
            "population_verify",
            "population_profile",
            "population_view",
            "population_release",
            "terrain_project",
            "climate_project",
        )
    )
    files.extend(ph.ROOT.glob("INFRASTRUCTURE*.md"))
    return {p.relative_to(ph.ROOT).as_posix(): iv.digest(p) for p in sorted(files)}


def manuals(out):
    docs = {p.name: p.name for p in ph.ROOT.glob("INFRASTRUCTURE-*.md")}
    docs["INFRASTRUCTURE.md"] = "README.md"

    def relink(match):
        label, url = match.groups()
        file, sep, hashmark = url.partition("#")
        if url.startswith(("https://", "http://", "#")):
            return match.group(0)
        if file.startswith("data/infrastructure/"):
            file = file.removeprefix("data/infrastructure/")
        elif file in docs:
            file = docs[file]
        else:
            return f"{label} (`{file}` in the Atlas source)"
        return f"[{label}]({file}{sep}{hashmark})"

    for src, dst in docs.items():
        text = (ph.ROOT / src).read_text(encoding="utf-8")
        text = re.sub(r"\[([^\[\]\n]+)\]\(([^)\n]+)\)", relink, text)
        with (out / dst).open("x", encoding="utf-8") as f:
            f.write(text)


def align(reference, out):
    from hillside_overview import project
    from place_setting import UTM, WGS
    from math import dist

    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        rows = list(
            db.execute(
                "SELECT id,geom FROM net_stops WHERE kind='facility' ORDER BY id"
            )
        )
        coords = {
            r["id"]: g.coords[0] for r, g in zip(rows, project(rows), strict=True)
        }
    delta = []
    for s in ph.read_csv(out / "sites.csv"):
        if s["source"] != "authored":
            continue
        p = coords[s["stop_id"]]
        lon, lat = WGS(*p)
        delta.append(
            dict(
                site_id=s["site_id"],
                place_id=s["place_id"],
                door_id=s["door_id"],
                stop_id=s["stop_id"],
                stop_lon=round(lon, 8),
                stop_lat=round(lat, 8),
                door_lon=s["longitude"],
                door_lat=s["latitude"],
                offset_m=round(
                    dist(p, UTM(float(s["longitude"]), float(s["latitude"]))), 3
                ),
            )
        )
    if len(coords) != len(delta) or len(delta) != 70:
        raise ValueError("Door and stop registers differ")
    ph.write_csv(out / "alignment.csv", delta)


def seal(out, files):
    if files != sources():
        raise ValueError("I1 source changed before sealing")
    manuals(out)
    with (
        (ph.ROOT / "scripts/infrastructure_verify.py").open("rb") as src,
        (out / "verify_infrastructure.py").open("xb") as dst,
    ):
        shutil.copyfileobj(src, dst)
    results = {
        p.relative_to(out).as_posix(): iv.digest(p)
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    if results.keys() != iv.REQUIRED:
        raise ValueError(
            f"Unexpected package inventory {sorted(results.keys() ^ iv.REQUIRED)}"
        )
    if results["sites.csv"] != SITES:
        raise ValueError(
            "A service placement changed. Check dependent exercises before a new edition."
        )
    data = dict(
        **iv.IDENTITY,
        as_of=ph.DATE.isoformat(),
        reference="2026.8-G2",
        population="2026.8-P1",
        mobility="2026.8-M2",
        sites_sha256=SITES,
        crs=["EPSG:4326", "EPSG:32744"],
        currency="XSL",
        interpretation="Fictional scenario. Named examples, hypothetical commercial hosts and centre proxies remain distinct.",
        parent_catalogues=[
            "data/reference/reference.json",
            "data/population/population.json",
            "data/mobility-national/edition.json",
        ],
        source_files=files,
        files=results,
    )
    ph.write_json(out / "infrastructure.json", data)
    check_manuals(out)
    entries = results | {"infrastructure.json": iv.digest(out / "infrastructure.json")}
    with (out / "SHA256SUMS").open("x", encoding="ascii") as f:
        f.writelines(
            f"{checksum}  {name}\n" for name, checksum in sorted(entries.items())
        )
    return iv.verify(out)


def build(root):
    from infrastructure_routes import Homes
    from infrastructure_view import build as viewer

    g, p, m = inputs()
    controls = sources()
    out = workspace(root) / "infrastructure"
    out.mkdir()
    homes = Homes(g)
    for name in STAGES:
        module = import_module("infrastructure_" + name)
        module.build(g, p, out, **({"home": homes} if name in SHARED else {}))
        print(f"{name} complete", flush=True)
    del homes
    align(g, out)
    viewer(g, p, out)
    subprocess.run(
        [
            sys.executable,
            "-B",
            str(ph.ROOT / "scripts/infrastructure_project.py"),
            str(g),
            str(p),
            str(out),
        ],
        check=True,
        env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
    )
    if (g, p, m) != inputs():
        raise ValueError("Parent selection changed")
    return out, seal(out, controls)


def archive(out, target):
    iv.verify(out)
    if target.resolve().is_relative_to(out.resolve()):
        raise ValueError("Keep the archive outside its source")
    with zipfile.ZipFile(
        target, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as bundle:
        for name in sorted(iv.REQUIRED | {"infrastructure.json", "SHA256SUMS"}):
            bundle.write(out / name, "Solmara-" + iv.IDENTITY["edition"] + "/" + name)
    with zipfile.ZipFile(target) as bundle:
        if bundle.testzip() is not None:
            raise ValueError("Archive is unreadable")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["build", "verify", "archive"])
    cli.add_argument("folder", type=Path)
    cli.add_argument("--zip", type=Path)
    args = cli.parse_args()
    if args.command == "build":
        folder, report = build(args.folder)
    else:
        folder = args.folder
        report = iv.verify(folder)
        if args.command == "archive":
            if not args.zip:
                cli.error("archive requires --zip PATH")
            archive(folder, args.zip)
    print(json.dumps(report), iv.digest(folder / "SHA256SUMS"))
