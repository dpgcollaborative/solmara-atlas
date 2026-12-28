"""Create a portable national edition with both source and scenario releases."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import national_catalog as nc
import package_national
from study_catalog import verify, RELEASE, PRODUCTS


GUIDE = f"""# Solmara national atlas · {RELEASE}

Extract the folder first. This fictional country has 1,318,200 residents and 415 places. All maps open offline.

- [Explore storms, pipes, LTE, hospitals and interrupted journeys](data/current/Simulations.html)
- [Open the national database](data/current/solmara.gpkg) or the [six QGIS map themes](data/current/Studies.qgz)
- [Start with the 415 place records](data/current/current_places.csv) or [compare 216 possible reopenings](data/current/restoration.csv)
- [Read what the four studies found, their assumptions and how to reproduce them](SIMULATIONS.md)
- [Inspect the landscape in 3D](data/national/Relief.html) and [compare the original access scenarios](data/national/Access.html)
- [Explore single-link closures across alternative hospital layouts](examples/Crossings.html)

Preserve the relative folder structure. With Python 3.10 or later, run `python -B scripts/study_catalog.py data/current` here to check the release, parent and study inputs. The root SHA256SUMS also covers guides, scripts and tests. The data are synthetic. Re-running the four analysis tools requires the software and external reference files in each guide.
"""


def build(path):
    if path.exists():
        raise FileExistsError(path)
    root = nc.ROOT
    folder = root / "data/current"
    verify(folder)
    catalog = json.loads((folder / "catalog.json").read_text())
    extra = set(catalog["inputs"])
    extra.update("data/current/" + name for name in PRODUCTS | {"SHA256SUMS"})
    extra.update(
        [
            "SIMULATIONS.md",
            "RUNOFF.md",
            "SURFACE.md",
            "CARE-BARRIERS.md",
            "WATER.md",
            "RADIO.md",
            "CARE.md",
            "STUDY-MAPS.md",
            "scripts/package_studies.py",
            "tests/package_studies.py",
            "tests/studies.mjs",
        ]
    )
    extra.update(
        "tests/" + name + ".py"
        for name in (
            "storm_runoff",
            "surface_balance",
            "surface_plates",
            "care_barriers",
            "water_supply",
            "radio_paths",
            "care_access",
            "study_project",
            "current_model",
        )
    )
    prefix = "Solmara-" + RELEASE + "/"
    old = "Solmara-" + nc.RELEASE + "/"
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "parent.zip"
        package_national.build(source)
        with ZipFile(source) as parent:
            files = extra | {name.removeprefix(old) for name in parent.namelist()} - {
                "README.md"
            }
        for name in files:
            p = root / name
            if (
                not p.is_file()
                or p.resolve() != p
                or not p.is_relative_to(root)
                or name in {"README.md", "SHA256SUMS"}
            ):
                raise ValueError(f"Bad delivery input {name}")
        with ZipFile(path, "x", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            digest = {"README.md": hashlib.sha256(GUIDE.encode()).hexdigest()}
            archive.writestr(prefix + "README.md", GUIDE)
            for name in sorted(files):
                digest[name] = nc.sha(root / name)
                archive.write(root / name, prefix + name)
            archive.writestr(
                prefix + "SHA256SUMS",
                "".join(f"{h}  {n}\n" for n, h in sorted(digest.items())),
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    build(cli.parse_args().archive)
