"""Build a new portable Solmara Maps archive with QGIS Python and Node on PATH."""

import argparse
import json
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from maps_qgis_data import ROOT, build, fingerprint

FILES = (
    "Solmara Maps.qgz",
    "Maps.gpkg",
    "Elevation.tif",
    "Land cover.tif",
    "Coast.tif",
    "Runoff.tif",
    "atlas.json",
)


def package(folder, target):
    if (
        json.loads((folder / "atlas.json").read_text())["source_sha256"]
        != fingerprint()
    ):
        raise ValueError("Maps sources changed since this export")
    inputs = {name: folder / name for name in FILES}
    inputs["README.md"] = ROOT / "QGIS-MAPS.md"
    inputs["LICENSE"] = ROOT / "LICENSE"
    inputs["licenses/Azgaar-MIT.txt"] = ROOT / "licenses/Azgaar-MIT.txt"
    for source in inputs.values():
        if not source.is_file():
            raise FileNotFoundError(source)
    with ZipFile(target, "x", compression=ZIP_DEFLATED, compresslevel=5) as archive:
        for name, source in inputs.items():
            archive.write(source, "Solmara Maps/" + name)


def main(target):
    from osgeo import gdal
    from maps_qgis_project import save

    if target.exists():
        raise FileExistsError(target)
    gdal.UseExceptions()
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work) / "maps"
        build(stage)
        save(stage)
        package(stage, target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="New ZIP file")
    main(parser.parse_args().target.resolve())
