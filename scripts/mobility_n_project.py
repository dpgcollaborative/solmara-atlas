"""Portable QGIS project for national M2 walking studies. Run with a package folder."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from xml.etree import ElementTree

from osgeo import gdal
from qgis.PyQt.QtGui import QColor, QPainter
from qgis.core import (
    Qgis,
    QgsBookmark,
    QgsCoordinateReferenceSystem,
    QgsHillshadeRenderer,
    QgsLayerTreeModel,
    QgsMapThemeCollection,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsProperty,
    QgsSingleSymbolRenderer,
    QgsSymbolLayer,
    QgsVectorLayer,
)

from address_build import geom
from address_project import fill
from mobility_project import (
    INK,
    PHASES,
    PROJECT,
    RUST,
    SITES,
    TEAL,
    entrance_labels,
    casing,
    scaled,
)
from study_project import application, ramp
from terrain_project import dot, labels, line, portable_copy, rules

MOSAIC = "terrain/context.vrt"
ISLANDS = "terrain/islands.geojson"
DETAIL = 25000


def catalogue(source):
    raw = (source / "catalogue.js").read_text().strip()
    if not raw.startswith("const catalogue="):
        raise ValueError("Missing catalogue declaration")
    rows = json.loads(raw.partition("=")[2].removesuffix(";"))
    places = {row["key"]: row for row in rows}
    keys = {p.stem for p in (source / "terrain").glob("*.tif")}
    if len(rows) != len(places) or places.keys() != keys:
        raise ValueError("Catalogue and terrain inventory differ")
    if {k for k, row in places.items() if row["pilot"]} != SITES.keys():
        raise ValueError("Wrong pilot inventory")
    return places


def outlines(folder):
    # Preserve the three G2 polygons in their original longitude and latitude.
    source = Path(__file__).resolve().parents[1] / "data/reference/solmara.gpkg"
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        features = [
            dict(
                type="Feature",
                properties={"name": name},
                geometry=geom(blob).__geo_interface__,
            )
            for name, blob in db.execute("SELECT name,geom FROM islands ORDER BY name")
        ]
    (folder / ISLANDS).write_text(
        json.dumps(dict(type="FeatureCollection", features=features)) + "\n"
    )


def mosaic(folder, places):
    # This display mosaic resamples independent local grids. Where patches
    # overlap, S1 sites and the six pilot studies take precedence, in that order.
    order = sorted(
        places, key=lambda k: (places[k]["pilot"], bool(places[k]["terraces"]), k)
    )
    files = [str(folder / "terrain" / f"{k}.tif") for k in order]
    path = folder / MOSAIC
    with (
        gdal.ExceptionMgr(),
        gdal.BuildVRT(str(path), files, strict=True, resampleAlg="bilinear") as vrt,
    ):
        if vrt.GetSpatialRef().GetAuthorityCode(None) != "32744":
            raise ValueError("Unexpected terrain projection")
    sources = ElementTree.parse(path).findall(".//SourceFilename")
    if [f.text for f in sources] != [k + ".tif" for k in order] or not all(
        f.get("relativeToVRT") == "1" for f in sources
    ):
        raise ValueError("Non-portable terrain sources")


def relief(group, add, folder):
    path = str(folder / MOSAIC)
    shade = add(group, QgsRasterLayer(path, "Relief · threefold exaggeration", "gdal"))
    light = QgsHillshadeRenderer(shade.dataProvider(), 1, 315, 42)
    light.setZFactor(3)
    light.setOpacity(0.35)
    shade.setRenderer(light)
    shade.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    tint = add(group, QgsRasterLayer(path, "Ground · metres", "gdal"))
    ramp(
        tint,
        [
            (0, "#cadfd5"),
            (80, "#edf1dd"),
            (240, "#f4eed6"),
            (600, "#e8cea7"),
            (1200, "#d4ba91"),
        ],
    )
    # At individual steps a 2 m cell is wider than the whole flight.
    shade.setMaximumScale(125)
    for layer in (shade, tint):
        layer.setScaleBasedVisibility(True)
        layer.setMinimumScale(DETAIL)
        layer.setResamplingStage(Qgis.RasterResamplingStage.Provider)
        layer.dataProvider().setZoomedInResamplingMethod(
            Qgis.RasterResamplingMethod.Cubic
        )
        layer.dataProvider().enableProviderResampling(True)


def national_routes(layer):
    flight = scaled("#ebb050", 1.14)
    flight.setDataDefinedWidth(QgsProperty.fromField("width_m"))
    # Keep the orange flight fill out of the tapered S1 gate ends.
    stroke = flight.symbolLayer(0)
    stroke.setTrimDistanceEndUnit(Qgis.RenderUnit.MapUnits)
    stroke.setDataDefinedProperty(
        QgsSymbolLayer.Property.TrimEnd,
        QgsProperty.fromExpression(
            "if(left(source_id,2)='D-' AND @map_scale<700,0.5,0)"
        ),
    )
    rules(
        layer,
        [
            (
                casing("#94deeb", 1.25, TEAL, "dash"),
                "phase=2 AND barrier=1",
                "Renewed jetty · flood exposure remains",
                0,
            ),
            (
                casing(TEAL, 1.3),
                "phase=2 AND barrier=0 AND kind!='landing'",
                "Proposed work",
                0,
            ),
            (casing("#469e84", 1.25), "phase=2 AND kind='landing'", "Level turn", 0),
            (
                casing("#215699", 1.05, style="dash"),
                "phase=1 AND barrier=1",
                "Flood exposure",
                0,
            ),
            (
                casing("#9c331d", 1.35, style="dash"),
                "phase=1 AND barrier=2",
                "Landslide exposure",
                0,
            ),
            (casing(RUST, 1.28), "kind='threshold'", "Raised threshold", 0),
            (
                casing(RUST, 1.05),
                "phase=1 AND barrier=0 AND kind!='threshold'",
                "Existing section",
                0,
            ),
            (flight, "phase=0 AND steps>0", "Stair flight", 0),
            (
                line("#955580", 0.52, "dot"),
                "kind='gate' AND steps<0",
                "Gate · steps unknown",
                3500,
            ),
            (
                line("#933870", 0.75, "dash"),
                "kind='gate' AND steps=0 AND (width_m IS NULL OR grade_pct IS NULL)",
                "Gate · width or grade unknown",
                3500,
            ),
            (
                line("#5b746b", 0.45, "dash"),
                "kind='gate' AND steps=0 AND width_m IS NOT NULL AND grade_pct IS NOT NULL",
                "Door to gate",
                3500,
            ),
            (
                line("#8b9082", 0.33),
                "phase=0 AND kind='approach'",
                "Shared approach",
                6000,
            ),
            (
                casing("#687d86", 0.75),
                "phase=0 AND kind IN ('main road','local road','bridge','causeway')",
                "Regional road, bridge or causeway",
                0,
            ),
            (
                casing("#38586a", 0.64),
                "phase=0 AND kind IN ('trail','path','lane','link')",
                "Lanes and paths",
                0,
            ),
        ],
    )
    labels(
        layer,
        """CASE
        WHEN phase=0 AND steps>0 THEN concat(steps,' risers · ',round(abs(to_m-from_m),2),' m')
        WHEN kind='ramp' THEN concat('Ramp · ',round(abs(grade_pct),1),'%')
        WHEN kind='landing' AND length_m>3 THEN 'Level turn'
        WHEN kind='jetty' THEN concat('Deck ',width_m,' m wide · flood exposure')
        WHEN kind='slide' THEN 'Slide'
        WHEN kind='retained' THEN 'Retained path'
        WHEN phase!=0 AND kind NOT IN ('entry','pinch','threshold')
            THEN concat(width_m,' m wide', CASE WHEN barrier=1 THEN ' · flood' WHEN barrier=2 THEN ' · slide' ELSE '' END)
        END""",
        INK,
        10,
        9,
        along=True,
    )
    style = layer.labeling().settings()
    style.placement = Qgis.LabelPlacement.Line
    style.mergeLines = True
    style.distUnits = Qgis.RenderUnit.MapUnits
    style.dist = 0.90
    layer.labeling().setSettings(style)


def bookmarks(project, folder, places):
    def save(group, name, view):
        mark = QgsBookmark()
        mark.setGroup(group)
        mark.setName(name)
        mark.setExtent(QgsReferencedRectangle(view, project.crs()))
        if not project.bookmarkManager().addBookmark(mark)[1]:
            raise ValueError(f"Cannot save {name}")

    def focus(x, y, r):
        return QgsRectangle(x - r, y - r * 0.68, x + r, y + r * 0.68)

    country = QgsRectangle()
    for key, p in places.items():
        local = focus(p["x"], p["y"], 540)
        country.combineExtentWith(local)
        save("Places · " + p["province_name"], f"{p['name']} · {key}", local)
    country.scale(1.13)
    save("00 · National overview", "Solmara", country)
    with closing(
        sqlite3.connect((folder / "mobility.gpkg").as_uri() + "?mode=ro", uri=True)
    ) as db:
        for key, p in places.items():
            bounds = QgsRectangle()
            for (blob,) in db.execute(
                "select geom from links where place_id=? and phase=2", (key,)
            ):
                bounds.combineExtentWith(QgsRectangle(*geom(blob).bounds))
            if bounds.isNull():
                raise ValueError(f"Missing proposed work at {key}")
            centre = bounds.center()
            if key in SITES:
                name, subject, radius = SITES[key]
                group = "01 · Pilot works"
                title = f"{name} · {subject}"
            else:
                radius = max(20, bounds.width(), bounds.height())
                group = "Works · " + p["province_name"]
                title = f"{p['name']} · {p['work']} · {key}"
            view = focus(centre.x(), centre.y(), radius)
            save(group, title, view)
            if key == "ST-0904":
                project.viewSettings().setDefaultViewExtent(
                    QgsReferencedRectangle(view, project.crs())
                )
        for name, door, count, blob in db.execute("""
            select s.place_name,s.lane_id,s.steps,l.geom from step_edges s
            join doors d on d.id=s.lane_id
            join links l on l.place_id=s.place_id and l.edge_index=s.edge_index
            where s.step_no=1 order by s.lane_id"""):
            path = geom(blob)
            centre = path.centroid
            radius = max(4, path.length * 1.12)
            save(
                "02 · Terrace steps",
                f"{name} · {count} risers · {door}",
                focus(centre.x, centre.y, radius),
            )


def build(folder, catalogue_rows):
    project = QgsProject.instance()
    project.setTitle("Solmara · Walking across the settlements")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    project.setBackgroundColor(QColor("#e0ebee"))
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        "Fictional M2 pedestrian studies. Choose a place or a terrace stair in Project Bookmarks. "
        "Compare the works in each settlement with Baseline and Proposed map themes. Both include unchanged links. "
        "Graphs can overlap. Use place_id for local joins. Grades follow link direction and risers are numbered uphill. "
        "Local terrain is a display mosaic of 2 m simulations. Open each original grid for analysis. "
        "Beyond these grids the background is plain. Hazard colours show assumed exposure."
    )
    project.setMetadata(meta)
    root = project.layerTreeRoot()

    def add(group, layer, crs="EPSG:32744"):
        if not layer.isValid() or layer.crs().authid() != crs:
            raise ValueError(f"Missing or misprojected layer {layer.name()}")
        project.addMapLayer(layer, False)
        group.addLayer(layer).setExpanded(False)
        return layer

    def vector(group, table, title, display, symbol=None, limit=0, subset=None):
        layer = add(
            group,
            QgsVectorLayer(
                f"{folder / 'mobility.gpkg'}|layername={table}", title, "ogr"
            ),
        )
        if subset and not layer.setSubsetString(subset):
            raise ValueError(f"Invalid phase {subset}")
        layer.setReadOnly(True)
        layer.setDisplayExpression(display)
        if symbol:
            layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        if limit:
            layer.setScaleBasedVisibility(True)
            layer.setMinimumScale(limit)
        return layer

    places = root.addGroup("Destinations and doorways")
    index = vector(
        places,
        "destinations",
        "Primary destinations",
        "concat(place_name,' · ',label)",
        subset="target_index=0",
    )
    index.setScaleBasedVisibility(True)
    index.setMaximumScale(DETAIL)
    pilot_ids = ",".join(f"'{k}'" for k in SITES)
    terrace_ids = ",".join(f"'{k}'" for k, p in catalogue_rows.items() if p["terraces"])
    rules(
        index,
        [
            (dot(RUST, 4.2, "diamond"), f"place_id IN ({pilot_ids})", "Pilot works", 0),
            (
                dot("#71528e", 3.9, "square"),
                f"place_id IN ({terrace_ids})",
                "Terrace study",
                0,
            ),
            (dot(TEAL, 2), "ELSE", "Other destinations", 0),
        ],
    )
    labels(
        index,
        f"CASE WHEN @map_scale<350000 OR place_id IN ({pilot_ids}) OR place_id IN ({terrace_ids}) THEN place_name END",
        INK,
        9,
        10,
    )
    targets = vector(
        places,
        "destinations",
        "Destinations",
        "label",
        dot("#982d4c", 4.4, "diamond"),
        DETAIL,
    )
    labels(targets, "label", INK, 11, 10)
    doors = vector(
        places, "doors", "Doors", "concat(id,' · ',label)", dot(INK, 2.1), 4500
    )
    labels(doors, "CASE WHEN @map_scale < 700 THEN label END", INK, 8, 2)
    detail = root.addGroup("Stair detail · metres")
    steps = vector(
        detail,
        "step_edges",
        "Riser edges",
        "concat('Step ',step_no,' · ',round(top_m,2),' m')",
        scaled("#533615", 0.055),
        700,
    )
    labels(
        steps,
        "CASE WHEN @map_scale<100 AND (step_no=1 OR step_no=steps OR step_no % 5=0) THEN step_no END",
        INK,
        9,
        5,
    )
    placement = steps.labeling().settings()
    placement.geometryGeneratorEnabled = True
    placement.geometryGeneratorType = Qgis.GeometryType.Point
    placement.geometryGenerator = "start_point($geometry)"
    placement.dist = 2
    steps.labeling().setSettings(placement)
    pads = vector(
        detail,
        "landings",
        "Landings",
        "concat(side,' · ',round(elevation_m,2),' m')",
        fill("#fff4d2", "#855223", 0.34),
        700,
    )
    labels(pads, "concat(round(elevation_m,2),' m')", INK, 9, 7)
    settings = pads.labeling().settings()
    settings.placement = Qgis.LabelPlacement.Horizontal
    pads.labeling().setSettings(settings)
    group = root.addGroup("Walking links · choose one phase")
    layers = {}
    for phase, title in PHASES.items():
        colour = TEAL if phase == 2 else RUST
        gates = vector(
            group,
            "links",
            title + " · entries",
            "source_id",
            line(colour, 0.5),
            3000,
            f"phase={phase} AND kind IN ('entry','pinch','threshold')",
        )
        entrance_labels(gates, colour)
        layer = vector(
            group,
            "links",
            title,
            "concat(kind,' · ',source_id,' · ',round(length_m,2),' m')",
            limit=DETAIL,
            subset=f"phase IN (0,{phase})",
        )
        national_routes(layer)
        layers[phase] = (layer, gates)
    terrain = root.addGroup("Local terrain · 2 m simulation")
    terrain.setExpanded(False)
    relief(terrain, add, folder)
    coast = add(
        terrain,
        QgsVectorLayer(str(folder / ISLANDS), "Island outlines", "ogr"),
        "EPSG:4326",
    )
    coast.setReadOnly(True)
    coast.setDisplayExpression("name")
    coast.setRenderer(QgsSingleSymbolRenderer(fill("#faf6e9", "#5d8e90", 0.26)))
    landmarks = coast.extent()
    if landmarks.isNull():
        raise ValueError("Missing G2 islands")
    bookmarks(project, folder, catalogue_rows)
    model = QgsLayerTreeModel(root)
    for phase in (2, 1):
        for i, pair in layers.items():
            for layer in pair:
                root.findLayer(layer.id()).setItemVisibilityChecked(i == phase)
        project.mapThemeCollection().insert(
            PHASES[phase],
            QgsMapThemeCollection.createThemeFromCurrentState(root, model),
        )
    if not project.write(str(folder / PROJECT)):
        raise ValueError(project.error())


def main(source):
    for name in (PROJECT, MOSAIC, ISLANDS):
        if (source / name).exists() or (source / name).is_symlink():
            raise FileExistsError(source / name)
    places = catalogue(source)
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    with tempfile.TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as directory:
        folder = Path(directory) / "national"
        (folder / "terrain").mkdir(parents=True)
        for path in ["mobility.gpkg", *(f"terrain/{key}.tif" for key in places)]:
            shutil.copyfile(source / path, folder / path)
        outlines(folder)
        mosaic(folder, places)
        app = application(Path(directory) / "profile")
        try:
            build(folder, places)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        for name in (MOSAIC, ISLANDS):
            shutil.copyfile(folder / name, source / name)
        portable_copy(folder / PROJECT, source / PROJECT)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    main(cli.parse_args().folder.resolve())
