"""Rebuild Solmara's physical and service maps together with QGIS Python.

Close the projects before running. Node, SQLite and GDAL must be on PATH.
All builds and validation run on private copies. Only named products in this
checkout are installed. Synchronize dependent applications separately.
"""

import argparse
import filecmp
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory, NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
PRODUCTS = {
    "assets": "atlas-data.js country-data.js health-data.js land-data.js registration-data.js travel-data.js",
    "miniature": "details.js heights.js",
    "maps": "country.png marindi-valley.png",
    "data": "solmara-qgis.zip solmara-web-map.zip",
    "data/context": "mobile-coverage.geojson travel-routes.geojson travel-times.csv travel-times.geojson",
    "data/administrative": "solmara-gazetteer.csv",
    "data/country": "blocks.geojson built-up.geojson farmland.geojson roofs.geojson network.json map.json services.csv services.geojson facility-travel.csv travel.json registration-offices.geojson",
    "data/health": "facilities.geojson facilities.csv catchments.csv staffing.csv infrastructure.csv hospital-access.csv",
    "data/source/services": "placements.csv",
    "data/qgis": "solmara.gpkg solmara.qgz solmara-context.gpkg solmara-context.qgz solmara-country.gpkg",
}


def check_closed(package):
    for suffix in ("-wal", "-journal"):
        journal = Path(str(package) + suffix)
        if journal.exists() and journal.stat().st_size:
            raise ValueError(f"Close the GIS project before replacing {package.name}")


def check_graph(first, second):
    """Land use can depend on the network. The reverse dependency is a bug."""
    with (
        closing(sqlite3.connect(first.as_uri() + "?mode=ro", uri=True)) as a,
        closing(sqlite3.connect(second.as_uri() + "?mode=ro", uri=True)) as b,
    ):
        for table in (
            "rivers",
            "water_reaches",
            "transport_nodes",
            "transport_edges",
            "places",
        ):
            query = f"SELECT * FROM {table} ORDER BY rowid"
            if a.execute(query).fetchall() != b.execute(query).fetchall():
                raise ValueError(f"{table} changed between the two terrain passes")


def run(folder, script, *args, stdout=None):
    command = ["node"] if script.endswith(".mjs") else [sys.executable, "-B"]
    print(script, flush=True)
    subprocess.run(
        [*command, script, *args],
        cwd=folder,
        stdout=stdout,
        check=True,
        env={**os.environ, "GDAL_PAM_ENABLED": "NO", "OGR_SQLITE_JOURNAL": "DELETE"},
    )


def service_files(data):
    """Keep the P2 web and QGIS views together when that edition is selected."""
    paths = [
        data / "reconciled" / name
        for name in ("index.html", "Services.gpkg", "Services.qgz")
    ]
    if not (data / "services.json").is_file() and not any(p.exists() for p in paths):
        return []
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(
                f"Restore the Atlas research files before rebuilding downloads. Missing {path.name}"
            )
    return paths


def copy_inputs(folder):
    """Stage the map inputs, leaving separate national studies in place."""
    views = service_files(ROOT / "data")
    for directory in (
        "assets",
        "licenses",
        "miniature",
        "scripts",
        "tests",
        "data/administrative",
        "data/country",
        "data/context",
        "data/health",
        "data/source",
        "data/geography",
        "data/qgis",
    ):
        shutil.copytree(
            ROOT / directory,
            folder / directory,
            ignore=shutil.ignore_patterns(
                ".*",
                "__pycache__",
                "*.aux.xml",
                "*.gpkg-*",
                "*.qgz~",
                "solmara-web-map.zip",
                "solmara-qgis.zip",
            ),
        )
    for source in [ROOT / "stories.html", ROOT / "LICENSE", *ROOT.glob("*.md")]:
        shutil.copyfile(source, folder / source.name)
    for viewer in (Path("journeys/index.html"), Path("maps/coverage.html")):
        if (ROOT / viewer).is_file():
            (folder / viewer).parent.mkdir()
            shutil.copyfile(ROOT / viewer, folder / viewer)
    for asset in views:
        if asset.suffix == ".gpkg":
            check_closed(asset)
        target = folder / asset.relative_to(ROOT)
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(asset, target)


def stage(folder):
    copy_inputs(folder)
    (folder / "maps").mkdir(exist_ok=True)
    first = folder / "base"
    current = folder / "physical"
    run(folder, "scripts/export_heights.py")
    run(folder, "scripts/build_country.py")
    run(folder, "scripts/export_geography.mjs", first)
    run(folder, "scripts/build_network.py", "--package", first / "solmara.gpkg")
    run(folder, "scripts/build_landuse.py", "--geography", first)
    with (folder / "miniature/details.js").open("w") as details:
        run(folder, "scripts/export_details.mjs", stdout=details)
    run(folder, "tests/geography.mjs", current)
    check_graph(first / "solmara.gpkg", current / "solmara.gpkg")
    run(folder, "scripts/export_scenarios.py", current)
    run(folder, "scripts/terrain_project.py", current)
    run(folder, "tests/terrain_project.py", current, folder / "terrain.png")
    outputs = [
        Path(base) / name for base, names in PRODUCTS.items() for name in names.split()
    ]
    catalog = json.loads((current / "catalog.json").read_text())
    for name in [
        "solmara.gpkg",
        "solmara-terrain.qgz",
        "catalog.json",
        "Solmara-scenarios.geojson",
        *(key + ".tif" for key in catalog["grids"]),
    ]:
        path = Path("data/geography") / name
        shutil.copyfile(current / name, folder / path)
        outputs.append(path)
    run(folder, "scripts/build_atlas.py")
    run(folder, "scripts/build_country.py")
    run(
        folder, "scripts/reconcile_placements.py", "data/source/services/placements.csv"
    )
    run(folder, "scripts/build_health_facilities.py")
    run(folder, "scripts/build_health_map.py")
    run(folder, "scripts/build_registration_map.py")
    run(folder, "scripts/build_population.py", "--check")
    for name in (
        "build_travel",
        "build_hospital_access",
        "build_qgis",
        "print_atlas",
        "package_maps",
    ):
        run(folder, f"scripts/{name}.py")
    for test in (
        "landuse_geography",
        "network_geometry",
        "check_geography",
        "check_itineraries",
    ):
        run(folder, f"tests/{test}.py")
    for test in ("qgis_network", "simulate_access"):
        run(folder, f"tests/{test}.py", "data/geography/solmara.gpkg")
    run(folder, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py")
    return outputs


def install(folder, outputs):
    # Stage across filesystems and atomically replace each changed file. A
    # failed transfer cannot truncate an existing SQLite database or archive.
    for path in outputs:
        if path.suffix == ".gpkg":
            check_closed(ROOT / path)
        if not (folder / path).is_file():
            raise FileNotFoundError(path)
    for path in outputs:
        target = ROOT / path
        if target.is_file() and filecmp.cmp(folder / path, target, shallow=False):
            continue
        with NamedTemporaryFile(dir=target.parent, delete=False) as file:
            with (folder / path).open("rb") as source:
                shutil.copyfileobj(source, file)
        shutil.copymode(folder / path, file.name)
        os.replace(file.name, target)
        print("Updated", path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Run the full staged build without installing outputs",
    )
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        folder = Path(work)
        products = stage(folder)
        if not args.check:
            install(folder, products)
        print(f"Validated {len(products)} outputs")
