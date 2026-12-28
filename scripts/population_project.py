"""Publish the P1 scenario as four GIS layers and a portable, offline QGIS project."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from population_households import DATE, G2, VERSION, open_db, read_csv
from reference_release import EDITION, digest

PROJECT = "Population.qgz"
PACKAGE = "Population.gpkg"
ADMIN = (
    ("adm3", "communes", "commune", 66),
    ("adm2", "districts", "district", 12),
    ("adm1", "provinces", "province", 4),
)
LOCATION = (
    "place_id name place_type zone commune_code commune_name district_code "
    "district_name province_code province_name"
).split()
AGE = {"0-4": "age0_4", "65+": "age65_plus"}
EDITION_FIELDS = dict(edition=VERSION, reference=EDITION, as_of=DATE.isoformat())


def joined(folder):
    """Keep each count once. Reject mismatched keys and shared fields before mapping."""
    places = {}
    for section in ("", "registration", "schools", "access"):
        seen = set()
        for row in read_csv(folder / section / "places.csv"):
            key = row["place_id"]
            if key in seen or section and key not in places:
                raise ValueError(f"{section}: unexpected or repeated place_id {key}")
            seen.add(key)
            merged = places.setdefault(key, {})
            for field, raw in row.items():
                value = raw if field in LOCATION else int(raw)
                if (field not in LOCATION and value < 0) or (
                    field in merged and merged[field] != value
                ):
                    raise ValueError(f"{key}: inconsistent {field} in {section}")
                merged[field] = value
        if seen != places.keys() or len(seen) != 415:
            raise ValueError(f"{section}: expected 415 matching place_id values")

    # Use the joint age and route counts at occupied doors. Multiplying two
    # settlement-wide shares would assume equal access for every age group.
    cells = set()
    bands = defaultdict(Counter)
    for row in read_csv(folder / "access/cells.csv"):
        key, age = row["place_id"], row["age_band"]
        cell = key, age, row["coast_code"]
        n, within = int(row["residents"]), int(row["rainy60"])
        if key not in places or cell in cells or not 0 <= within <= n:
            raise ValueError(f"{key}: inconsistent access cell")
        cells.add(cell)
        bands[key]["residents"] += n
        bands[key]["rainy60"] += within
        if age in AGE:
            bands[key][AGE[age]] += n
            bands[key][AGE[age] + "_rainy_over60"] += n - within

    for key, place in places.items():
        total = bands[key]
        if (
            any(total[k] != place[k] for k in ("residents", "rainy60", *AGE.values()))
            or place["age0_17"] + place["age18_plus"] != place["residents"]
            or place["rainy_cut"]
            or place["rainy60"] + place["lost_hour"] != place["dry60"]
        ):
            raise ValueError(f"{key}: inconsistent age or hospital counts")
        place["rainy_over60"] = place["residents"] - place["rainy60"]
        for field in AGE.values():
            place[field + "_rainy_over60"] = total[field + "_rainy_over60"]
    return places


def layers(reference, folder):
    places = joined(folder)
    manifest = reference / "SHA256SUMS"
    if digest(manifest) != G2:
        raise ValueError("Expected the sealed G2 reference")
    if (
        f"{digest(reference / 'solmara.gpkg')}  solmara.gpkg"
        not in manifest.read_text().splitlines()
    ):
        raise ValueError("solmara.gpkg does not match the G2 reference")
    measures = [
        k for k in next(iter(places.values())) if k not in LOCATION and k != "urban"
    ]
    with closing(open_db(reference / "solmara.gpkg")) as db:
        fields = [*LOCATION, "residents", "households"]
        rows = db.execute(
            f"SELECT geom,{','.join(fields)} FROM places ORDER BY place_id"
        )
        points = []
        for shape, *values in rows:
            key = values[0]
            if key not in places or values != [places[key][k] for k in fields]:
                raise ValueError(f"Different G2 baseline at {key}")
            points.append((shape, places[key] | EDITION_FIELDS))
        if len(points) != 415:
            raise ValueError("Expected 415 G2 points")
        result = {"places": points}
        for level, (source, table, unit, count) in enumerate(ADMIN):
            totals = defaultdict(Counter)
            for place in places.values():
                totals[place[unit + "_code"]].update({k: place[k] for k in measures})
            rows = db.execute(f"""SELECT geom,admin_code,{source}_name,residents,parent_code
                                  FROM {source} ORDER BY admin_code""")
            polygons = []
            for shape, code, name, population, parent in rows:
                counts = totals.pop(code, {})
                if counts.get("residents") != population:
                    raise ValueError(f"G2 population mismatch at {code}")
                area = {unit + "_code": code, "name": name}
                if level + 1 < len(ADMIN):
                    area[ADMIN[level + 1][2] + "_code"] = parent
                polygons.append((shape, area | counts | EDITION_FIELDS))
            if totals or len(polygons) != count:
                raise ValueError(f"Expected {count} matched {table}")
            result[table] = polygons
    return result


def package(path, data):
    """Use the source WKB and the same EPSG:4326 CRS at all four scales."""
    from osgeo import gdal, ogr, osr

    with osr.ExceptionMgr():
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(4326)
    with (
        gdal.ExceptionMgr(),
        ogr.ExceptionMgr(),
        gdal.config_option("OGR_CURRENT_DATE", f"{DATE}T00:00:00.000Z"),
        ogr.GetDriverByName("GPKG").CreateDataSource(str(path)) as db,
    ):
        for table, rows in data.items():
            shape_type = ogr.wkbPoint if table == "places" else ogr.wkbMultiPolygon
            layer = db.CreateLayer(
                table,
                crs,
                shape_type,
                options=[
                    f"DESCRIPTION=Solmara {VERSION} synthetic {table} on {EDITION} as of {DATE}"
                ],
            )
            primary_key = (
                "place_id" if table == "places" else table.removesuffix("s") + "_code"
            )
            for field, value in rows[0][1].items():
                kind = ogr.OFTInteger if isinstance(value, int) else ogr.OFTString
                definition = ogr.FieldDefn(field, kind)
                definition.SetNullable(False)
                definition.SetUnique(field == primary_key)
                layer.CreateField(definition)
            layer.StartTransaction()
            for blob, values in rows:
                # The GeoPackage header has an optional bounding envelope.
                pos = 8 + (0, 32, 48, 48, 64)[(blob[3] >> 1) & 7]
                geometry = ogr.CreateGeometryFromWkb(blob[pos:])
                feature = ogr.Feature(layer.GetLayerDefn())
                feature.SetGeometry(geometry)
                for key, value in values.items():
                    feature.SetField(key, value)
                layer.CreateFeature(feature)
            layer.CommitTransaction()


def compose(stage, data):
    """Pair simulated place counts with each commune's share of residents."""
    from qgis.PyQt.QtGui import QColor
    from qgis.core import (
        Qgis,
        QgsCoordinateReferenceSystem,
        QgsCoordinateTransform,
        QgsFillSymbol,
        QgsLayerTreeModel,
        QgsLayoutItemLabel,
        QgsMapThemeCollection,
        QgsProject,
        QgsRectangle,
        QgsReferencedRectangle,
        QgsSingleSymbolRenderer,
        QgsVectorLayer,
    )
    from climate_project import INK, SEA, fill, sheet
    from terrain_project import bookmark, dot, labels, rules

    project = QgsProject.instance()
    project.setTitle(f"Solmara · Population and access · {VERSION}")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor(SEA))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        f"Synthetic population on {EDITION} at {DATE}. Select a map theme or print layout. "
        "Place counts use usual residence. Commune colours show the share of all residents. "
        "Hospital journeys start at occupied doors. All service measures are scenarios."
    )
    project.setMetadata(meta)
    root = project.layerTreeRoot()
    totals = Counter()
    for _, row in data["places"]:
        totals.update({k: v for k, v in row.items() if isinstance(v, int)})
    config = [
        (
            "01 · Children",
            "age0_17",
            "Under 18",
            (32, 36, 40),
            (500, 2500),
            ("#f8f2d1", "#c5e1bd", "#71c0a9", "#258882"),
            "#7a2c39",
            f"{totals['age0_17']:,} residents are under 18.\nOf these, {totals['age0_4']:,} are under five.",
            f"Primary school demand is\n{totals['primary_demand']:,} pupils in the scenario.\nThe model assumes 97% of\nchildren aged 6 to 11 take part.",
        ),
        (
            "02 · Older residents",
            "age65_plus",
            "Age 65 and over",
            (5.5, 6.5, 7),
            (100, 500),
            ("#f9f1d8", "#f1d09f", "#e79e69", "#c95a43"),
            "#29375c",
            f"{totals['age65_plus']:,} residents are 65 or older.\n{totals['alone65']:,} are in one-person households.",
            f"In the rains, {totals['age65_plus_rainy_over60']:,} older residents\nface a journey of over an hour to\na mapped hospital. These trips\nstart at their home entrances.",
        ),
        (
            "03 · Hospital access",
            "rainy_over60",
            "Over 60 minutes in rain",
            (25, 75, 100),
            (1000, 5000),
            ("#fff2c9", "#f9c487", "#ee8963", "#bf5261"),
            "#163850",
            f"{totals['rainy_over60']:,} residents are over an\nhour from hospital in the rains,\nincluding {totals['age0_4_rainy_over60']:,} under age five.",
            "Mixed travel from home to one\nof five mapped hospitals. The\nmodel estimates journey times.\nIt omits waiting for care.",
        ),
    ]

    def vector(table, title, display):
        layer = QgsVectorLayer(f"{stage / PACKAGE}|layername={table}", title, "ogr")
        if not layer.isValid() or layer.crs().authid() != "EPSG:4326":
            raise ValueError(f"Invalid source or projection for {title}")
        layer.setReadOnly(True)
        layer.setDisplayExpression(display)
        layer.setMapTipTemplate(
            "<b>[% name %]</b> · [% format_number(residents,0) %] residents<br>"
            "Under 18 · [% format_number(age0_17,0) %]<br>"
            "Age 65 and over · [% format_number(age65_plus,0) %]<br>"
            "Over an hour to hospital in rain · [% format_number(rainy_over60,0) %]<br>"
            "Of those, [% format_number(age0_4_rainy_over60,0) %] under five and "
            "[% format_number(age65_plus_rainy_over60,0) %] aged 65 or older<br>"
            "Primary school demand · [% format_number(primary_demand,0) %]<br>"
            "Unregistered children under five · [% format_number(under5_unregistered,0) %]"
        )
        project.addMapLayer(layer, False)
        root.addLayer(layer)
        return layer

    def boundary(table, title, colour, width):
        layer = vector(
            table, title, "name || ' · ' || format_number(residents,0) || ' residents'"
        )
        line = QgsFillSymbol.createSimple(
            {
                "style": "no",
                "outline_color": colour,
                "outline_width": str(width),
            }
        )
        layer.setRenderer(QgsSingleSymbolRenderer(line))
        return layer

    places = {}
    zero = "#9a9fa1"
    for _, field, title, _, (small, large), _, ink, *_ in config:
        display = f"name || ' · ' || format_number({field},0)"
        points = vector("places", f"Places · {title}", display)
        places[field] = points
        rules(
            points,
            [
                (dot(zero, 1.4), f"{field} = 0", "None", 0),
                (
                    dot(ink, 1.4),
                    f"{field} BETWEEN 1 AND {small - 1}",
                    f"1 to {small - 1:,}",
                    0,
                ),
                (
                    dot(ink, 2.7),
                    f"{field} BETWEEN {small} AND {large - 1}",
                    f"{small:,} to {large - 1:,}",
                    0,
                ),
                (dot(ink, 4.8), f"{field} >= {large}", f"{large:,} or more", 0),
            ],
        )
        labels(
            points,
            f"""CASE WHEN residents >= 20000 OR place_id IN ('ST-0904','ST-0739')
                         OR @map_scale < 160000 THEN {display} END""",
            INK,
            8,
        )
        settings = points.labeling().settings()
        settings.dist = 2.6
        points.labeling().setSettings(settings)

    provinces = boundary("provinces", "Provinces", "#345365", 0.39)
    districts = boundary("districts", "Districts", "#587178", 0.21)
    transform = QgsCoordinateTransform(provinces.crs(), project.crs(), project)
    extent = transform.transformBoundingBox(provinces.extent())
    extent.scale(1.13)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(extent, project.crs())
    )
    bookmark(project, "Archipelago", extent)
    for feature in places["age0_17"].getFeatures():
        if feature["place_id"] in {"ST-0904", "ST-0649", "ST-0739"}:
            centre = transform.transform(feature.geometry().asPoint())
            bookmark(
                project,
                feature["name"],
                QgsRectangle.fromCenterAndSize(centre, 22000, 18500),
            )

    model = QgsLayerTreeModel(root)
    for theme, field, title, breaks, sizes, colours, ink, intro, note in reversed(
        config
    ):
        a, b, c = breaks
        small, large = sizes
        share = f"(100.0 * {field} / residents)"
        areas = vector(
            "communes",
            f"Communes · {title} (%)",
            f"name || ' · ' || round({share},1) || '%'",
        )
        intervals = [
            (f"{share} < {a}", f"Below {a}%"),
            (f"{share} >= {a} AND {share} < {b}", f"{a}% to below {b}%"),
            (f"{share} >= {b} AND {share} < {c}", f"{b}% to below {c}%"),
            (f"{share} >= {c}", f"{c}% or more" if c < 100 else "100%"),
        ]
        rules(
            areas,
            [
                (fill(colour, "#fff9ec"), test, label, 0)
                for (test, label), colour in zip(intervals, colours, strict=True)
            ],
        )
        for node in root.findLayers():
            node.setItemVisibilityChecked(
                node.layer() in (places[field], provinces, districts, areas)
            )
            node.setExpanded(node.layer() in (places[field], areas))
        state = QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        project.mapThemeCollection().insert(theme, state)
        legend = [
            (colour, label, None)
            for (_, label), colour in zip(intervals, colours, strict=True)
        ]
        legend.extend(
            [
                (zero, "None", 1.4),
                (ink, f"1 to {small - 1:,}", 1.4),
                (ink, f"{small:,} to {large - 1:,}", 2.7),
                (ink, f"{large:,} or more", 4.8),
            ]
        )
        intro += "\n\nColours show each commune’s\nshare. Dots give place counts."
        sheet(project, extent, theme, intro, title, legend, note, ink)
        # Reuse the national sheet's scale, map frame and print margins.
        layout = project.layoutManager().layoutByName(theme)
        (header,) = [
            item
            for item in layout.items()
            if isinstance(item, QgsLayoutItemLabel)
            and item.text().startswith("SOLMARA")
        ]
        header.setText(f"SOLMARA   /   POPULATION     {theme[:2]}")
        header.adjustSizeToText()
        (footer,) = [
            item
            for item in layout.items()
            if isinstance(item, QgsLayoutItemLabel)
            and item.text() == "FICTIONAL GEOGRAPHY"
        ]
        footer.setText("SYNTHETIC    /    1 JAN 2026    /    P1")
        footer.adjustSizeToText()

    if not project.write(str(stage / PROJECT)):
        raise ValueError(project.error())


def build(reference: Path, out: Path):
    reference, out = reference.resolve(), out.resolve()
    if out.is_relative_to(reference) or (out / "SHA256SUMS").exists():
        raise ValueError("Choose an unsealed P1 staging folder outside the reference")
    for name in (PROJECT, PACKAGE):
        if (out / name).exists() or (out / name).is_symlink():
            raise FileExistsError(out / name)
    data = layers(reference, out)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from climate_project import application
    from terrain_project import portable_copy

    with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        stage = Path(work).resolve()
        package(stage / PACKAGE, data)
        with application(stage / "profile"):
            compose(stage, data)
        portable_copy(stage / PROJECT, stage / "portable.qgz")
        for src, dst in ((PACKAGE, PACKAGE), ("portable.qgz", PROJECT)):
            with (stage / src).open("rb") as source, (out / dst).open("xb") as target:
                shutil.copyfileobj(source, target)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reference", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    build(args.reference, args.out)
