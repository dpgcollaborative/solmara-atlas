"""Build a separate, portable population and service edition from the pinned Atlas."""

import argparse
import json
from pathlib import Path
import shutil
import csv

import reconcile_verify as rv

ROOT = Path(__file__).resolve().parents[1]


def registers(data, folder):
    source = data / "source/services"
    frozen = folder / "published"
    frozen.mkdir()
    for name in rv.LOCAL | {"published.json", "placements.csv"}:
        shutil.copyfile(source / name, frozen / name)
    contract = json.loads((source / "published.json").read_text())
    for name in contract["files"]:
        rel = Path(name).relative_to("data")
        dest = folder / "registers" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data / rel, dest)
    for name in "households staff premises businesses business-roles timeline rules scenarios case-steps institutions sites budgets resources livelihoods".split():
        shutil.copyfile(
            data / "country" / (name + ".csv"),
            folder / "registers/country" / (name + ".csv"),
        )
    return rv.controls(folder, write=True)


def align_events(folder):
    """Retain G2 outage assumptions and give the health register precedence."""
    events = folder / "population/events"
    src = folder / "registers"
    staff = {
        r["id"]
        for filename in ["country/staff", "country/registration-staff", "health/staff"]
        for r in rv.read(src / (filename + ".csv"))
    }
    for path, key in [
        (events / "timeline.csv", "staff_id"),
        (src / "health/timeline.csv", "staffId"),
    ]:
        if missing := {r[key] for r in rv.read(path) if r[key]} - staff:
            raise ValueError(f"Missing timeline staff {missing}")
    systems = {
        r["facilityId"]: r["connection"]
        for r in rv.read(src / "health/infrastructure.csv")
    }
    path = events / "sites.csv"
    sites = rv.read(path)
    for row in sites:
        row.setdefault("g2_connection", row["connection"])
        row["connection"] = systems.get(row["site_id"], row["g2_connection"])
    with path.open("w", newline="") as stream:
        output = csv.DictWriter(stream, fieldnames=list(sites[0]), lineterminator="\n")
        output.writeheader()
        output.writerows(sites)


def parents(data):
    geo = json.loads((data / "atlas.json").read_text())
    if (geo["current"], geo["root"], geo["manifest_sha256"]) != (
        rv.BASE,
        "reference",
        rv.PARENTS["reference"],
    ):
        raise ValueError("Expected the G2 geography")
    for name, h in rv.PARENTS.items():
        print(name, rv.check_files(data / name, h), "inputs verified", flush=True)


def prepare(data, folder):
    if (
        folder.exists()
        or folder.is_symlink()
        or folder.resolve().is_relative_to(data.resolve())
    ):
        raise FileExistsError("Use a new staging path outside data/")
    parents(data)
    folder.mkdir(parents=True)
    registers(data, folder)
    import population_events
    import reconcile_population
    import reconcile_civil
    import reconcile_population_services
    import reconcile_sites
    import reconcile_sites_doors
    import reconcile_inventory
    import reconcile_journeys
    import reconcile_project
    import reconcile_capacity
    import reconcile_counters
    import reconcile_quality

    ref = data / "reference"
    population = folder / "population"
    sites = folder / "directory"
    args = (data / "country", ref, data / "population", population)
    for builder, inputs in (
        (reconcile_population, args),
        (reconcile_civil, args),
        (reconcile_population_services, args),
        (population_events, (ref, population)),
        (reconcile_sites, (data, ref, data / "infrastructure", sites)),
        (reconcile_sites_doors, (ref, sites, population)),
        (reconcile_inventory, (data, folder)),
        (reconcile_quality, (data, folder)),
        (reconcile_capacity, (data, folder)),
        (reconcile_counters, (data, folder)),
        (reconcile_journeys, (data, folder)),
        (reconcile_project, (folder,)),
    ):
        print(builder.__name__, flush=True)
        builder.build(*inputs)
    align_events(folder)


def seal(folder):
    paths = sorted(p for p in folder.rglob("*") if p.is_file())
    with (folder / "SHA256SUMS").open("x", encoding="utf8") as out:
        for f in paths:
            out.write(f"{rv.sha(f)}  {f.relative_to(folder).as_posix()}\n")
    return rv.sha(folder / "SHA256SUMS")


def selection(folder):
    return dict(
        current=rv.EDITION,
        geography=rv.BASE,
        geography_manifest_sha256=rv.PARENTS["reference"],
        root="reconciled",
        open="reconciled/index.html",
        release="reconciled/reconciled.json",
        manifest_sha256=rv.sha(folder / "SHA256SUMS"),
        as_of="2026-01-01",
    )


def current(data=ROOT / "data"):
    """Read the selected overlay only when its files and geography match."""
    folder = data / "reconciled"
    pointer = json.loads((data / "services.json").read_text())
    if pointer != selection(folder):
        raise ValueError("Unexpected service selection")
    geo = json.loads((data / "atlas.json").read_text())
    if (geo.get("current"), geo.get("root"), geo.get("manifest_sha256")) != (
        rv.BASE,
        "reference",
        rv.PARENTS["reference"],
    ) or rv.sha(data / "reference/SHA256SUMS") != rv.PARENTS["reference"]:
        raise ValueError("The selected geography is incompatible with P2")
    rv.verify(folder, pointer["manifest_sha256"])
    return folder


