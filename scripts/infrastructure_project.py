"""Build the portable I1 service register, market routes and printed map themes."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import struct
from tempfile import TemporaryDirectory

import population_households as ph
from population_verify import check_identity
from reference_release import digest, read

PACKAGE, PROJECT = "Infrastructure.gpkg", "Infrastructure.qgz"
THEMES = (
    "01 · Cash near home",
    "02 · Dry markets",
    "03 · Rainy markets",
    "04 · Marindi doors",
)
VERSION = "2026.8-I1"
INTS = set(
    "residents adults cash_hosts centre_proxies entrances candidates offerings local_cash district_control stalls appointment_slots dry_vehicle rainy_vehicle wait_min handling_min".split()
)
REALS = set(
    "latitude longitude fraction approach_m dry_walk_min rainy_walk_min max_grade_pct minutes metres walk_m road_minutes ready_min length_m".split()
)


def wkb(blob):
    # Skip the GeoPackage envelope, which is optional and varies by dimension.
    return blob[8 + (0, 32, 48, 48, 64)[(blob[3] >> 1) & 7] :]


def inputs(reference, population):
    if digest(reference / "SHA256SUMS") != ph.G2:
        raise ValueError("Expected the sealed G2 reference")
    check_identity(read(population / "population.json"))
    for root, files in (
        (reference, ("solmara.gpkg", "addresses/addresses.gpkg")),
        (population, ("population.json", "places.csv")),
    ):
        hashes = (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        for path in files:
            if f"{digest(root / path)}  {path}" not in hashes:
                raise ValueError(f"Different GIS input {path}")


def routes(folder, db):
    # Keep one G2 part per edge, in traversal order. Preserve the source
    # orientation even on roads travelled backwards.
    stops = dict(db.execute("SELECT id,node_id FROM net_stops"))
    edges = {e["id"]: e for e in db.execute("SELECT * FROM net_edges")}
    seen = set()
    for r in ph.read_csv(folder / "markets/supply.csv"):
        key = r["run"], r["season"]
        if (
            key in seen
            or key[1] not in ("dry", "rainy")
            or r["window"] not in ("in_time", "late")
        ):
            raise ValueError(f"Invalid market comparison {key}")
        seen.add(key)
        node = stops[r["origin"]]
        metres = minutes = 0
        parts = []
        for edge_id in r["edge_ids"].split("|"):
            edge = edges[edge_id]
            a, b = edge["from_node"], edge["to_node"]
            if node not in (a, b):
                raise ValueError(f"Disconnected route {key} at {edge_id}")
            node = b if node == a else a
            parts.append(wkb(edge["geom"]))
            metres += edge["length_m"]
            minutes += edge[r["season"] + "_mixed_min"]
        if (
            node != stops[r["destination"]]
            or abs(metres - float(r["metres"])) > 0.001
            or abs(minutes - float(r["minutes"])) > 0.0001
        ):
            raise ValueError(f"Market journey differs from G2 for {key}")
        yield struct.pack("<BII", 1, 5, len(parts)) + b"".join(parts), r
    if len(seen) != 20 or {k for k, s in seen if s == "dry"} != {
        k for k, s in seen if s == "rainy"
    }:
        raise ValueError("Expected ten dry and rainy market runs")


def register(folder, population, db):
    people = {r["place_id"]: r for r in ph.read_csv(population / "places.csv")}
    sites, offers = [], []
    counters = defaultdict(Counter)
    hosts = defaultdict(set)
    listed = set()
    for r in ph.read_csv(folder / "sites.csv"):
        key = r["place_id"]
        where = r["position"]
        if (
            key not in people
            or (where == "entrance") != (r["source"] == "authored")
            or (where == "centre") == bool(r["door_id"])
            or r["district_code"] != people[key]["district_code"]
        ):
            raise ValueError(f"Inconsistent location {r['site_id']}")
        col = {
            "entrance": "entrances",
            "centre": "centre_proxies",
            "shop": "candidates",
            "office": "candidates",
        }[where]
        counters[key][col] += 1
        if r["cash_out"] == "1":
            if not r["door_id"]:
                raise ValueError("A local cash host requires a door")
            hosts[key].add(r["door_id"])
        for service in r["service"].split("|"):
            listed.add((r["site_id"], key, service))
        x, y = float(r["longitude"]), float(r["latitude"])
        if not (78 < x < 81 and -12 < y < -9):
            raise ValueError(f"Invalid site coordinates {r['site_id']}")
        sites.append((struct.pack("<BIdd", 1, 1, x, y), r))
    for r in ph.read_csv(folder / "offerings.csv"):
        item = r["site_id"], r["place_id"], r["service"]
        if item not in listed:
            raise ValueError(f"Unmatched offering {item}")
        listed.remove(item)
        counters[r["place_id"]]["offerings"] += 1
        offers.append((None, r))
    if listed or len(sites) != 2393 or len(offers) != 2394:
        raise ValueError("Incomplete I1 service register")
    points = []
    areas = defaultdict(Counter)
    for r in db.execute(
        "SELECT geom,place_id,commune_code,name,residents FROM places ORDER BY place_id"
    ):
        key = r["place_id"]
        p = people.pop(key)
        if (
            p["commune_code"] != r["commune_code"]
            or int(p["residents"]) != r["residents"]
        ):
            raise ValueError(f"Mismatched P1 population at {key}")
        c = counters[key]
        attrs = dict(
            place_id=key,
            name=r["name"],
            commune_code=p["commune_code"],
            district_code=p["district_code"],
            residents=r["residents"],
            adults=int(p["age18_plus"]),
            entrances=c["entrances"],
            candidates=c["candidates"],
            centre_proxies=c["centre_proxies"],
            offerings=c["offerings"],
            cash_hosts=len(hosts[key]),
        )
        points.append((wkb(r["geom"]), attrs))
        areas[p["commune_code"]].update(
            residents=r["residents"], local_cash=r["residents"] if hosts[key] else 0
        )
    polygons = []
    for shape, key, name, n in db.execute(
        "SELECT geom,admin_code,adm3_name,residents FROM adm3 ORDER BY admin_code"
    ):
        totals = areas.pop(key)
        if totals["residents"] != n:
            raise ValueError(f"Mismatched commune {key}")
        polygons.append((wkb(shape), dict(commune_code=key, name=name, **totals)))
    if areas or people or len(points) != 415 or len(polygons) != 66:
        raise ValueError("Incomplete settlement or commune layer")
    return sites, offers, points, polygons


def layers(reference, population, folder):
    inputs(reference, population)
    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        sites, offers, points, polygons = register(folder, population, db)
        yield "sites", 4326, "Point", "site_id", sites
        yield "offerings", None, "None", "", offers
        yield "places", 4326, "Point", "place_id", points
        yield "communes", 4326, "MultiPolygon", "commune_code", polygons
        yield "supply", 4326, "MultiLineString", "", list(routes(folder, db))
        for table, source, kind, fields in (
            (
                "network",
                "net_edges",
                "LineString",
                "id,name,class,dry_vehicle,rainy_vehicle,length_m",
            ),
            ("rivers", "rivers", "LineString", "name,importance"),
            ("lakes", "lakes", "Polygon", "name"),
            ("islands", "islands", "Polygon", "name"),
            (
                "districts",
                "adm2",
                "MultiPolygon",
                "adm2_name AS name,admin_code AS district_code",
            ),
        ):
            yield (
                table,
                4326,
                kind,
                "",
                shapes(db, f"SELECT geom,{fields} FROM {source}"),
            )
    with closing(ph.open_db(reference / "addresses/addresses.gpkg")) as db:
        db.row_factory = sqlite3.Row
        for table, kind in (("structures", "Polygon"), ("lanes", "LineString")):
            yield (
                "marindi_" + table,
                32744,
                kind,
                "id",
                shapes(db, f"SELECT geom,id FROM {table} WHERE place_id='ST-0516'"),
            )


def shapes(db, sql):
    for r in db.execute(sql):
        yield wkb(r["geom"]), {k: r[k] for k in r.keys() if k != "geom"}


def package(path, source):
    from osgeo import gdal, ogr, osr
    from itertools import chain

    with (
        gdal.ExceptionMgr(),
        ogr.ExceptionMgr(),
        osr.ExceptionMgr(),
        gdal.config_option("OGR_CURRENT_DATE", "2026-01-01T00:00:00.000Z"),
        ogr.GetDriverByName("GPKG").CreateDataSource(str(path)) as db,
    ):
        for table, epsg, shape, unique, rows in source:
            crs = None
            if epsg:
                crs = osr.SpatialReference()
                crs.ImportFromEPSG(epsg)
            layer = db.CreateLayer(
                table,
                crs,
                getattr(ogr, "wkb" + shape),
                options=[
                    f"DESCRIPTION=Solmara {VERSION} synthetic {table} on 2026.8-G2"
                ],
            )
            rest = iter(rows)
            first = next(rest)
            for name in first[1]:
                kind = (
                    ogr.OFTInteger
                    if name in INTS
                    else ogr.OFTReal
                    if name in REALS
                    else ogr.OFTString
                )
                field = ogr.FieldDefn(name, kind)
                field.SetUnique(name == unique)
                layer.CreateField(field)
            layer.StartTransaction()
            for geom, record in chain([first], rest):
                f = ogr.Feature(layer.GetLayerDefn())
                if geom:
                    f.SetGeometry(ogr.CreateGeometryFromWkb(geom))
                for k, v in record.items():
                    if v is not None and (v != "" or k not in INTS | REALS):
                        f.SetField(k, v)
                layer.CreateFeature(f)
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
        QgsLayoutItemScaleBar,
        QgsMapThemeCollection,
        QgsProject,
        QgsRectangle,
        QgsReferencedRectangle,
        QgsSingleSymbolRenderer,
        QgsVectorLayer,
    )
    from climate_project import INK, LAND, SEA, fill, sheet
    from terrain_project import bookmark, dot, labels, line, rules

    project = QgsProject.instance()
    project.setTitle(f"Solmara · Infrastructure and markets · {VERSION}")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32744"))
    project.setBackgroundColor(QColor(SEA))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")
    meta = project.metadata()
    meta.setAuthor("Solmara Atlas")
    meta.setAbstract(
        "Fictional 2026 service scenarios. Use the four map themes and print sheets. "
        "Only named sites have authored entrances. Commercial hosts and settlement centres are hypotheses."
    )
    project.setMetadata(meta)
    root = project.layerTreeRoot()
    service = root.addGroup("Service register · inspect doors at street scale")
    markets = root.addGroup("Markets and example journeys")
    cash = root.addGroup("Local cash withdrawals")
    context = root.addGroup("Roads, water and boundaries")
    detail = root.addGroup("Marindi · local detail")
    sources = {}

    def add(group, key, table, title, display="name", tip="", subset="", symbol=None):
        layer = QgsVectorLayer(f"{stage / PACKAGE}|layername={table}", title, "ogr")
        if not layer.isValid() or (subset and not layer.setSubsetString(subset)):
            raise ValueError(f"Invalid I1 layer {title}")
        layer.setReadOnly(True)
        layer.setDisplayExpression(display)
        layer.setMapTipTemplate(tip or "[% " + display + " %]")
        if symbol:
            layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        project.addMapLayer(layer, False)
        group.addLayer(layer)
        sources[key] = layer
        return layer

    sea_blue = "#195b8d"
    copper = "#a2432c"
    amber = "#ed9e31"
    indigo = "#2e335f"
    green = "#086854"
    site_tip = (
        "<b>[% name %]</b> · [% site_id %]<br>[% position %] · [% source %]<br>"
        "[% services %]<br>[% label %]<br>[% days %] [% opens %] [% closes %]"
    )
    named = add(
        service,
        "named",
        "sites",
        "Named entrances",
        tip=site_tip,
        subset="position='entrance'",
        symbol=dot(copper, 3.1),
    )
    labels(
        named,
        "CASE WHEN site_id='AT-002' THEN 'Market ATM' WHEN site_id='MK-001' THEN name "
        "WHEN @map_scale < 25000 THEN replace(name,'Marindi ','') ELSE site_id END",
        copper,
        8,
        9,
    )
    candidate = add(
        service,
        "candidate",
        "sites",
        "Candidate doors · unconfirmed",
        tip=site_tip,
        subset="position IN ('shop','office')",
    )
    rules(
        candidate,
        [
            (dot(sea_blue, 2.7), "position='shop'", "Shop", 0),
            (dot("#874885", 3.1), "position='office'", "Office", 0),
        ],
    )
    labels(
        candidate,
        "CASE WHEN @map_scale < 2500 AND coalesce(host_site_id,'')='' THEN label END",
        indigo,
        7,
        5,
    )
    for layer in (named, candidate):
        layer.setScaleBasedVisibility(True)
        layer.setMinimumScale(90000)
    proxy = add(
        service,
        "proxy",
        "places",
        "Offers at centre · address unknown",
        "name || ' · ' || centre_proxies",
        "<b>[% name %]</b> · [% centre_proxies %] centre proxies. No assigned entrance.",
        "centre_proxies>0",
        dot(amber, 3.4),
    )
    labels(
        proxy,
        "CASE WHEN @map_scale<25000 THEN centre_proxies || "
        "if(centre_proxies=1,' unlocated site',' unlocated sites') "
        "WHEN residents>=20000 OR @map_scale<120000 THEN name END",
        INK,
        8,
        9,
    )
    # Keep every site available for queries, including multiple proxies on one coordinate.
    add(
        service,
        "all",
        "sites",
        "All sites · overlapping records",
        tip=site_tip,
        symbol=dot(INK, 1.9),
    )

    # Collection areas overlap some markets. A dark centre preserves both marks.
    add(
        markets,
        "origin",
        "places",
        "Collection areas",
        subset="place_id IN ('ST-0692','ST-0908','ST-0014','ST-0325')",
        symbol=dot(INK, 1.4),
    )
    market = add(
        markets,
        "market",
        "sites",
        "Trading places",
        tip=site_tip,
        subset="service='markets'",
    )
    classes = [
        ("wholesale", indigo, 5.3, "Wholesale market"),
        ("town", "#8c4d84", 4.0, "Town market"),
        ("weekly", "#976613", 3.0, "Weekly fair"),
        ("exchange", sea_blue, 2.4, "Local exchange"),
    ]
    rules(
        market,
        [
            (dot(col, size), f"tier='{tier}'", title, 0)
            for tier, col, size, title in classes
        ],
    )
    labels(
        market,
        "CASE WHEN tier IN ('wholesale','town') OR place IN ('Nor Village','Pyr Village','Osnor','Odrena','Vellano') OR @map_scale<250000 THEN place END",
        INK,
        8,
        8,
    )
    for season in ("dry", "rainy"):
        trips = add(
            markets,
            season,
            "supply",
            season.capitalize() + " season · arrival windows",
            "run || ' · ' || season",
            "<b>[% run %]</b> · [% season %]<br>[% goods %] · [% round(minutes,1) %] min<br>"
            '[% depart %] departure · [% cutoff %] cut-off · [% "window" %]<br>[% dependency %]',
            f"season='{season}'",
        )
        rules(
            trips,
            [
                (line("#d54929", 1.65), "\"window\"='late'", "Late", 0),
                (line(green, 0.85), "\"window\"='in_time'", "In time", 0),
            ],
        )

    local = add(
        cash,
        "local",
        "places",
        "Cash-out hosts in each place",
        "name || ' · ' || cash_hosts",
        "<b>[% name %]</b> · [% cash_hosts %] cash-out hosts<br>[% format_number(residents,0) %] residents<br>"
        "[% entrances %] named sites · [% candidates %] candidate services · [% centre_proxies %] proxies",
    )
    marks = [
        ("#908979", 1.1, "cash_hosts=0", "None"),
        ("#b83922", 2.1, "cash_hosts=1", "One host"),
        (indigo, 3.0, "cash_hosts>1", "Two or more"),
    ]
    rules(local, [(dot(col, size), expr, text, 0) for col, size, expr, text in marks])
    labels(
        local,
        "CASE WHEN residents>=20000 OR place_id IN ('ST-0187','ST-0739','ST-0904') OR @map_scale<140000 THEN name END",
        INK,
        8,
    )

    roads = add(
        context,
        "road",
        "network",
        "Roads, trails and crossings",
        "coalesce(nullif(name,''),id)",
    )
    rules(
        roads,
        [
            (
                line("#887d65", 0.30),
                "\"class\" IN ('main road','causeway')",
                "Through road",
                0,
            ),
            (line("#9d987e", 0.20), "\"class\"='local road'", "Local road", 250000),
            (line("#998163", 0.18, "dash"), "\"class\"='trail'", "Trail", 150000),
            (line(sea_blue, 0.42, "dash"), "\"class\"='ferry'", "Ferry", 0),
        ],
    )
    add(context, "river", "rivers", "Watercourses", symbol=line("#76b4c8", 0.30))
    add(context, "lake", "lakes", "Lakes", symbol=fill(SEA, "#71abba"))
    add(
        context,
        "district",
        "districts",
        "Districts",
        symbol=QgsFillSymbol.createSimple(
            {"style": "no", "outline_color": "#788b82", "outline_width": "0.21"}
        ),
    )
    add(detail, "lanes", "marindi_lanes", "Lanes", "id", symbol=line("#bcb7a5", 0.25))
    add(
        detail,
        "roofs",
        "marindi_structures",
        "Buildings",
        "id",
        symbol=fill("#d8cfb9", "#c8bda5"),
    )
    land = root.addGroup("Land and commune shares")
    areas = add(
        land,
        "area",
        "communes",
        "Residents in a place with a cash-out host",
        "name || ' · ' || round(100.0*local_cash/residents,1) || '%'",
        "<b>[% name %]</b><br>[% format_number(local_cash,0) %] of [% format_number(residents,0) %] residents "
        "live in a place with a cash-out candidate.",
    )
    add(land, "land", "islands", "Coast", symbol=fill(LAND, "#49767d"))
    shares = [
        ("#faf0d3", "local_cash=0", "0%"),
        ("#baddca", "local_cash>0 AND 2*local_cash<residents", "Above 0% to below 50%"),
        (
            "#62b6aa",
            "2*local_cash>=residents AND local_cash<residents",
            "50% to below 100%",
        ),
        ("#218177", "local_cash=residents", "100%"),
    ]
    rules(areas, [(fill(col, "#f8f6e8"), expr, text, 0) for col, expr, text in shares])

    transform = QgsCoordinateTransform(areas.crs(), project.crs(), project)
    extent = transform.transformBoundingBox(areas.extent())
    extent.scale(1.13)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(extent, project.crs())
    )
    bookmark(project, "Archipelago", extent)
    for p in local.getFeatures():
        if p["place_id"] in {"ST-0904", "ST-0739", "ST-0649"}:
            pt = transform.transform(p.geometry().asPoint())
            bookmark(
                project, p["name"], QgsRectangle.fromCenterAndSize(pt, 15000, 12000)
            )
    hall = next(p for p in named.getFeatures() if p["site_id"] == "MK-001")
    town = QgsRectangle.fromCenterAndSize(
        transform.transform(hall.geometry().asPoint()), 900, 800
    )
    bookmark(project, "Marindi", town)
    model = QgsLayerTreeModel(root)
    for theme in reversed(THEMES):
        scale = 10
        view = extent
        active = {"land", "lake", "district"}
        if theme == THEMES[0]:
            active.update(("local", "area"))
            residents = sum(f["local_cash"] for f in areas.getFeatures())
            single = sum(f["cash_hosts"] == 1 for f in local.getFeatures())
            intro = f"{residents:,} residents live in a place\nwith a withdrawal option in the\nTuesday morning scenario."
            heading = "Commune share and local hosts"
            legend = [(col, text, None) for col, _, text in shares] + [
                (col, text, size) for col, size, _, text in marks
            ]
            note = f"Count a branch and its ATM\nonce at a shared door. In {single}\nplaces, losing one host removes\nthe only local option."
            accent = green
        elif theme == THEMES[3]:
            active.update(
                ("named", "candidate", "proxy", "road", "river", "lanes", "roofs")
            )
            view = town
            scale = 0.1
            intro = "Inspect the market district. The\nhall and its ATM share a roof\nbut have different entrances."
            heading = "How each position was chosen"
            legend = [
                (copper, "Named entrance", 3.1),
                (sea_blue, "Candidate shop", 2.7),
                ("#874885", "Candidate office", 3.1),
                (amber, "Settlement centre", 3.4),
            ]
            note = "The centre groups sites without\nan address. A candidate door\nstill needs a site visit to confirm\nentry and commercial use."
            accent = copper
        else:
            season = "dry" if theme == THEMES[1] else "rainy"
            active.update(("market", "origin", "road", "river", season))
            late = sum(r["window"] == "late" for r in sources[season].getFeatures())
            intro = (
                f"{late} of 10 trial journeys miss the\nreceiving window after travel,\nwaiting and unloading."
                if late
                else "All 10 trial journeys meet the\nreceiving window after travel,\nwaiting and unloading."
            )
            heading = "Market type and example runs"
            legend = [(col, title, size) for _, col, size, title in classes] + [
                (INK, "Collection area", 1.4),
                (green, "In time", None),
                ("#d54929", "Late", None),
            ]
            note = "Some routes overlap. Inspect a\nline for the goods and cut-off.\nA timed journey can include a\nferry or carrying goods on foot."
            accent = sea_blue if season == "dry" else copper
        visible = {sources[k] for k in active}
        for node in root.findLayers():
            node.setItemVisibilityChecked(node.layer() in visible)
            node.setExpanded(
                node.layer() in visible
                and node.layer().renderer().type() == "RuleRenderer"
            )
        state = QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        project.mapThemeCollection().insert(theme, state)
        sheet(project, view, theme, intro, heading, legend, note, accent)
        layout = project.layoutManager().layoutByName(theme)
        for item in layout.items():
            if isinstance(item, QgsLayoutItemLabel):
                if item.text().startswith("SOLMARA"):
                    item.setText("SOLMARA   /   SERVICES     " + theme[:2])
                elif item.text() == "FICTIONAL GEOGRAPHY":
                    item.setText("SCENARIO    /    1 JAN 2026    /    I1")
                item.adjustSizeToText()
            elif isinstance(item, QgsLayoutItemScaleBar):
                item.setUnitsPerSegment(scale)
    if not project.write(str(stage / PROJECT)):
        raise ValueError(project.error())


def build(reference: Path, population: Path, out: Path):
    if (out / "SHA256SUMS").exists() or any(
        out.resolve().is_relative_to(root.resolve()) for root in (reference, population)
    ):
        raise ValueError("Use an unsealed I1 staging directory outside G2 and P1")
    for path in (out / PACKAGE, out / PROJECT):
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from climate_project import application
    from terrain_project import portable_copy

    with TemporaryDirectory(dir=os.getenv("AGENT_SCRATCH")) as work:
        stage = Path(work).resolve()
        package(stage / PACKAGE, layers(reference, population, out))
        with application(stage / "profile"):
            compose(stage)
        portable_copy(stage / PROJECT, stage / "portable.qgz")
        for src, dst in ((PACKAGE, PACKAGE), ("portable.qgz", PROJECT)):
            with (stage / src).open("rb") as source, (out / dst).open("xb") as target:
                shutil.copyfileobj(source, target)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "population", "out"):
        cli.add_argument(name, type=Path)
    build(**vars(cli.parse_args()))
