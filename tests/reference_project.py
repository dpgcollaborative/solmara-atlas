"""Relocate and render the three local G2 projects in an isolated QGIS profile."""

import argparse
import os
from pathlib import Path
import tempfile

from osgeo import gdal
import field_project as field


def main(source, views):
    field.VIEWS = {
        key: value
        for key, value in field.VIEWS.items()
        if key.startswith(("addresses/", "climate/"))
    }
    assert len(field.VIEWS) == 3
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    if views:
        views.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=os.environ["AGENT_SCRATCH"]) as work:
        folder = Path(work) / "relocated"
        field.relocate(source, folder)
        app = field.application(Path(work) / "profile")
        try:
            field.check(folder, views)
            project = field.QgsProject.instance()
            for name in ("Addresses", "Housing"):
                project.clear()
                assert project.read(str(folder / "addresses" / f"{name}.qgz"))
                (roads,) = project.mapLayersByName("Roads, trails and ferries")
                kinds = {f["kind"] for f in roads.getFeatures()}
                assert "approach" not in kinds and {"alignment", "ferry"} <= kinds, (
                    name,
                    kinds,
                )
        finally:
            field.QgsProject.instance().clear()
            app.exitQgis()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--views", type=Path)
    args = cli.parse_args()
    main(args.folder.resolve(), args.views)
