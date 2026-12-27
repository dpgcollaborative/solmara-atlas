"""Refresh the country layers in an existing Solmara context project with PyQGIS."""

import argparse
import json
import shutil
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from osgeo import gdal, ogr, osr
from qgis.PyQt.QtCore import QByteArray
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtXml import QDomDocument
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsBookmark,
    QgsCategorizedSymbolRenderer,
    QgsFillSymbol,
    QgsGeometry,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsNullSymbolRenderer,
    QgsPalLayerSettings,
    QgsPointClusterRenderer,
    QgsPointDisplacementRenderer,
    QgsProject,
    QgsRectangle,
    QgsReferencedRectangle,
    QgsRelation,
    QgsRendererCategory,
    QgsSingleSymbolRenderer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)

from build_health_map import facilities
from build_registration_map import offices
from build_travel import route_coordinates

DATA = Path(__file__).resolve().parents[1] / "data"
PROJECT = "solmara-context.qgz"
PACKAGE = "solmara-country.gpkg"
GROUP = "People and services"
TRIPS = "Facility trips"

# Map collection, GeoPackage table, project title, display field and description.
STORY_TABLES = (
    (
        "events",
        "events",
        "Timeline",
        "event",
        "Dated events in each story, distinguishing history from demonstration scenarios.",
    ),
    (
        "businesses",
        "businesses",
        "Businesses",
        "name",
        "Business activities, premises and status at the start of each story.",
    ),
    (
        "businessRoles",
        "business_roles",
        "Business roles",
        "role",
        "Residents and their roles in businesses, including when a role begins.",
    ),
    (
        "staff",
        "staff",
        "Staff",
        "name",
        "Service staff, their responsibilities, supervisors and workplaces.",
    ),
    (
        "premises",
        "premises",
        "Premises",
        "name",
        "Addresses of businesses and workplaces, linked to settlements and facilities.",
    ),
    (
        "rules",
        "rules",
        "Service rules",
        "service",
        "Fictional service requirements, fees in stelo, validity and outcomes.",
    ),
    (
        "scenarios",
        "scenarios",
        "Scenarios",
        "title",
        "Starting conditions and first actions for demonstrations.",
    ),
    (
        "caseSteps",
        "case_steps",
        "Case steps",
        "action",
        "Actions in each scenario linked to staff and the timeline.",
    ),
)

SITE_STYLES = {
    "health": ("#ad3645", "cross_fill"),
    "education": ("#285ba6", "square"),
    "government": ("#51447a", "diamond"),
    "welfare": ("#9d386e", "pentagon"),
    "finance": ("#007567", "circle"),
    "economy": ("#925119", "triangle"),
    "transport": ("#304758", "trapezoid"),
    "emergency": ("#df570b", "star"),
}
LIVELIHOODS = {
    "metropolitan": ("Services and office work", "#756bb1"),
    "industrial-port": ("Industry and ports", "#b36d85"),
    "peri-urban": ("Commuting and small trade", "#cba3cc"),
    "market-town": ("Markets and workshops", "#e29c50"),
    "irrigated-farming": ("Irrigated crops", "#6aad75"),
    "coastal-fishing": ("Fishing and mixed farming", "#4ea5b4"),
    "rural-smallholder": ("Rain-fed smallholdings", "#b6c66a"),
    "remote-highland": ("Highland gardens and livestock", "#867049"),
    "outer-island": ("Island fishing and gardens", "#4776b1"),
}


HEALTH_LEVELS = {
    "referral-hospital": ("National referral hospital", "#8f1d3f", 5.2),
    "district-hospital": ("District hospital", "#8f1d3f", 4.4),
    "health-centre": ("Health centre", "#e0708f", 3.2),
    "nursing-station": ("Nursing station", "#f9d3dc", 2.3),
}


def refresh_travel(directory):
    """Copy the published regional travel table and routes into the context package."""
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32744)
    wgs84 = osr.SpatialReference()
    wgs84.ImportFromEPSG(4326)
    wgs84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    project = osr.CoordinateTransformation(wgs84, crs)
    package = ogr.Open(str(directory / "solmara-context.gpkg"), 1)
    for kind in ("times", "routes"):
        layer = package.GetLayerByName(f"demo_travel_{kind}")
        path = DATA / f"context/travel-{kind}.geojson"
        layer.StartTransaction()
        for fid in [feature.GetFID() for feature in layer]:
            layer.DeleteFeature(fid)
        for row in json.loads(path.read_text(encoding="utf-8"))["features"]:
            feature = ogr.Feature(layer.GetLayerDefn())
            for field, value in row["properties"].items():
                if value is not None and field not in {"segmentMinutes", "sailing"}:
                    feature.SetField(field, value)
            geometry = ogr.CreateGeometryFromJson(json.dumps(row["geometry"]))
            geometry.Transform(project)
            geometry.FlattenTo2D()
            feature.SetGeometry(geometry)
            layer.CreateFeature(feature)
        layer.CommitTransaction()


