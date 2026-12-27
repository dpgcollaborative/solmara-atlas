"""Make an offline pair of QGIS files from a complete, unsealed P2 service stage."""

import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import struct
from tempfile import TemporaryDirectory

from infrastructure_project import wkb
import population_households as ph
import population_project
from reconcile_civil import index, publication, PUBLISHED
from reconcile_population import VERSION, codes

DATA = Path(__file__).resolve().parents[1] / "data"
PACKAGE, PROJECT = "Services.gpkg", "Services.qgz"
COUNTS = dict(hospitals=14, healthCentres=102, nursingStations=145, civilOffices=22)
INTS = {
    "assigned_residents",
    "midwives",
    "nurses",
    "beds",
    "opening_year",
    "in_commune",
}
REALS = {
    "longitude",
    "latitude",
    "door_lon",
    "door_lat",
    "stop_lon",
    "stop_lat",
    "offset_m",
    "door_offset_m",
}


def point(lon, lat):
    if not (78 < lon < 81 and -12 < lat < -9):
        raise ValueError("Expected an on-map service point")
    return struct.pack("<BIdd", 1, 1, lon, lat)


def register(directory, places):
    """Preserve service locations even when several routes end at one proxy."""
    sites = index(ph.read_csv(directory / "sites.csv"), "site_id")
    if Counter(s["service"] for s in sites.values()) != COUNTS:
        raise ValueError("Expected the permanent register")
    with closing(ph.open_db(DATA / "reference/solmara.gpkg")) as db:
        network = {k: wkb(g) for k, g in db.execute("SELECT id, geom FROM net_stops")}
    proxies = {}
    rows = []
    for key, site in sites.items():
        for field in INTS | REALS:
            raw = site[field]
            site[field] = (int(raw) if field in INTS else float(raw)) if raw else None
        pid = site["place_id"]
        for field in ("commune_code", "district_code"):
            if site[field] != places[pid][field]:
                raise ValueError(f"Unexpected assignment at {key}")
        position = site["position"]
        if point(site["stop_lon"], site["stop_lat"]) != network.get(site["stop_id"]):
            raise ValueError(f"Travel stop or proxy differs from G2 at {key}")
        if site["door_id"]:
            if position != "entrance" or site["stop_id"] != key:
                raise ValueError(f"Invalid entrance at {key}")
        else:
            if position != "centre" or site["stop_id"] != pid:
                raise ValueError(f"Invalid proxy at {key}")
            proxies.setdefault(pid, []).append(key)
        rows.append((point(site["longitude"], site["latitude"]), site))
    for adjusted in ph.read_csv(DATA / "source/services/placements.csv"):
        site = sites[adjusted["id"]]
        if site["place_id"] != adjusted["settlementId"] or any(
            site[field] != float(adjusted[field]) for field in ("longitude", "latitude")
        ):
            raise ValueError(f"Stale site placement at {site['site_id']}")
    stops = [
        (
            network[pid],
            dict(
                stop_id=pid,
                name=places[pid]["name"],
                branches=len(group),
                site_ids="|".join(sorted(group)),
            ),
        )
        for pid, group in sorted(proxies.items())
    ]
    return sites, rows, stops


def assignments(directory, places, sites):
    totals, loads, elsewhere = Counter(), Counter(), Counter()
    result = []
    seen = set()
    for r in ph.read_csv(directory / "assignments.csv"):
        p, s, n = r["place_id"], r["site_id"], int(r["residents"])
        if (
            (p, s) in seen
            or n <= 0
            or sites[s]["service"] not in ("healthCentres", "nursingStations")
        ):
            raise ValueError(f"Invalid assignment from {p} to {s}")
        seen.add((p, s))
        totals[p] += n
        loads[s] += n
        if p != sites[s]["place_id"]:
            elsewhere.update({k: n for k in (*codes(places[p]), p)})
        result.append(
            (
                None,
                r | dict(residents=n, place=places[p]["name"], site=sites[s]["name"]),
            )
        )
    if totals != {p: r["residents"] for p, r in places.items()} or any(
        loads[k] != (s["assigned_residents"] or 0) for k, s in sites.items()
    ):
        raise ValueError("Primary care assignments do not balance")
    return result, elsewhere


