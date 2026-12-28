"""Derive the shareable S1 country package from the sealed field edition.

Run with QGIS Python. Never update a sealed directory in place. The archive
includes a separate verifier that needs only the Python standard library.
"""

import argparse
import csv
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import field_release as field
import field_weighted
import hillside
from hillside import FIELD, BASE, ROOT, VERSION
import hillside_access
import hillside_climate
import hillside_country
import hillside_survey
import national_catalog as nc


def weighted(folder):
    """Independently recompute the 16,326 origins with both seasonal networks."""
    with tempfile.TemporaryDirectory() as work:
        destination = Path(work)
        shutil.copyfile(folder / "solmara.gpkg", destination / "national.gpkg")
        shutil.copyfile(
            folder / "basemaps/elevation_100m.tif", destination / "elevation_100m.tif"
        )
        field_weighted.build(folder, destination)
        for name in ("walk.csv", "walk.json"):
            if nc.sha(destination / name) != nc.sha(folder / name):
                raise ValueError(f"National weighted results changed at {name}")
        with (destination / "walk.csv").open(newline="") as fp:
            return sum(1 for _ in csv.DictReader(fp))


def prepare(folder):
    """Copy only sealed products. Build fresh site and travel outputs."""
    folder = folder.resolve()
    if nc.sha(FIELD / "SHA256SUMS") != BASE:
        raise ValueError("Unexpected field archive")
    if folder.exists() or folder.is_relative_to(FIELD):
        raise FileExistsError("Choose a fresh path outside the field archive")
    field.verify(FIELD, source=True)
    folder.mkdir()
    for path in sorted(field.products(FIELD)):
        rel = path.relative_to(FIELD)
        if rel.parts[0] in ("SHA256SUMS", "terraces", "walks"):
            continue
        target = folder / rel
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(path, target)
    before = field.read(FIELD / "terraces/terraces.json")
    after = hillside.build(folder / "terraces")
    audit = hillside_survey.audit(folder)
    nc.write(folder / "terraces/survey.json", audit)
    if set(audit["revised"]) != set(after["split"]):
        raise ValueError("Independent survey and layout selection disagree")
    print("Independently checked terraces", len(audit["sites"]), flush=True)
    report = hillside_access.build(folder)
    shutil.copyfile(
        FIELD / "walks/market_joins.gpkg", folder / "walks/market_joins.gpkg"
    )
    comparison = field.read(folder / "walks/hillside.json")
    if comparison["changed_walks"] or comparison["before"] != comparison["after"]:
        raise ValueError("A local building changed a door-to-service route")
    print("Complete approach simulation", report["walks"], flush=True)
    sample = weighted(folder)
    print("Seasonal weighted journeys", sample, flush=True)
    hillside_climate.build(folder)
    subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/hillside_project.py"), str(folder)],
        check=True,
    )
    info = field.read(FIELD / "release.json")
    info.update(site_revision=VERSION, field_manifest_sha256=BASE)
    nc.write(folder / "release.json", info)
    country = hillside_country.reconcile(folder)
    nc.write(folder / "country.json", country)
    shutil.copyfile(ROOT / "scripts/hillside_country.py", folder / "verify_country.py")

    def resources(doc):
        rows = [doc["sites"][key] for key in after["split"]]
        return dict(
            cut_m3=round(sum(r["cut_m3"] for r in rows), 4),
            fill_m3=round(sum(r["fill_m3"] for r in rows), 4),
            maximum_m=max(r["max_wall_m"] for r in rows),
        )

    result = dict(
        site_revision=VERSION,
        field_manifest_sha256=BASE,
        as_of=country["as_of"],
        prior=resources(before),
        revised=resources(after),
        sites=len(after["sites"]),
        revised_sites=len(after["split"]),
        residents=country["home_population_revised"],
        maximum_all_m=after["max_wall_m"],
        internal_risers=sum(r["internal_risers"] for r in after["split"].values()),
        exterior_risers=sum(r["steps"] for r in after["sites"].values()),
        weighted_rows=sample,
        walks=report["walks"],
        changed_walks=comparison["changed_walks"],
        revised_buildings=sorted(after["split"]),
        limits="Synthetic levels on the unchanged 100 m terrain. No structural, cadastral, safety or accessibility determination.",
    )
    nc.write(folder / "hillside.json", result)
    return result


def manifest(folder):
    return {
        name: digest
        for digest, name in (
            line.split("  ", 1)
            for line in (folder / "SHA256SUMS").read_text().splitlines()
        )
    }


def allowed_changes(folder):
    terraces = field.read(folder / "terraces/terraces.json")
    return {
        "index.html",
        "Field.qgz",
        "FIELD.md",
        "release.json",
        "addresses/Addresses.html",
        "terraces/terraces.csv",
        "terraces/terraces.gpkg",
        "terraces/terraces.json",
        "climate/terrain_review.csv",
        "climate/climate.gpkg",
        "climate/catalog.json",
        "climate/summary.json",
        "climate/SHA256SUMS",
        *(
            f"addresses/places/{terraces['sites'][key]['place_id']}.js"
            for key in terraces["split"]
        ),
    }