def create_package(directory, data):
    """Keep point and link positions consistent in the atlas's metric CRS."""
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32744)
    wgs84 = osr.SpatialReference()
    wgs84.ImportFromEPSG(4326)
    wgs84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    project = osr.CoordinateTransformation(wgs84, crs)
    package = ogr.GetDriverByName("GPKG").CreateDataSource(str(directory / PACKAGE))

    def table(name, title, description, shape, rows, *, nullable_integers=()):
        options = [f"IDENTIFIER={title}", f"DESCRIPTION={description}"]
        layer = package.CreateLayer(
            name, crs if shape != ogr.wkbNone else None, shape, options=options
        )
        rows = iter(rows)
        first = next(rows)
        types = {
            bool: ogr.OFTInteger,
            int: ogr.OFTInteger,
            float: ogr.OFTReal,
            str: ogr.OFTString,
        }
        for field, value in first[0].items():
            field_type = (
                ogr.OFTInteger if field in nullable_integers else types[type(value)]
            )
            layer.CreateField(ogr.FieldDefn(field, field_type))
        layer.StartTransaction()
        for record, geometry in chain([first], rows):
            feature = ogr.Feature(layer.GetLayerDefn())
            for field, value in record.items():
                if value not in ("", None):
                    feature.SetField(field, value)
            if geometry is not None:
                feature.SetGeometry(geometry)
            layer.CreateFeature(feature)
        layer.CommitTransaction()

    def point(record):
        geometry = ogr.Geometry(ogr.wkbPoint)
        x, y, _ = project.TransformPoint(record["longitude"], record["latitude"])
        geometry.AddPoint_2D(x, y)
        return geometry

    def link(start, end):
        geometry = ogr.Geometry(ogr.wkbLineString)
        for p in (points[start], points[end]):
            geometry.AddPoint_2D(p.GetX(), p.GetY())
        return geometry

    sites = {site["id"]: site for site in data["sites"]}
    points = {record["id"]: point(record) for record in data["sites"] + data["homes"]}

    def geographic_features(filename, shape):
        path = DATA / "country" / filename
        for feature in json.loads(path.read_text(encoding="utf-8"))["features"]:
            geometry = ogr.CreateGeometryFromJson(json.dumps(feature["geometry"]))
            geometry.Transform(project)
            if shape == ogr.wkbMultiPolygon:
                geometry = ogr.ForceToMultiPolygon(geometry)
            yield feature["properties"], geometry

    for name, title, description, shape in (
        (
            "farmland",
            "Farmland",
            "Cropland outside the built-up areas.",
            ogr.wkbMultiPolygon,
        ),
        (
            "built_up",
            "Built-up areas",
            "Illustrative residential, central and service areas.",
            ogr.wkbMultiPolygon,
        ),
        (
            "blocks",
            "Blocks",
            "Illustrative neighbourhood blocks, gardens and parks.",
            ogr.wkbMultiPolygon,
        ),
        (
            "roofs",
            "Roofs",
            "Illustrative rooftops, independent of household locations.",
            ogr.wkbMultiPolygon,
        ),
        (
            "streets",
            "Local streets and paths",
            "Illustrative local links for facility trips.",
            ogr.wkbLineString,
        ),
    ):
        table(
            name,
            title,
            description,
            shape,
            geographic_features(name.replace("_", "-") + ".geojson", shape),
        )

    def trips():
        origins = {place["place_id"]: place["name"] for place in data["places"]}
        for home in data["homes"]:
            origins[home["id"]] = ", ".join(
                person["name"]
                for person in data["people"]
                if person["householdId"] == home["id"]
            )
        matrix = json.loads((DATA / "country/travel.json").read_text(encoding="utf-8"))
        for key, trip in matrix["trips"].items():
            origin, site, season, mode = key.split("/")
            record = {
                "originId": origin,
                "originName": origins[origin],
                "siteId": site,
                "siteName": sites[site]["name"],
                "season": season,
                "mode": mode,
                "status": trip["status"],
                "minutes": trip["minutes"],
                "metres": trip["metres"],
                "ferryWait": trip["ferryWait"],
            }
            geometry = None
            # Co-located origins and destinations have zero time and no line.
            if trip["status"] == "reachable" and trip["metres"] != 0:
                coordinates = route_coordinates(matrix, trip)
                if len(coordinates) < 2:
                    raise ValueError(f"Missing path for {key}")
                geometry = ogr.Geometry(ogr.wkbLineString)
                for x, y, _ in project.TransformPoints(coordinates):
                    geometry.AddPoint_2D(x, y)
                # Repeated itineraries duplicate millions of points on straight
                # sections. Remove vertices within 1 cm on the projected copy
                # only. Endpoints, network geometry and route costs stay exact.
                geometry = geometry.Simplify(0.01)
            yield record, geometry

    table(
        "facility_trips",
        "Facility trips",
        "Modelled routes from households and settlements. No line for zero distance or unavailable trips. Only unavailable trips have null time.",
        ogr.wkbLineString,
        trips(),
        nullable_integers=("minutes", "metres", "ferryWait"),
    )
    package.ExecuteSQL(
        "CREATE UNIQUE INDEX trip_lookup ON facility_trips(originId, siteId, season, mode)"
    )
    table(
        "sites",
        "Facilities",
        "Sample services at illustrative positions near their settlements. A shelter can share a school.",
        ogr.wkbPoint,
        [(site, points[site["id"]]) for site in data["sites"]],
    )
    table(
        "health_facilities",
        "All health facilities",
        "Every permanent health facility with its beds, staff, power, water and connection.",
        ogr.wkbPoint,
        [
            (record, point({"longitude": x, "latitude": y}))
            # Later rows are drawn on top, so hospitals come last.
            for record, (x, y) in sorted(
                facilities(),
                key=lambda row: list(HEALTH_LEVELS).index(row[0]["level"]),
                reverse=True,
            )
        ],
    )
    table(
        "registration_offices",
        "All civil registration offices",
        "The 22 offices with a public counter, with birth registration in their district.",
        ogr.wkbPoint,
        [
            (record, point({"longitude": x, "latitude": y}))
            for record, (x, y) in offices()
        ],
    )
    table(
        "homes",
        "Households (approximate)",
        "Approximate areas for fictional families. January amounts are in stelo.",
        ogr.wkbPoint,
        [(home, points[home["id"]]) for home in data["homes"]],
    )
    people, stories = [], []
    for person in data["people"]:
        home = person["householdId"]
        people.append(
            (
                dict(
                    person,
                    stories=", ".join(person["stories"]),
                    siteIds=", ".join(person["siteIds"]),
                ),
                points[home],
            )
        )
        for site in person["siteIds"]:
            stories.append(
                (
                    dict(
                        personId=person["id"],
                        name=person["name"],
                        householdId=home,
                        siteId=site,
                        siteName=sites[site]["name"],
                    ),
                    link(home, site),
                )
            )
    table(
        "people",
        "People (by household)",
        "Each person shares the approximate location of their household.",
        ogr.wkbPoint,
        people,
    )
    table(
        "story_links",
        "Story links (schematic)",
        "Lines connect people to places in their stories. They do not describe routes or trips.",
        ogr.wkbLineString,
        stories,
    )
    for key, name, title, _, description in STORY_TABLES:
        table(name, title, description, ogr.wkbNone, ((row, None) for row in data[key]))

    # Reuse the atlas's exact commune boundaries and existing referral attributes.
    context = ogr.Open(str(directory / "solmara-context.gpkg"))
    links = [
        (dict(record.items()), link(record["fromId"], record["toId"]))
        for record in context.GetLayerByName("demo_service_links")
    ]
    table(
        "service_links",
        "Service links",
        "Schematic health referrals and civil registration outreach between sample sites.",
        ogr.wkbLineString,
        links,
    )
    districts = {district["districtCode"]: district for district in data["districts"]}
    table(
        "districts",
        "District service totals",
        "District-wide counts of people, households and services, including facilities beyond the mapped sample.",
        ogr.wkbMultiPolygon,
        [
            (districts[feature["districtCode"]], feature.GetGeometryRef().Clone())
            for feature in context.GetLayerByName("demo_population")
        ],
    )
    communes = []
    for feature in context.GetLayerByName("demo_commune_profile"):
        zone = data["zones"][feature["zone"]]
        district = districts[feature["districtCode"]]
        row = dict(
            feature.items(),
            **zone,
            district=district["district"],
            cyclone=district["cyclone"],
        )
        communes.append((row, feature.GetGeometryRef().Clone()))
    table(
        "communes",
        "Commune indicators",
        "Household account ownership (%), poverty ranges (%) and livelihoods by zone. Cyclone exposure is assigned by district.",
        ogr.wkbMultiPolygon,
        communes,
    )


