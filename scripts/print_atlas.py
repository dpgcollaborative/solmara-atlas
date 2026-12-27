"""Print the portable base project's two layouts with QGIS Python."""

import argparse
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from osgeo import gdal
from qgis.PyQt.QtGui import QFont
from qgis.core import QgsApplication, QgsLayoutExporter, QgsProject

ROOT = Path(__file__).resolve().parents[1]


def render(directory, output):
    project = QgsProject.instance()
    if not project.read(str(directory / "solmara.qgz")):
        raise ValueError(project.error())
    for name in ("Rivers", "Relief (m)", "Roads", "Farmland"):
        [layer] = project.mapLayersByName(name)
        if not layer.isValid() or not layer.featureCount():
            raise ValueError(f"Unpopulated layer {name}")
    for title, image in (
        ("Country", "country.png"),
        ("Marindi valley", "marindi-valley.png"),
    ):
        layout = project.layoutManager().layoutByName(title)
        if not layout:
            raise ValueError(f"Missing layout {title}")
        page = QgsLayoutExporter(layout).renderPageToImage(0, dpi=180)
        if page.isNull() or not page.save(str(output / image)):
            raise ValueError(f"Cannot render {title}")
        print(title, page.width(), page.height())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/qgis")
    parser.add_argument("--output", type=Path, default=ROOT / "maps")
    args = parser.parse_args()
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    app = QgsApplication([], False)
    app.setFont(QFont("Arial"))
    app.initQgis()
    with TemporaryDirectory() as work:
        folder = Path(work)
        for file in ("solmara.gpkg", "solmara.qgz"):
            shutil.copyfile(args.directory / file, folder / file)
        try:
            render(folder, args.output)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
