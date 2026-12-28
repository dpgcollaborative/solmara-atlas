"""Create, verify or bundle a new, offline Solmara field edition. Never replace a release."""

import argparse
from contextlib import closing
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import national_catalog as nc

ROOT = Path(__file__).resolve().parents[1]
EDITION = "2026.8"
REQUIRED = {
    "Field.qgz",
    "Studies.qgz",
    "index.html",
    "Simulations.html",
    "Access.html",
    "Crossings.html",
    "climate/Climate.qgz",
    "climate/Climate.html",
    "explorer/index.html",
    "explorer/district.js",
    "addresses/Addresses.html",
    "addresses/Addresses.qgz",
    "addresses/Housing.qgz",
    "cartography/Chart.qgz",
    "cartography/Linework.html",
    "cartography/Simulations.html",
    "market/market.gpkg",
    "market/journeys.json",
    "walks/market_joins.gpkg",
    "walks/effective.csv.gz",
    "landmarks/landmarks.gpkg",
    "terraces/terraces.gpkg",
    "solmara.gpkg",
    "FIELD.md",
    "national_transport.py",
    "release.json",
    "SHA256SUMS",
}


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.files = set()

    def handle_starttag(self, tag, attrs):
        item = dict(attrs)
        url = item.get("href" if tag == "a" else "src")
        if url and not url.startswith("#"):
            self.files.add(url.split("#")[0])


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def inputs():
    files = set()
    for pattern in (
        "scripts/field_*",
        "scripts/site_*.py",
        "scripts/address_*",
        "LICENSE",
        "licenses/Azgaar-MIT.txt",
        "FIELD.md",
        "explorer/bake.py",
        "explorer/screen.css",
        "explorer/index.html",
        "miniature/vendor/three/LICENSE",
        "scripts/study_view.*",
        "scripts/study_catalog.py",
        "scripts/current_model.py",
        "scripts/build_national.py",
        "scripts/care_*.py",
        "scripts/water_supply.py",
        "scripts/national_explorer.html",
        "data/national/*.tif",
        "scripts/map_*.py",
        "scripts/national_*.py",
        "scripts/climate_*",
        "scripts/crossing_*",
        "scripts/place_setting.py",
        "data/addresses/*.gpkg",
        "data/addresses/*.qgz",
        "data/current/SHA256SUMS",
        "data/climate/SHA256SUMS",
        "data/cartography/chart.gpkg",
        "data/cartography/audit.json",
        "data/cartography/Chart.qgz",
        "data/cartography/Linework.html",
        "data/country/facility-travel.csv",
    ):
        files.update(p for p in ROOT.glob(pattern) if p.is_file())
    viewer = ROOT / "explorer"
    tags = Links()
    tags.feed((viewer / "index.html").read_text())
    for name in tags.files:
        if name.endswith(".js") and name != "district.js":
            files.add((viewer / name).resolve())
    return {p.relative_to(ROOT).as_posix(): nc.sha(p) for p in sorted(files)}


def products(folder):
    return {
        p.resolve() for p in folder.rglob("*") if p.is_file() and p.name != ".DS_Store"
    }


def check_tree(folder):
    folder = folder.resolve()
    present = products(folder) - {folder / "SHA256SUMS"}
    verified = nc.check_files(folder)
    if present != verified:
        raise ValueError(
            f"Unregistered or missing product {next(iter(present ^ verified))}"
        )
    return verified


def verify(folder, source=False):
    folder = folder.resolve()
    files = check_tree(folder)
    names = {f.relative_to(folder).as_posix() for f in files}
    if missing := REQUIRED - names - {"SHA256SUMS"}:
        raise ValueError(f"Missing field data {sorted(missing)}")
    info = read(folder / "release.json")
    cat = read(folder / "catalog.json")
    if info["edition"] != EDITION or (cat["parent"], cat["release"]) != (
        "2026.7",
        EDITION,
    ):
        raise ValueError("Unexpected national edition")
    package = folder / "solmara.gpkg"
    if source:
        nc.validate_sources(ROOT, info["sources"])
        for name, value in cat["inputs"].items():
            actual = (
                folder / name.removeprefix("data/field/")
                if name.startswith("data/field/")
                else ROOT / name
            )
            if nc.sha(actual) != value:
                raise ValueError(f"Model input differs {name}")
        if nc.describe(package) != cat["layers"]:
            raise ValueError("Layer digest mismatch")
    nc.validate_links(package, cat["joins"])
    with closing(nc.read(package)) as db:
        if dict(db.execute("SELECT id,sha256 FROM model_inputs")) != cat["inputs"]:
            raise ValueError("Mixed source manifests")
        expected = {k: (r["count"], r["sha256"]) for k, r in cat["layers"].items()}
        if {
            k: (n, h)
            for k, n, h in db.execute("SELECT id,features,digest FROM model_layers")
        } != expected:
            raise ValueError("Mixed layer revisions")
        if db.execute(
            "SELECT id,parent FROM model_releases ORDER BY fid DESC LIMIT 1"
        ).fetchone() != (EDITION, "2026.7"):
            raise ValueError("Missing version history")
    parent = package
    for name, table, edition, source_release in (
        ("addresses", "edition", "2026.8-A3", EDITION),
        ("housing", "housing_edition", "2026.8-H2", "2026.8-A3"),
    ):
        path = folder / "addresses" / (name + ".gpkg")
        with closing(nc.read(path)) as db:
            if db.execute(f"SELECT version,parent,sha256 FROM {table}").fetchall() != [
                (edition, source_release, nc.sha(parent))
            ]:
                raise ValueError(f"Mixed address or housing edition {name}")
        parent = path
    for field in ("climate", "cartography"):
        nc.check_files(folder / field)
        catalog = read(
            folder / field / ("catalog.json" if field == "climate" else "audit.json")
        )
        nc.validate_sources(folder, catalog["inputs"])
    nc.validate_sources(
        folder / "studies/water", read(folder / "studies/water/audit.json")["outputs"]
    )
    links = Links()
    links.feed((folder / "index.html").read_text())
    if not links.files <= names:
        raise ValueError(f"Missing local links {links.files - names}")
    summary = read(folder / "walks/summary.json")
    if summary["residents"] != read(folder / "summary.json")["residents"]:
        raise ValueError("Inconsistent population")
    return dict(
        edition=EDITION,
        files=len(files),
        projects=len(list(folder.rglob("*.qgz"))),
        places=cat["layers"]["places"]["count"],
        walks=summary["walks"],
    )