def marker(color, shape="circle", size=3.6):
    return QgsMarkerSymbol.createSimple(
        {
            "name": shape,
            "color": color,
            "size": str(size),
            "outline_color": "#fffdf8",
            "outline_width": "0.38",
        }
    )


def labels(layer, expression='"name"', distance=3.3, color="#1f3344"):
    text = QgsTextFormat()
    settlements = QgsProject.instance().mapLayersByName("Settlements")[0]
    text.setFont(settlements.labeling().settings().format().font())
    text.setSize(8.5)
    text.setColor(QColor(color))
    buffer = QgsTextBufferSettings()
    buffer.setEnabled(True)
    buffer.setSize(0.85)
    buffer.setColor(QColor("#fffdf8"))
    text.setBuffer(buffer)
    settings = QgsPalLayerSettings()
    settings.fieldName = expression
    settings.isExpression = True
    settings.placement = Qgis.LabelPlacement.OrderedPositionsAroundPoint
    settings.dist = distance
    settings.priority = 9
    settings.obstacleSettings().setFactor(2)
    settings.setFormat(text)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)


def relate(project, parent, child, key, name, *, parent_key="id"):
    relation = QgsRelation()
    relation.setId(name.replace(" ", "_").lower())
    relation.setName(name)
    relation.setReferencedLayer(parent.id())
    relation.setReferencingLayer(child.id())
    relation.addFieldPair(key, parent_key)
    if not relation.isValid():
        raise ValueError(f"Invalid atlas relationship {name}")
    project.relationManager().addRelation(relation)


