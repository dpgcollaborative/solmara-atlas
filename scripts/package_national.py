"""Bundle the verified national model, rebuild inputs, guides and tests for offline use."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import national_catalog as nc


def build(path):
    if path.exists():
        raise FileExistsError(path)
    root = nc.ROOT
    data = root / "data/national"
    nc.verify(data)
    catalog = json.loads((data / "catalog.json").read_text())
    if catalog["release"] != nc.RELEASE:
        raise ValueError("Check the national release before packaging")
    nc.validate_sources(root, catalog["inputs"])
    prefix = "Solmara-" + nc.RELEASE + "/"
    files = set(catalog["inputs"])
    files.update(p.relative_to(root).as_posix() for p in nc.check_files(data))
    files.update(
        [
            "data/national/SHA256SUMS",
            "data/source/solmara-2026.4.gpkg",
            "data/context/travel-times.csv",
            "LICENSE",
            "licenses/Azgaar-MIT.txt",
            "NATIONAL.md",
            "HOMES.md",
            "RELIEF.md",
            "RIVERS.md",
            "TERRAIN.md",
            "FIRST-MILE.md",
            "PLANNING.md",
            "TRANSPORT.md",
            "examples/crossing-access.csv",
            "examples/Crossings.html",
            "scripts/crossing_view.html",
            "tests/crossings.mjs",
            "scripts/crossing_access.py",
            "scripts/package_national.py",
            "tests/crossing_access.py",
            "tests/package_national.py",
            "tests/national.mjs",
            "tests/national_relief.mjs",
        ]
    )
    files.update("tests/" + p.name for p in (root / "tests").glob("national_*.py"))
    for name in files:
        p = root / name
        if not p.is_file() or p.resolve() != p or not p.is_relative_to(root):
            raise ValueError(f"Missing or nonlocal resource: {name}")
    with ZipFile(path, "x", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr(
            prefix + "README.md",
            f"""# Solmara national atlas · {nc.RELEASE}

Extract this folder before opening any map. All data are fictional.

- [Inspect terrain and drainage in 3D](data/national/Relief.html)
- [Explore service access and disruptions](data/national/Access.html)
- [Compare the impacts of closing a crossing or ferry](examples/Crossings.html)
- [Open the national QGIS project](data/national/Solmara.qgz)
- [Read the model guide, assumptions, checks and rebuild instructions](NATIONAL.md)

Keep the contents of `data/national` together. The included Python commands run from this directory.
""",
        )
        for name in sorted(files):
            archive.write(root / name, prefix + name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="A new ZIP filename")
    build(parser.parse_args().archive)