def layers(folder):
    pop, directory = folder / "population", folder / "directory"
    stage = json.loads((pop / "summary.json").read_text())
    register_meta = json.loads((directory / "summary.json").read_text())
    if (
        stage["edition"] != VERSION
        or stage["reference_sha256"] != ph.G2
        or register_meta["g2_manifest"] != ph.G2
    ):
        raise ValueError("Expected P2 on the sealed G2 reference")

    # P1 and P2 use identical settlement, school and access columns. Keep the
    # G2 geometry and age-by-route checks, then replace the edition on every row.
    base = population_project.layers(DATA / "reference", pop)
    places = {r["place_id"]: r for _, r in base["places"]}
    sites, points, proxies = register(directory, places)
    links, elsewhere = assignments(directory, places, sites)
    rainy = index(
        (
            r
            for r in ph.read_csv(directory / "access/places.csv")
            if r["season"] == "rainy"
            and r["case"] == "official"
            and r["service"] == "hospitals"
        ),
        "place_id",
    )
    if rainy.keys() != places.keys() or any(
        int(rainy[k]["within60"]) != p["rainy60"] for k, p in places.items()
    ):
        raise ValueError("P2 and directory rainy hospital access differ")
    _, coverage = publication(DATA / "country", pop)
    services = index(ph.read_csv(pop / "area_services.csv"), "code")
    if coverage.keys() != services.keys():
        raise ValueError("Area service controls are incomplete")
    for k, control in coverage.items():
        if any(services[k][c] != control[f] for c, f in PUBLISHED.items()):
            raise ValueError(f"Stale registration controls at {k}")
    for table, rows in base.items():
        key = "place_id" if table == "places" else table.removesuffix("s") + "_code"
        for _, r in rows:
            k = r[key]
            if (
                r["age0_4"] != r["under5_registered"] + r["under5_unregistered"]
                or r["births"] != r["registered_by_one"] + r["missed_by_one"]
            ):
                raise ValueError(f"Invalid registration totals at {k}")
            if table != "places" and any(
                r[c] != int(services[k][c])
                for c in r.keys() & services[k].keys()
                if isinstance(r[c], int)
            ):
                raise ValueError(f"Stale area figures at {k}")
            r.update(edition=VERSION, assigned_elsewhere=elsewhere[k])
        yield table, key, [(wkb(blob), r) for blob, r in rows]
    yield "sites", "site_id", points
    yield "proxies", "stop_id", proxies
    yield "assignments", None, links


def package(path, data):
    """Preserve nulls for missing site counts. Assignments have no route geometry."""
    from osgeo import gdal, ogr, osr

    with (
        gdal.ExceptionMgr(),
        ogr.ExceptionMgr(),
        osr.ExceptionMgr(),
        gdal.config_option("OGR_CURRENT_DATE", f"{ph.DATE}T00:00:00.000Z"),
        ogr.GetDriverByName("GPKG").CreateDataSource(str(path)) as db,
    ):
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(4326)
        for name, unique, records in data:
            shape = (
                ogr.wkbPoint
                if name in ("places", "sites", "proxies")
                else ogr.wkbNone
                if not unique
                else ogr.wkbMultiPolygon
            )
            layer = db.CreateLayer(
                name,
                crs if unique else None,
                shape,
                options=[
                    f"DESCRIPTION=Solmara {VERSION} synthetic {name} on 2026.8-G2"
                ],
            )
            for k, v in records[0][1].items():
                kind = (
                    ogr.OFTInteger
                    if k in INTS or isinstance(v, int)
                    else ogr.OFTReal
                    if k in REALS
                    else ogr.OFTString
                )
                field = ogr.FieldDefn(k, kind)
                field.SetUnique(k == unique)
                layer.CreateField(field)
            layer.StartTransaction()
            for shape, record in records:
                feature = ogr.Feature(layer.GetLayerDefn())
                if shape:
                    feature.SetGeometry(ogr.CreateGeometryFromWkb(shape))
                for k, v in record.items():
                    if v is not None:
                        feature.SetField(k, v)
                layer.CreateFeature(feature)
            layer.CommitTransaction()