def service_bookmarks(project, sites):
    manager = project.bookmarkManager()
    existing = {bookmark.name(): bookmark for bookmark in manager.bookmarks()}
    for name, settlement in (
        ("Marindi services", "ST-0516"),
        ("Pyr services", "ST-0739"),
    ):
        bounds = QgsRectangle()
        for site in sites.getFeatures():
            if site["settlementId"] == settlement:
                bounds.combineExtentWith(site.geometry().asPoint())
        if bounds.isEmpty():
            raise ValueError(f"No service area for {name}")
        # Leave space for service names and nearby households in a 4:3 view.
        center = bounds.center()
        width = 2.4 * max(bounds.width(), bounds.height() * 4 / 3)
        extent = QgsRectangle.fromCenterAndSize(center, width, width * 3 / 4)
        bookmark = existing.get(name, QgsBookmark())
        bookmark.setName(name)
        bookmark.setGroup("Solmara atlas")
        bookmark.setExtent(QgsReferencedRectangle(extent, sites.crs()))
        if name in existing:
            ok = manager.updateBookmark(bookmark)
        else:
            _, ok = manager.addBookmark(bookmark)
        if not ok:
            raise ValueError(f"Cannot save bookmark {name}")


def extend_project(project, directory, data):
    root = project.layerTreeRoot()
    context = root.findGroup("Demo context")
    shading = context.findGroup("Area shading")
    # A refresh also accepts a project already built from these same sources.
    project.removeMapLayers(
        [
            layer.id()
            for layer in project.mapLayers().values()
            if PACKAGE in layer.source()
            and layer.name() not in {"Farmland", "Service links"}
        ]
    )
    for name in (GROUP, TRIPS):
        old_group = context.findGroup(name)
        if old_group:
            context.removeChildNode(old_group)
    group = context.insertGroup(0, GROUP)
    group.setExpanded(True)
    context.findGroup("Travel time").setExpanded(True)
    source = str(directory / PACKAGE) + "|layername="
    sample = project.mapLayersByName("Health and government facilities")[0]
    root.findLayer(sample.id()).setItemVisibilityChecked(False)
    services = project.mapLayersByName("Service links")[0]
    services.setDataSource(source + "service_links", services.name(), "ogr")
    farmland = project.mapLayersByName("Farmland")[0]
    farmland.setDataSource(source + "farmland", farmland.name(), "ogr")
    root.findLayer(farmland.id()).setItemVisibilityChecked(True)
    order = list(root.customLayerOrder())

    def add(table, name, parent=group, subset="", *, visible=False, first=False):
        layer = QgsVectorLayer(source + table, name, "ogr")
        if not layer.isValid() or (subset and not layer.setSubsetString(subset)):
            raise ValueError(f"Cannot open {table} for {name}")
        project.addMapLayer(layer, False)
        node = parent.insertLayer(0, layer) if first else parent.addLayer(layer)
        node.setExpanded(False)
        node.setItemVisibilityChecked(visible)
        layer.setDisplayExpression(
            '"name"' if "name" in layer.fields().names() else '"event"'
        )
        return layer

    palette = json.loads(
        (DATA / "country/land-palette.json").read_text(encoding="utf-8")
    )
    terrain = root.findGroup("Terrain")
    built = add("built_up", "Built-up areas", terrain, visible=True, first=True)
    blocks = add("blocks", "Blocks", terrain, visible=True, first=True)
    roofs = add("roofs", "Roofs", terrain, visible=True, first=True)
    for layer, scale in ((blocks, 100000), (roofs, 25000)):
        layer.setScaleBasedVisibility(True)
        layer.setMinimumScale(scale)
        layer.setDisplayExpression(""" "settlementId" || ' · ' || "kind" """)

    farmland.setOpacity(1)
    for layer, key in (
        (farmland, "farmland"),
        (built, "builtUp"),
        (blocks, "blocks"),
        (roofs, "roofs"),
    ):
        outline = (
            {
                "outline_style": "solid",
                "outline_color": "#fffdf8",
                "outline_width": "0.10",
            }
            if key in {"farmland", "blocks"}
            else {"outline_style": "no"}
        )
        colours = palette[key]
        categories = []
        for value, colour in (
            enumerate(colours) if key == "farmland" else colours.items()
        ):
            symbol = QgsFillSymbol.createSimple({"color": colour, **outline})
            if key == "farmland":
                label = f"Cropland {value + 1}"
            else:
                label = {"centre": "Town centre", "service": "Public services"}.get(
                    value, value.title()
                )
            categories.append(QgsRendererCategory(value, symbol, label))
        field = "tone" if key == "farmland" else "kind"
        layer.setRenderer(QgsCategorizedSymbolRenderer(field, categories))

    streets = add(
        "streets",
        "Local streets and paths",
        root.findGroup("Places and transport"),
        visible=True,
    )
    streets.setRenderer(
        QgsCategorizedSymbolRenderer(
            "kind",
            [
                QgsRendererCategory(
                    value,
                    QgsLineSymbol.createSimple(
                        {"line_color": color, "line_width": width, "line_style": style}
                    ),
                    label,
                )
                for value, label, color, width, style in (
                    ("road", "Street", "#fff9ed", "0.55", "solid"),
                    ("path", "Path", "#785944", "0.28", "dash"),
                )
            ],
        )
    )
    streets.setScaleBasedVisibility(True)
    streets.setMinimumScale(65000)
    pos = order.index(farmland)
    order[pos:pos] = [roofs, blocks, built]
    order.insert(order.index(project.mapLayersByName("Roads")[0]) + 1, streets)
    # River lines meet inside lakes. Hide their submerged sections.
    lakes = project.mapLayersByName("Lakes")[0]
    rivers = project.mapLayersByName("Rivers")[0]
    order.remove(lakes)
    order.insert(order.index(rivers), lakes)
    river_labels = rivers.labeling().settings()
    river_labels.geometryGeneratorEnabled = True
    river_labels.geometryGeneratorType = Qgis.GeometryType.Line
    # Resolve the two lake outlines here. Looking up another layer from the
    # label renderer can block a parallel, offscreen QGIS render.
    mask = QgsGeometry.unaryUnion([lake.geometry() for lake in lakes.getFeatures()])
    river_labels.geometryGenerator = (
        f"difference($geometry, geom_from_wkt('{mask.asWkt(3)}'))"
    )
    rivers.setLabeling(QgsVectorLayerSimpleLabeling(river_labels))

    journeys = context.insertGroup(1, TRIPS)
    journeys.setExpanded(True)
    routes = []
    for name, site, season, color in (
        ("Elvessa · hospital walk", "HF-002", "dry", "#064fa9"),
        ("Elvessa · hospital walk", "HF-002", "rainy", "#064fa9"),
        ("Lina · school walk", "SC-001", "dry", "#7936ae"),
        ("Lina · school walk", "SC-001", "rainy", "#7936ae"),
        ("All facility trips (select rows)", None, None, "#064fa9"),
    ):
        subset = ""
        if site:
            subset = f"originId = 'HH-0000001' AND siteId = '{site}' AND season = '{season}' AND mode = 'foot'"
        route = add("facility_trips", name, journeys, subset)
        if site:
            (walk,) = route.getFeatures()
            if not walk.hasGeometry():
                raise ValueError(f"Missing {season} route for {name}")
            route.setName(f"{name} ({season}, {walk['minutes']} min)")
        route.setDisplayExpression(
            """ "originName" || ' → ' || "siteName" || ' · ' || "season" || ' · ' || "mode" """
        )
        symbol = QgsLineSymbol.createSimple(
            {"line_color": "#ffffff", "line_width": "1.55", "capstyle": "round"}
        )
        line = QgsLineSymbol.createSimple(
            {
                "line_color": color,
                "line_width": "0.9",
                "capstyle": "round",
                "line_style": "dash" if season == "rainy" else "solid",
            }
        )
        symbol.appendSymbolLayer(line.takeSymbolLayer(0))
        if site:
            route.setRenderer(QgsSingleSymbolRenderer(symbol))
        else:
            # Keep all rows queryable without painting the entire network.
            route.setRenderer(QgsNullSymbolRenderer())
            selection = route.selectionProperties()
            selection.setSelectionRenderingMode(
                Qgis.SelectionRenderingMode.CustomSymbol
            )
            selection.setSelectionSymbol(symbol)
        routes.append(route)

    homes = add("homes", "Households (approximate)")
    homes.setRenderer(QgsSingleSymbolRenderer(marker("#704532", "hexagon", 5)))
    labels(
        homes,
        """if(@map_scale < 16000 AND is_layer_visible('People (by household)'), NULL, 'Home · ' || "name")""",
        color="#704532",
    )
    people = add("people", "People (by household)")
    residents = QgsPointDisplacementRenderer()
    residents.setEmbeddedRenderer(QgsSingleSymbolRenderer(marker("#773161", size=3.5)))
    residents.setCenterSymbol(marker("#773161", size=1.2))
    residents.setCircleColor(QColor("#773161"))
    residents.setCircleRadiusAddition(1.8)
    people.setRenderer(residents)
    # A single label block lets QGIS avoid collisions between neighbouring families.
    labels(
        people,
        r"""CASE WHEN @map_scale < 16000 AND "fid" = minimum("fid", group_by:="householdId")
        THEN array_to_string(array_agg("name", group_by:="householdId"), '\n') END""",
        distance=6,
        color="#773161",
    )
    shelters = add("sites", "Emergency shelters", subset='"shelter" = 1')
    shelters.setRenderer(QgsSingleSymbolRenderer(marker("#bf4607", "star", 6)))
    labels(shelters)
    sites = add("sites", "Facilities", visible=True)
    clusters = QgsPointClusterRenderer()
    clusters.setTolerance(4.5)
    disk, count = clusters.clusterSymbol().symbolLayers()
    disk.setSize(5.6)
    disk.setColor(QColor("#163d51"))
    disk.setStrokeColor(QColor("#fffdf8"))
    disk.setStrokeWidth(0.4)
    count.setFontFamily("Arial")
    clusters.setEmbeddedRenderer(
        QgsCategorizedSymbolRenderer(
            "category",
            [
                QgsRendererCategory(value, marker(color, shape), value.title())
                for value, (color, shape) in SITE_STYLES.items()
            ],
        )
    )
    sites.setRenderer(clusters)
    root.findLayer(sites.id()).setExpanded(True)
    labels(sites, 'CASE WHEN @map_scale < 16000 THEN "name" END')
    service_bookmarks(project, sites)
    health = add("health_facilities", "All health facilities")
    health.setRenderer(
        QgsCategorizedSymbolRenderer(
            "level",
            [
                QgsRendererCategory(level, marker(color, size=size), title)
                for level, (title, color, size) in HEALTH_LEVELS.items()
            ],
        )
    )
    labels(health, 'CASE WHEN @map_scale < 60000 THEN "name" END')
    registration = add("registration_offices", "All civil registration offices")
    registration.setRenderer(QgsSingleSymbolRenderer(marker("#1f4e79", "diamond", 4.4)))
    labels(registration, 'CASE WHEN @map_scale < 200000 THEN "name" END')
    # Reserve space for the counts where sites cluster around a settlement.
    settlements = project.mapLayersByName("Settlements")[0]
    placement = settlements.labeling().settings()
    placement.dist = 4.5
    settlements.setLabeling(QgsVectorLayerSimpleLabeling(placement))
    stories = add("story_links", "Story links (schematic)")
    stories.setRenderer(
        QgsSingleSymbolRenderer(
            QgsLineSymbol.createSimple(
                {
                    "line_color": "#822a60",
                    "line_width": "0.65",
                    "line_style": "dash",
                    "capstyle": "round",
                }
            )
        )
    )
    stories.setDisplayExpression('"name" || \' · \' || "siteName"')
    tables = {}
    for _, name, title, display, _ in STORY_TABLES:
        layer = add(name, title)
        layer.setDisplayExpression(f'"{display}"')
        tables[name] = layer
    totals = add("districts", "District service totals")
    totals.setDisplayExpression('"district"')
    totals.setRenderer(
        QgsSingleSymbolRenderer(
            QgsFillSymbol.createSimple(
                {
                    "style": "no",
                    "outline_color": "#36475e",
                    "outline_width": "0.4",
                }
            )
        )
    )
    events = tables["events"]
    businesses = tables["businesses"]
    roles = tables["business_roles"]
    staff = tables["staff"]
    premises = tables["premises"]
    scenarios = tables["scenarios"]
    steps = tables["case_steps"]
    relate(project, homes, people, "householdId", "Residents")
    relate(project, people, stories, "personId", "Places in this story")
    relate(project, sites, stories, "siteId", "People at this site")
    relate(project, sites, events, "siteId", "Events at this site")
    relate(project, people, events, "personId", "Personal timeline")
    relate(
        project,
        settlements,
        premises,
        "settlementId",
        "Premises in this settlement",
        parent_key="settlement_id",
    )
    relate(project, sites, premises, "siteId", "Premises at this site")
    relate(project, premises, businesses, "premisesId", "Businesses at this address")
    relate(project, businesses, roles, "businessId", "Roles in this business")
    relate(project, people, roles, "personId", "Business roles")
    relate(project, events, roles, "fromEventId", "Roles starting at this event")
    relate(project, premises, staff, "workplaceId", "Staff at this address")
    relate(project, staff, staff, "reportsTo", "Direct reports")
    relate(project, people, scenarios, "personId", "Scenarios for this person")
    relate(project, businesses, scenarios, "businessId", "Scenarios for this business")
    relate(project, premises, scenarios, "premisesId", "Scenarios at this address")
    relate(project, tables["rules"], scenarios, "ruleId", "Scenarios using this rule")
    relate(project, events, scenarios, "startsAfter", "Scenarios after this event")
    relate(project, scenarios, steps, "scenarioId", "Steps in this scenario")
    relate(project, events, steps, "eventId", "Steps at this event")
    relate(project, staff, steps, "staffId", "Steps handled by this staff member")

    def shade(name, field, styles):
        layer = add("communes", name, shading)
        categories = []
        for value, (caption, color) in styles.items():
            symbol = QgsFillSymbol.createSimple(
                {"color": color, "outline_color": "#fffdf8", "outline_width": "0.25"}
            )
            categories.append(QgsRendererCategory(value, symbol, caption))
        layer.setRenderer(QgsCategorizedSymbolRenderer(field, categories))
        layer.setOpacity(0.72)
        return layer

    zones = data["zones"].values()
    accounts = sorted({zone["accounts"] for zone in zones})
    bands = [
        zone["poverty"]
        for zone in sorted(zones, key=lambda zone: (zone["low"], zone["high"]))
    ]
    blues = [
        "#edf8fb",
        "#d5edee",
        "#b5e1e1",
        "#84d1ca",
        "#58babc",
        "#2b9cb0",
        "#14799a",
        "#16568a",
        "#18356c",
    ]
    reds = [
        "#fff4d6",
        "#ffe5aa",
        "#ffcd84",
        "#fbb16b",
        "#f48b57",
        "#e86646",
        "#c84343",
        "#a52946",
        "#741740",
    ]
    themes = [
        shade(
            "Account access",
            "accounts",
            {
                value: (f"{value}% of households", color)
                for value, color in zip(accounts, blues, strict=True)
            },
        ),
        shade("Livelihoods", "zone", LIVELIHOODS),
        shade(
            "Poverty",
            "poverty",
            {band: (band, color) for band, color in zip(bands, reds, strict=True)},
        ),
        shade(
            "Cyclone exposure",
            "cyclone",
            {
                1: ("Most exposed districts", "#d35e37"),
                0: ("Other districts", "#bed8dc"),
            },
        ),
    ]
    order[0:0] = [
        shelters,
        people,
        homes,
        sites,
        registration,
        health,
        *routes,
        stories,
        *tables.values(),
    ]
    coverage = project.mapLayersByName("Mobile coverage")[0]
    # Show the local land uses and streets clearly at neighbourhood scales.
    coverage.setScaleBasedVisibility(True)
    coverage.setMaximumScale(30000)
    # Towns and districts often share a name. Keep only local labels up close.
    for name in ("Districts", "Provinces"):
        layer = project.mapLayersByName(name)[0]
        settings = layer.labeling().settings()
        settings.scaleVisibility = True
        settings.maximumScale = 30000
        layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    pos = order.index(coverage)
    order[pos:pos] = [totals, *themes]
    root.setCustomLayerOrder(order)
    languages = data["languages"]
    metadata = project.metadata()
    metadata.setLanguage(languages["default"])
    metadata.setAbstract(
        f"Fictional demonstration country. National language {languages['national']}. "
        f"Official languages {', '.join(languages['official'])}. "
        "Households are approximate. Story links are schematic."
    )
    project.setMetadata(metadata)
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setPresetHomePath(".")