def compatibility(data, folder):
    def authored(base):
        return {
            r["site_id"]: r
            for r in rv.read(base / "destinations.csv")
            if r["source"] == "authored"
        }

    old = data / "service-journeys"
    journeys = folder / "journeys"
    named = authored(journeys)
    if (
        named != authored(old)
        or len(named) != 14
        or rv.sha(old / "national.csv") != rv.sha(journeys / "national.csv")
    ):
        raise ValueError("Changed destination, door or result for a shared journey")
    for filename in ["journeys.js", "graph.js"]:
        if rv.sha(old / filename) != rv.sha(data / "regional-access" / filename):
            raise ValueError(
                "Regional transport references a different set of service sites"
            )
    current = rv.keyed(folder / "directory/combined.csv", ["site_id"])
    anchors = rv.keyed(folder / "population/events/sites.csv", ["site_id"])
    if len(anchors) != 70:
        raise ValueError("Wrong number of story sites")
    for key, r in anchors.items():
        if any(
            current[key][col] != r[col] for col in ["place_id", "door_id", "address_id"]
        ):
            raise ValueError(f"Story entrance changed for {key}")
    for k, dest in named.items():
        r = anchors[k,]
        door = r["shelter_door_id"] if dest["category"] == "shelter" else r["door_id"]
        if door != dest["door_id"] or r["place_id"] != dest["place_id"]:
            raise ValueError(f"Wrong door at {k}")
    sites = rv.keyed(folder / "directory/sites.csv", ["site_id"])
    for k in anchors.keys() & sites.keys():
        if (
            sites[k]["connection"]
            and anchors[k]["connection"] != sites[k]["connection"]
        ):
            raise ValueError(f"Wrong connection {k}")
    changes = [
        r["site_id"] for r in anchors.values() if r["connection"] != r["g2_connection"]
    ]
    if changes != ["HC-001"]:
        raise ValueError("Unexpected connection replacements")
    return dict(
        story_sites=len(anchors),
        shared_named_destinations=len(named),
        named_ids=sorted(named),
        connection_changes=changes,
        notes={
            "geography": "G2 with A4 H3 C3 and S1. The sealed G2 access studies keep their dated site choices.",
            "coverage": "Use P2 for all current ages, school demand and birth registration. Never mix P1 and P2 denominators.",
            "inventory": "Use combined.csv for current offerings. I1 illustrative hours apply only to retained sites.",
            "journeys": "J2 uses the full health-centre register. J1, R1 and later fare exercises share the 14 named destinations.",
            "registration": "Only permanent counters count. Separate outreach, head offices, permits and identity.",
            "facilities": "Compare public points with placements.csv. Routes end at the stated stop, independent of any symbol.",
            "history": "The 2026.5 map compares town centres. The 70 named facility journeys retain edition-specific timings.",
        },
    )


def guides(folder):
    import re

    (folder / "cases").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "journeys/index.html", folder / "cases/index.html")
    for guide in [*ROOT.glob("*RECONCILED*.md"), ROOT / "JOURNEYS.md"]:

        def convert(match):
            label, href = match.groups()
            if href.startswith(("https://", "#")):
                return match[0]
            if href.startswith("journeys/index.html"):
                href = href.replace("journeys/index.html", "cases/index.html")
            mapped = href.replace("data/reconciled/", "").replace(
                "data/source/services/", "published/"
            )
            mapped = re.sub(
                r"^data/(health|country|context)/", r"registers/\1/", mapped
            )
            target = mapped.split("#")[0]
            if "RECONCILED" in target or (folder / target).exists():
                return f"[{label}]({mapped})"
            return label + " (Atlas repository)"

        text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", convert, guide.read_text())
        (folder / guide.name).write_text(text)
    for source, dest in [
        (ROOT / "LICENSE", "LICENSE"),
        (ROOT / "licenses/Azgaar-MIT.txt", "Azgaar-MIT.txt"),
        (ROOT / "scripts/reconcile_query.py", "query.py"),
        (ROOT / "scripts/reconcile_verify.py", "verify.py"),
    ]:
        shutil.copyfile(source, folder / dest)


def complete(data, folder):
    from reconcile_view import build

    if (folder / "SHA256SUMS").exists() or folder.resolve().is_relative_to(
        data.resolve()
    ):
        raise FileExistsError("Only complete an unsealed private stage")
    audit = compatibility(data, folder)
    build(data / "reference", folder)
    guides(folder)
    meta = dict(
        edition=rv.EDITION,
        geography=rv.BASE,
        as_of="2026-01-01",
        fictional=True,
        sources=rv.PARENTS,
        comparison=rv.controls(folder),
        compatibility=audit,
        open="index.html",
        journeys="journeys/index.html",
        cases="cases/index.html",
        qgis="Services.qgz",
        guide="RECONCILED.md",
        areas="population/area_services.csv",
        settlements="population/places.csv",
        households="population/people.sqlite",
        permanent="directory/sites.csv",
        sites="directory/combined.csv",
        stops="directory/access/centres.csv",
        access="directory/access/places.csv",
        capacity="capacity/national.csv",
        counters="counters/totals.csv",
        history="published/published.json",
        registers="registers",
    )
    (folder / "reconciled.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n"
    )
    digest = seal(folder)
    print(rv.verify(folder, digest)["files"], "service files verified", digest)
    return selection(folder)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "folder",
        type=Path,
        help="New folder outside Atlas data or 'current' to verify the selected services",
    )
    args = cli.parse_args()
    if args.folder == Path("current"):
        print(current())
        raise SystemExit
    target = args.folder.absolute()
    prepare(ROOT / "data", target)
    print(json.dumps(complete(ROOT / "data", target), indent=2))