def compose(stage):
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
    project.setTitle(f"Solmara · Registration and health · {VERSION}")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor(SEA))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        "Fictional 2026 services on G2. Choose a theme or print layout. Commune registration figures use published controls. Settlement counts and travel are estimates. A proxy marks the end of a modelled trip. The permanent site retains its own position."
    )
    project.setMetadata(meta)
    root = project.layerTreeRoot()

    def vector(table, title, display, tip, subset=""):
        layer = QgsVectorLayer(f"{stage / PACKAGE}|layername={table}", title, "ogr")
        if not layer.isValid() or (subset and not layer.setSubsetString(subset)):
            raise ValueError(f"Invalid service layer {title}")
        layer.setReadOnly(True)
        layer.setDisplayExpression(display)
        layer.setMapTipTemplate(tip)
        project.addMapLayer(layer, False)
        root.addLayer(layer).setExpanded(False)
        return layer

    tip = (
        "<b>[% name %]</b> · [% format_number(residents,0) %] residents<br>"
        "Registered under five · [% under5_registered %] of [% age0_4 %]<br>"
        "Registered by one · [% registered_by_one %] of [% births %] estimated births<br>"
        "Over one hour to hospital in rain · [% rainy_over60 %]<br>"
        "Of these, under five · [% age0_4_rainy_over60 %]<br>"
        "Assigned outside home settlement · [% assigned_elsewhere %]"
    )
    site_tip = (
        "<b>[% name %]</b> · [% site_id %]<br>[% place %] · [% kind %]<br>"
        "[% if(position='centre','Travel proxy · ' || stop_id || ' · ' || round(offset_m) || ' m from site','Mapped entrance · ' || door_id) %]<br>"
        "[% CASE WHEN service='civilOffices' THEN 'Registrar · ' || registrar_id WHEN service='hospitals' THEN 'Beds · ' || beds ELSE 'Assigned residents · ' || assigned_residents END %]"
    )
    vector(
        "assignments",
        "Planning assignments · table",
        "place || ' → ' || site",
        "[% place %] → [% site %] · [% residents %] residents",
    )
    stops = vector(
        "proxies",
        "Travel proxies · settlement stops",
        "name || ' · ' || branches || ' sites'",
        "[% name %] · [% branches %] sites use this proxy<br>[% site_ids %]",
    )
    stops.setRenderer(QgsSingleSymbolRenderer(dot("#873d75", 3.2, "diamond")))
    sites = {}
    for group, caption, subset, legend in (
        (
            "civil",
            "Civil counters",
            "service = 'civilOffices'",
            [
                ("entrance", "#173952", "Counter · mapped door", 3.6),
                ("centre", "#b44129", "Counter · proxy travel", 3.6),
            ],
        ),
        (
            "hospital",
            "Hospitals",
            "service = 'hospitals'",
            [
                ("entrance", "#193b65", "Hospital · mapped door", 4.1),
                ("centre", "#76406a", "Hospital · proxy travel", 4.1),
            ],
        ),
        (
            "primary",
            "Primary care",
            "service IN ('healthCentres','nursingStations')",
            [
                ("healthCentres", "#153a61", "Health centre", 2.9),
                ("nursingStations", "#964322", "Nursing station", 1.9),
            ],
        ),
    ):
        layer = vector("sites", caption, "site_id || ' · ' || name", site_tip, subset)
        key = "service" if group == "primary" else "position"
        rules(
            layer,
            [
                (dot(colour, size), f"{key} = '{value}'", title, 0)
                for value, colour, title, size in legend
            ],
        )
        labels(layer, "CASE WHEN @map_scale < 65000 THEN name END", INK, 8, 6)
        sites[group] = (
            layer,
            [(colour, title, size) for _, colour, title, size in legend],
        )

    places = vector("places", "Settlements · P2 estimates", "name", tip)
    principal = "residents >= 20000 OR place_id IN ('ST-0904','ST-0739')"
    rules(
        places,
        [
            (dot(INK, 1.35), principal, "Selected settlements", 0),
            (dot(INK, 1.35), f"NOT ({principal})", "Other settlements", 200000),
        ],
    )
    labels(
        places,
        f"CASE WHEN {principal} OR @map_scale < 160000 THEN name END",
        INK,
        8,
    )
    for table, title, colour, width in (
        ("provinces", "Provinces", "#395066", 0.39),
        ("districts", "Districts", "#617580", 0.21),
    ):
        layer = vector(table, title, "name", tip)
        line = QgsFillSymbol.createSimple(
            {"style": "no", "outline_color": colour, "outline_width": str(width)}
        )
        layer.setRenderer(QgsSingleSymbolRenderer(line))
    transform = QgsCoordinateTransform(layer.crs(), project.crs(), project)
    extent = transform.transformBoundingBox(layer.extent())
    extent.scale(1.13)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(extent, project.crs())
    )
    bookmark(project, "Archipelago", extent)
    for f in places.getFeatures():
        if f["place_id"] in {"ST-0904", "ST-0649", "ST-0739", "ST-0516"}:
            bookmark(
                project,
                f["name"],
                QgsRectangle.fromCenterAndSize(
                    transform.transform(f.geometry().asPoint()), 22000, 18500
                ),
            )

    total = Counter()
    for f in places.getFeatures():
        total.update(
            {
                k: f[k]
                for k in (
                    "age0_4",
                    "births",
                    "under5_registered",
                    "registered_by_one",
                    "rainy_over60",
                    "assigned_elsewhere",
                )
            }
        )
    warm = ("#fff2cc", "#fac987", "#ed8f64", "#c95553")
    cool = ("#f8f2d1", "#c2e1b9", "#6dbda6", "#238982")
    maps = [
        (
            "01 · Under five",
            "civil",
            "under5_unregistered",
            "age0_4",
            (8, 12, 18),
            cool,
            f"Of {total['age0_4']:,} children under five,\n{total['under5_registered']:,} have a registered birth.\nThe shading shows the share\nwithout a registration in each\ncommune on 1 January 2026.",
            "Under five · unregistered",
            "Dots mark the 22 civil counters.\nFor travel estimates, a proxy\nends the trip at the settlement\ncentre. The counter keeps its\nown mapped location.",
        ),
        (
            "02 · By age one",
            "civil",
            "missed_by_one",
            "births",
            (8, 13, 18),
            warm,
            f"Of {total['births']:,} estimated births,\n{total['registered_by_one']:,} are registered by age one.\nThe shading shows the share\nmissing that deadline in each\ncommune.",
            "Births · missed by age one",
            "The annual cohort follows births\nto the first birthday. Children\nregistered later can still count\nas registered under five. Dots\nmark permanent civil counters.",
        ),
        (
            "03 · Hospital in rain",
            "hospital",
            "rainy_over60",
            "residents",
            (25, 50, 75),
            warm,
            f"For {total['rainy_over60']:,} residents, reaching\na hospital takes over an hour\nin the rains. The shading shows\ntheir share of each commune’s\npopulation.",
            "Residents · over one hour",
            "Trips start at occupied doors.\nFive hospitals have mapped\nentrances. The other nine use\neight settlement stops in total.\nWaiting for care is excluded.",
        ),
        (
            "04 · Primary care",
            "primary",
            "assigned_elsewhere",
            "residents",
            (5, 20, 40),
            cool,
            f"{total['assigned_elsewhere']:,} residents are assigned\nto a primary care site outside\ntheir settlement. The shading\nshows their share of each\ncommune’s population.",
            "Residents · assigned away",
            "The register assigns residents\nto 102 centres and 145 stations.\nAssignments describe planning\nareas. They do not predict visits\nor the fastest journey.",
        ),
    ]
    model = QgsLayerTreeModel(root)
    for theme, group, field, denom, breaks, colours, intro, heading, note in reversed(
        maps
    ):
        a, b, c = breaks
        share = f"(100.0 * {field} / {denom})"
        area = vector(
            "communes",
            heading + " (%)",
            f"name || ' · ' || round({share},1) || '%'",
            tip,
        )
        ranges = [
            (f"{share} < {a}", f"Below {a}%"),
            (f"{share} >= {a} AND {share} < {b}", f"{a}% to below {b}%"),
            (f"{share} >= {b} AND {share} < {c}", f"{b}% to below {c}%"),
            (f"{share} >= {c}", f"{c}% or more"),
        ]
        rules(
            area,
            [
                (fill(colour, "#fff9ec"), test, label, 0)
                for (test, label), colour in zip(ranges, colours, strict=True)
            ],
        )
        service, markers = sites[group]
        for node in root.findLayers():
            node.setItemVisibilityChecked(
                node.layer() in (area, service, places)
                or node.name() in ("Districts", "Provinces")
            )
            node.setExpanded(node.layer() in (area, service))
        project.mapThemeCollection().insert(
            theme, QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        )
        legend = [
            (colour, label, None)
            for (_, label), colour in zip(ranges, colours, strict=True)
        ]
        sheet(
            project,
            extent,
            theme,
            intro,
            heading,
            legend + markers + [(INK, "Selected settlements", 1.35)],
            note,
            markers[0][0],
        )
        layout = project.layoutManager().layoutByName(theme)
        for label in layout.items():
            if isinstance(label, QgsLayoutItemLabel):
                if label.text().startswith("SOLMARA"):
                    label.setText(f"SOLMARA   /   SERVICES     {theme[:2]}")
                elif label.text() == "FICTIONAL GEOGRAPHY":
                    label.setText("SYNTHETIC    /    2026    /    G2 + P2")
                label.adjustSizeToText()
    if not project.write(str(stage / PROJECT)):
        raise ValueError(project.error())


def build(folder):
    folder = folder.resolve(strict=True)
    if any((p / "SHA256SUMS").exists() for p in (folder, *folder.parents)):
        raise ValueError("Choose an unsealed staging folder")
    for name in (PROJECT, PACKAGE):
        if (folder / name).exists() or (folder / name).is_symlink():
            raise FileExistsError(folder / name)
    data = list(layers(folder))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from climate_project import application
    from terrain_project import portable_copy

    with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        stage = Path(work).resolve()
        package(stage / PACKAGE, data)
        with application(stage / "profile"):
            compose(stage)
        portable_copy(stage / PROJECT, stage / "portable.qgz")
        for src, dest in ((PACKAGE, PACKAGE), ("portable.qgz", PROJECT)):
            with (
                (stage / src).open("rb") as source,
                (folder / dest).open("xb") as target,
            ):
                shutil.copyfileobj(source, target)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    build(cli.parse_args().folder)