def portable_copy(source, output):
    # QGIS stores fallback paths in layout LayerSets separately from layer sources.
    with ZipFile(source) as project, ZipFile(output, "w") as target:
        for item in project.infolist():
            data = project.read(item)
            if item.filename.endswith(".qgs"):
                document = QDomDocument()
                document.setContent(QByteArray(data))
                root = document.documentElement()
                if root.tagName() != "qgis":
                    raise ValueError(f"Cannot read {source}")
                for attribute in ("saveUser", "saveUserFull"):
                    root.removeAttribute(attribute)
                layers = document.elementsByTagName("Layer")
                for i in range(layers.length()):
                    layer = layers.item(i).toElement()
                    path = layer.attribute("source")
                    if path.startswith(str(source.parent) + "/"):
                        layer.setAttribute(
                            "source", "./" + path.removeprefix(str(source.parent) + "/")
                        )
                data = bytes(document.toByteArray(2))
            target.writestr(item, data)


def build(directory, scratch):
    data = json.loads((DATA / "country/map.json").read_text(encoding="utf-8"))
    project = QgsProject.instance()
    for name in (PROJECT, "solmara.gpkg", "solmara-context.gpkg"):
        shutil.copyfile(directory / name, scratch / name)
    refresh_travel(scratch)
    create_package(scratch, data)
    if not project.read(str(scratch / PROJECT)):
        raise ValueError(project.error())
    extend_project(project, scratch, data)
    if not project.write(str(scratch / PROJECT)):
        raise ValueError(project.error())
    project.clear()
    portable_copy(scratch / PROJECT, scratch / "portable.qgz")
    if not project.read(str(scratch / "portable.qgz")):
        raise ValueError(project.error())
    for layer in project.mapLayers().values():
        if not layer.isValid():
            raise ValueError(f"Invalid QGIS layer {layer.name()}")
    project.clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DATA / "qgis")
    args = parser.parse_args()
    # Multiple QGIS layers share the same file and open independent SQLite handles.
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    gdal.UseExceptions()
    ogr.UseExceptions()
    osr.UseExceptions()
    # QGIS can run background tasks until shutdown. Keep their data available.
    directory = args.directory.resolve()
    with TemporaryDirectory() as work:
        scratch = Path(work)
        app = QgsApplication([], False)
        from qgis.PyQt.QtGui import QFont

        app.setFont(QFont("Arial"))
        app.initQgis()
        try:
            build(directory, scratch)
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        for name in (PACKAGE, "solmara-context.gpkg"):
            shutil.copyfile(scratch / name, directory / name)
        shutil.copyfile(scratch / "portable.qgz", directory / PROJECT)
