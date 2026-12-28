"""Build the portable G2 field project from the current register and walks."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import shutil
import tempfile

from osgeo import gdal, ogr, osr
from qgis.core import QgsProject

import field_project as field
from hillside import BASE, FIELD
from hillside_project import add_levels
import national_catalog as nc
from study_project import application
from terrain_project import portable_copy

ADDRESS = "addresses/addresses.gpkg"
LANDMARKS = ("landmark_changes.csv", "direction_changes.csv", "landmarks.json")


def prepare(source, stage):
    """Reuse only the current landmark wording and its historical aliases."""
    if nc.sha(FIELD / "SHA256SUMS") != BASE:
        raise ValueError("Unexpected field manifest")
    manifest = dict(
        line.split("  ", 1)[::-1]
        for line in (FIELD / "SHA256SUMS").read_text().splitlines()
    )
    (stage / "landmarks").mkdir(parents=True)
    for name in LANDMARKS:
        path = f"landmarks/{name}"
        nc.validate_sources(FIELD, {path: manifest[path]})
        shutil.copyfile(FIELD / path, stage / path)
    for path in (ADDRESS, field.NET, field.PAD, "walks/market_joins.csv"):
        (stage / path).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source / path, stage / path)
    with closing(nc.read(stage / ADDRESS)) as db:
        if db.execute("SELECT version,parent FROM edition").fetchall() not in (
            [("STAGED-A4", "2026.8-G2")],
            [("2026.8-A4", "2026.8-G2")],
        ):
            raise ValueError("Expected the G2 address register")
    # Field details validates every current name, label, place and first
    # contact against the staged register, then reads its actual geometry.
    field.details(stage, stage)
    with closing(nc.read(stage / field.MARKS)) as db:
        db.execute("ATTACH ? AS a", (str(stage / ADDRESS),))
        if db.execute("""SELECT count(DISTINCT r.door_id) FROM directions r
                JOIN a.address_aliases h ON h.door_id=r.door_id
                AND h.kind='alternate' AND h.label=r.previous
                JOIN landmarks l ON l.landmark_id=r.landmark_id AND l.place_id=r.place_id
                WHERE r.label LIKE '% of ' || l.name""").fetchone() != (884,):
            raise ValueError("A4 directions or aliases no longer match their landmarks")
        # A project can be built from A4 alone. When the housing companion is
        # present, it must agree without introducing a second set of directions.
        housing = source / "addresses/housing.gpkg"
        if housing.exists():
            db.execute("ATTACH ? AS h", (housing.resolve().as_uri() + "?mode=ro",))
            if db.execute("""SELECT count(*) FROM landmarks l JOIN h.waymarks w
                    ON w.id=l.landmark_id AND w.geom=l.geom AND w.name=l.name
                    AND w.place_id=l.place_id AND w.previous IS NULL
                    WHERE NOT EXISTS (SELECT 1 FROM h.directions)
                    AND EXISTS (SELECT 1 FROM h.housing_edition WHERE parent='2026.8-A4')
                    """).fetchone() != (72,):
                raise ValueError("H3 disagrees with the A4 landmark register")
    with closing(nc.read(stage / field.JOINS)) as db:
        db.execute("ATTACH ? AS patch", (str(stage / field.NET),))
        db.execute(
            "ATTACH ? AS national",
            ((source / "solmara.gpkg").resolve().as_uri() + "?mode=ro",),
        )
        if db.execute("""SELECT count(DISTINCT j.walk_id) FROM joins j
                JOIN patch.net_edges p ON p.id=j.edge_id
                JOIN national.net_edges n ON n.id=p.id AND n.kind=p.kind AND n.name=p.name
                WHERE p.kind <> 'approach'""").fetchone() != (10,):
            raise ValueError("Expected ten G2 first contacts on the public network")


def build(stage):
    project = QgsProject.instance()
    field.build(stage)
    project.mapLayersByName("Remaining A3 plan")[0].setName("Remaining A4 plan")
    project.setTitle("Solmara · From door to street · 2026.8-G2")
    meta = project.metadata()
    meta.setAbstract(
        "2026.8-A4 doors and walks. Use theme 02 for both Alvindi and Onvera. "
        "Internal risers are separate from the public approach. " + meta.abstract()
    )
    project.setMetadata(meta)
    if not project.write():
        raise ValueError(project.error())
    project.clear()
    add_levels(stage)


def main(source):
    if (
        source.is_relative_to(FIELD.parent)
        or any(
            (source / name).exists()
            for name in ("SHA256SUMS", "landmarks", field.PROJECT, field.JOINS)
        )
        or (source / "walks").is_symlink()
    ):
        raise FileExistsError("Use a fresh G2 staging folder outside data")
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    gdal.UseExceptions()
    ogr.UseExceptions()
    osr.UseExceptions()
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
        stage = Path(directory) / "field"
        prepare(source, stage)
        app = application(Path(directory) / "profile")
        try:
            build(stage)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        output = Path(directory) / field.PROJECT
        portable_copy(stage / field.PROJECT, output)
        shutil.copytree(stage / "landmarks", source / "landmarks")
        for path, dest in ((stage / field.JOINS, field.JOINS), (output, field.PROJECT)):
            with path.open("rb") as src, (source / dest).open("xb") as dst:
                shutil.copyfileobj(src, dst)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    main(cli.parse_args().field.resolve())
