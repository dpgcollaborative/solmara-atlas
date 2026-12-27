"""Build the separate P1 planning study in a fresh directory, or verify a previous delivery."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

import population_households as ph
import population_profile as profile
import population_verify as verify

ROOT = profile.ROOT
VERSION = ph.VERSION


def workspace(path):
    path = path.resolve()
    if path.is_relative_to(ROOT):
        raise ValueError("Choose a workspace outside the Atlas checkout")
    if path.exists():
        raise ValueError("Start with a fresh workspace")
    path.mkdir(parents=True)
    return path


def sources():
    from population_events import source

    inputs = [profile.INPUT, *(ph.COUNTRY / (name + ".csv") for name in source())]
    code = [
        path
        for path in (ROOT / "scripts").glob("population_*")
        if path.suffix in (".py", ".js", ".html")
        and path.name != "population_mobility.py"
    ]
    code.extend(
        ROOT / "scripts" / (s + ".py")
        for s in (
            "reference_release",
            "hillside_overview",
            "map_districts",
            "place_setting",
        )
    )

    def hashes(paths):
        return {p.relative_to(ROOT).as_posix(): verify.digest(p) for p in paths}

    return hashes(inputs), hashes(code)


def areas(out):
    base = {row["place_id"]: row for row in ph.read_csv(out / "places.csv")}
    columns = (
        (
            "access/places.csv",
            ("dry60", "rainy60", "coast100", "coast100_rainy_over60", "pyr_cut"),
        ),
        (
            "registration/places.csv",
            ("births", "missed_by_one", "under5_unregistered", "adults_without_card"),
        ),
        (
            "schools/places.csv",
            (
                "primary_demand",
                "secondary_demand",
                "primary_offerings",
                "secondary_offerings",
            ),
        ),
        (
            "events/numbering.csv",
            ("assigned_residents", "inapplicable_residents", "unknown_residents"),
        ),
    )
    fields = [
        "residents",
        "households",
        "age0_4",
        "age6_11",
        "age12_17",
        "age0_17",
        "age18_plus",
        "age65_plus",
        "living_alone",
        "alone65",
        "homes_both",
    ]
    for path, extra in columns:
        records = list(ph.read_csv(out / path))
        if len(records) != len(base) or {r["place_id"] for r in records} != base.keys():
            raise ValueError("Incomplete place crosswalk " + path)
        for r in records:
            base[r["place_id"]].update({k: r[k] for k in extra})
        fields.extend(extra)
    sums = {}
    for p in base.values():
        values = {k: int(p[k]) for k in fields}
        parent = ""
        for level in ("country", "province", "district", "commune"):
            code = "XS" if level == "country" else p[level + "_code"]
            name = "Solmara" if level == "country" else p[level + "_name"]
            sums.setdefault((level, code, name, parent), Counter()).update(values)
            parent = code
    if len(sums) != 83 or len({key[1] for key in sums}) != 83:
        raise ValueError("Check administrative identifiers")
    ph.write_csv(
        out / "areas.csv",
        (
            dict(level=level, code=code, name=name, parent=parent, **values)
            for (level, code, name, parent), values in sorted(
                sums.items(), key=lambda item: item[0][1]
            )
        ),
    )


def manuals(out):
    """Retain local links and give source-only references as paths in the full repository."""
    docs = {file.name: file.name for file in ROOT.glob("POPULATION-*.md")}
    docs["POPULATION.md"] = "README.md"
    docs["COUNTRY-PRIORITIES.md"] = "COUNTRY-PRIORITIES.md"

    def relink(match):
        label, href = match.groups()
        filename, sep, frag = href.partition("#")
        if href.startswith(("https://", "http://", "#")):
            return match.group(0)
        if filename.startswith("data/population/"):
            target = filename.removeprefix("data/population/")
        elif filename in docs:
            target = docs[filename]
        elif filename == "data/population-inputs/profile.json":
            target = "controls.json"
        else:
            return f"{label} (`{filename}` in the Atlas source)"
        return f"[{label}]({target}{sep}{frag})"

    for src, dst in docs.items():
        text = (ROOT / src).read_text(encoding="utf-8")
        text = re.sub(r"\[([^\[\]\n]+)\]\(([^)\n]+)\)", relink, text)
        with (out / dst).open("x", encoding="utf-8") as file:
            file.write(text)


def check_manuals(out):
    for path in out.glob("*.md"):
        for href in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if (
                not href.startswith(("https://", "http://", "#"))
                and not (out / href.split("#")[0]).exists()
            ):
                raise ValueError(f"{path.name} has an unresolved link to {href}")


def seal(ref, out, used):
    if used != sources():
        raise ValueError("Inputs or model code changed during build")
    parent = json.loads((ref / "reference.json").read_text())
    shutil.copyfile(profile.INPUT, out / "controls.json")
    shutil.copyfile(ROOT / "scripts/population_verify.py", out / "verify_population.py")
    shutil.copyfile(ROOT / "scripts/population_query.py", out / "query_population.py")
    manuals(out)
    info = dict(
        edition=VERSION,
        as_of=ph.DATE.isoformat(),
        seed=ph.SEED,
        role="Synthetic population, service and outreach scenarios. Does not select or replace the Atlas reference.",
        parent=dict(
            edition=parent["edition"],
            addresses=parent["addresses"],
            housing=parent["housing"],
            climate=parent["climate"],
            sites=parent["site_revision"],
            manifest_sha256=verify.digest(ref / "SHA256SUMS"),
            reference="data/reference/reference.json",
            reference_sha256=verify.digest(ref / "reference.json"),
        ),
        open="Population.html",
        project="Population.qgz",
        database="people.sqlite",
        counts=dict(
            residents=1318200,
            households=313233,
            occupied_doors=251817,
            places=415,
            named_people=24,
            events=48,
        ),
        geography=dict(
            place="place_id",
            household="household_id",
            home="unit_id",
            entrance="door_id",
            structure="building_id",
            member=["household_id", "member_no"],
            scope="Member number is local to this population realization.",
        ),
        inputs=used[0],
        build=used[1],
        files=verify.products(out),
    )
    verify.check_identity(info)
    ph.write_json(out / "population.json", info)
    check_manuals(out)
    with (out / "SHA256SUMS").open("xb") as file:
        file.write(verify.manifest(verify.products(out)))
    return verify.verify(out)


def build(base):
    from population_access import build as access
    from population_events import build as events
    from population_inventory import build as inventory
    from population_operations import build as operations
    from population_registration import build as registration
    from population_schools import build as schools
    from population_sensitivity import build as sensitivity
    from population_view import build as viewer

    root = workspace(base)
    ref = ph.selected()
    controls = profile.load()
    used = sources()
    out = root / "population"
    ph.build(ref, out, controls)
    access(ref, out)
    schools(ref, out)
    registration(ref, out, controls)
    operations(ref, out, controls)
    inventory(ref, out)
    events(ref, out)
    areas(out)
    print("G2 homes, walks, cases, schools and registration reconciled", flush=True)
    sensitivity(ref, out, controls)
    print("24 population runs complete", flush=True)
    viewer(ref, out)
    subprocess.run(
        [sys.executable, "-B", ROOT / "scripts/population_project.py", ref, out],
        env={
            **os.environ,
            "TMPDIR": str(root),
            "QGIS_CUSTOM_CONFIG_PATH": str(root / "qgis"),
            "GDAL_PAM_ENABLED": "NO",
            "QT_QPA_PLATFORM": "offscreen",
        },
        cwd=ROOT,
        check=True,
    )
    if ph.selected() != ref:
        raise ValueError("G2 changed during build")
    return out, seal(ref, out, used)


def archive(root, path):
    verify.verify(root)
    with zipfile.ZipFile(
        path, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as bundle:
        for name in sorted([*verify.products(root), "SHA256SUMS"]):
            bundle.write(root / name, "Solmara-" + VERSION + "/" + name)
    with zipfile.ZipFile(path) as check:
        if check.testzip() is not None:
            raise ValueError("Unreadable population archive")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["build", "verify", "archive"])
    cli.add_argument("folder", type=Path)
    cli.add_argument("--zip", type=Path)
    args = cli.parse_args()
    if args.command == "build":
        folder, count = build(args.folder)
    else:
        folder = args.folder
        count = verify.verify(folder)
        if args.command == "archive":
            if not args.zip:
                cli.error("archive requires --zip PATH")
            archive(folder, args.zip)
    print(VERSION, count, "files verified", verify.digest(folder / "SHA256SUMS"))