def seal(folder):
    folder = folder.resolve()
    if (folder / "SHA256SUMS").exists():
        raise FileExistsError("Field manifest already exists")
    for p in (ROOT / "FIELD.md", ROOT / "scripts/national_transport.py"):
        shutil.copyfile(p, folder / p.name)
    nc.write(
        folder / "release.json",
        dict(
            edition=EDITION,
            parent="2026.7",
            addresses="2026.8-A3",
            housing="2026.8-H2",
            climate="2026.8-C2",
            sources=inputs(),
            status="Fictional geography. Source paths are relative to the Atlas checkout. Product paths in SHA256SUMS are relative to this folder.",
            intermediate="Water and channel audits fingerprint the pre-integration working network as national.gpkg. Use solmara.gpkg for queries.",
        ),
    )
    nc.seal(folder, products(folder))
    return verify(folder, True)


def bundle(folder, destination):
    if destination.exists() or destination.resolve().is_relative_to(folder.resolve()):
        raise FileExistsError("Choose a new ZIP path outside the edition")
    folder = folder.resolve()
    verify(folder)
    base = "Solmara-" + EDITION
    with ZipFile(
        destination, "x", compression=ZIP_DEFLATED, compresslevel=4
    ) as archive:
        for path in sorted(products(folder)):
            archive.write(path, base + "/" + path.relative_to(folder).as_posix())
    with ZipFile(destination) as archive:
        if failure := archive.testzip():
            raise ValueError(f"Archive read-back error {failure}")
    return dict(bytes=destination.stat().st_size, sha256=nc.sha(destination))


def build(target, python):
    if target.exists():
        raise FileExistsError(f"Target exists {target}")
    python = python.absolute()
    if not python.is_file():
        raise ValueError(
            "Use a QGIS Python executable with SciPy, NumPy, Shapely, NetworkX and pyproj"
        )
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work).resolve() / "data/field"

        def run(name, *args):
            subprocess.run(
                [
                    str(python),
                    "-B",
                    str(ROOT / "scripts" / f"field_{name}.py"),
                    *args,
                    str(stage),
                ],
                check=True,
            )

        run("network", "prepare")
        run("network", "comparisons")
        run("care")
        subprocess.run(
            [
                "uv",
                "run",
                "--no-project",
                "--python",
                "3.11",
                "--with",
                "owa-epanet==2.3.5",
                "--with",
                "numpy==2.4.3",
                "--with",
                "shapely==2.1.2",
                "python",
                "-B",
                str(ROOT / "scripts/field_water.py"),
                str(stage),
            ],
            check=True,
        )
        run("network", "integrate")
        run("trips")
        run("chart")
        run("climate", "build")
        for task in ("addresses", "explorer", "project", "view"):
            run(task)
        result = seal(stage)
        shutil.copytree(stage, target)
        check_tree(target)
        return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    opts = cli.add_subparsers(dest="action", required=True)
    for task in ("build", "verify", "bundle"):
        sub = opts.add_parser(task)
        sub.add_argument("field", type=Path)
        if task == "build":
            sub.add_argument("--qgis-python", type=Path, required=True)
        elif task == "bundle":
            sub.add_argument("destination", type=Path)
        else:
            sub.add_argument("--source", action="store_true")
    args = cli.parse_args()
    folder = args.field.resolve()
    if args.action == "build":
        result = build(folder, args.qgis_python)
    elif args.action == "verify":
        result = verify(folder, args.source)
    else:
        result = bundle(folder, args.destination)
    print(json.dumps(result, indent=2))