def check_products(folder):
    """Everything outside the reviewed changes must match the pinned parent."""
    if nc.sha(FIELD / "SHA256SUMS") != BASE:
        raise ValueError("Unexpected baseline")
    original, built = manifest(FIELD), manifest(folder)
    allowed = allowed_changes(folder)
    additions = {
        "Country.html",
        "country.json",
        "verify_country.py",
        "HILLSIDE.md",
        "hillside.json",
        "terraces/survey.json",
        "walks/hillside.json",
    }
    changed = {name for name, h in original.items() if h != built.get(name)}
    if changed != allowed or set(built) != set(original) | additions:
        raise ValueError(
            f"Unexpected edition changes {sorted((allowed ^ changed) | (set(built) ^ (set(original) | additions)))}"
        )
    return len(changed)


def verify(folder):
    result = field.verify(folder, source=True)
    country = hillside_country.verify(folder)
    release = field.read(folder / "release.json")
    if release["site_revision"] != VERSION or release["field_manifest_sha256"] != BASE:
        raise ValueError("Unrecognised site revision")
    if field.read(folder / "terraces/survey.json") != hillside_survey.audit(folder):
        raise ValueError("Survey differs from the distributed surfaces")
    links = field.Links()
    links.feed((folder / "Country.html").read_text())
    if not links.files <= manifest(folder).keys():
        raise ValueError("Country overview points outside its edition")
    return dict(
        result,
        site_revision=country["site_revision"],
        households=country["households"],
        changed_files=check_products(folder),
        manifest_sha256=nc.sha(folder / "SHA256SUMS"),
    )


def finish(folder):
    """Attach the site views, source lineage and local country verifier."""
    import hillside_view
    import hillside_overview

    if (folder / "SHA256SUMS").exists():
        raise FileExistsError("Use a fresh build")
    hillside_view.build(folder)
    hillside_overview.build(folder)
    guide = (ROOT / "HILLSIDE.md").read_text()
    (folder / "HILLSIDE.md").write_text(
        guide.replace(
            "[reference atlas](data/reference/Field.html#terraces/0) shows their setting in the G2 settlement plans",
            "[field atlas](index.html#terraces/0) shows the comparison with the earlier A3 settlement plans",
        )
    )
    # Keep historical build instructions in the original edition only.
    old = (FIELD / "FIELD.md").read_text()
    before = old.index("The 26 homes retain")
    after = old.index("### Inland directions", before)
    field_doc = (
        old[:before]
        + guide.split("## Hillside designs\n\n")[1].split("## Reuse")[0]
        + old[after:]
    )
    field_doc = (
        field_doc.split("## Reproduce and verify")[0]
        .replace("# Solmara field atlas 2026.8", f"# Solmara field atlas {VERSION}")
        .replace("under `data/field/`", "in this folder")
        .replace(
            "Compare the natural ground with the proposed floor and stepped or sloping approach.",
            "On a split site choose **Stair section** to see how the two levels follow the ground.",
        )
    )
    field_doc = field_doc.replace(
        "The dashed section shows the original slope. Vertical scales vary between sites.",
        "The dashed brown line shows the original slope. Split sections use the same scale on both axes.",
    )
    field_doc += "## Reproduce and verify\n\nOpen [the country overview](Country.html) to locate a place. See [the site revision](HILLSIDE.md) for reproduction and verification.\n"
    (folder / "FIELD.md").write_text(field_doc.replace("(data/hillside/", "("))
    info = field.read(folder / "release.json")
    for path in [
        ROOT / "HILLSIDE.md",
        FIELD / "SHA256SUMS",
        *sorted((ROOT / "scripts").glob("hillside*")),
    ]:
        if path.is_file():
            info["sources"][path.relative_to(ROOT).as_posix()] = nc.sha(path)
    nc.write(folder / "release.json", info)
    nc.seal(folder, field.products(folder))
    return verify(folder)


def build(target):
    """Copy the finished edition only after full checks in a fresh staging area."""
    target = target.resolve()
    if target.exists() or target.is_relative_to(FIELD):
        raise FileExistsError("Choose a fresh output directory")
    with tempfile.TemporaryDirectory() as work:
        staging = Path(work) / "country"
        prepare(staging)
        report = finish(staging)
        shutil.copytree(staging, target)
        field.check_tree(target)
    return report


def bundle(folder, path):
    if path.exists() or path.resolve().is_relative_to(folder.resolve()):
        raise FileExistsError("Choose a new archive outside the country directory")
    verify(folder)
    with ZipFile(path, "x", compression=ZIP_DEFLATED, compresslevel=5) as z:
        for f in sorted(field.products(folder)):
            z.write(f, f"Solmara-{VERSION}/" + f.relative_to(folder).as_posix())
    with ZipFile(path) as z:
        if bad := z.testzip():
            raise ValueError(f"Invalid archive member {bad}")
    return dict(bytes=path.stat().st_size, sha256=nc.sha(path))


if __name__ == "__main__":
    import json

    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for name in ("build", "verify", "bundle"):
        sub = commands.add_parser(name)
        sub.add_argument("folder", type=Path)
        if name == "bundle":
            sub.add_argument("zip", type=Path)
    args = cli.parse_args()
    directory = args.folder.resolve()
    if args.action == "bundle":
        report = bundle(directory, args.zip)
    elif args.action == "build":
        report = build(directory)
    else:
        report = verify(directory)
    print(json.dumps(report, indent=2))
