"""Build a relocatable national QGIS project with layer relations and themes."""

from pathlib import Path
import shutil
import sys
import tempfile

from osgeo import gdal
from qgis.core import (
    QgsApplication,
    QgsProject,
    QgsFillSymbol,
    QgsMapThemeCollection,
    QgsLayerTreeModel,
    QgsCoordinateTransform,
    QgsRectangle,
    QgsRelation,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QFont

from terrain_project import (
    bookmark,
    build,
    dot,
    labels,
    line,
    palette,
    portable_copy,
    rules,
    tint,
    trail,
    road,
    PROJECT,
)


def fill(colour, border, width):
    return QgsFillSymbol.createSimple(
        {"color": colour, "outline_color": border, "outline_width": str(width)}
    )


def customise(project, add, catalog):
    root = project.layerTreeRoot()
    project.setTitle("Solmara · National model " + catalog["release"])
    meta = project.metadata()
    meta.setAbstract(
        "Fictional 1 January 2026 geography. Views compare access, reception, utility corridors and illustrative lots. The 100 m terrain refines the 400 m reference."
    )
    project.setMetadata(meta)
    groups = {}
    layers = {}
    for feature in root.findLayers():
        layers.setdefault(feature.name(), feature.layer())
    base = {node.name() for node in root.findLayers() if node.isVisible()}

    def group(title):
        tree = root.insertGroup(len(groups), title)
        groups[title] = tree
        tree.setExpanded(False)
        return tree

    def new(owner, key, title, symbol=None):
        layers[title] = add(owner, key, title, symbol, visible=False)
        return layers[title]

    def scale(layer, denominator):
        layer.setScaleBasedVisibility(True)
        layer.setMinimumScale(denominator)

    data = group("Access to services")
    trip = new(data, "hospital_access", "Hospital journey · rainy minutes")
    rules(
        trip,
        [
            (dot(col, size), rule, name, 0)
            for col, size, rule, name in [
                ("#076964", 2.45, "rainy_mixed <= 30", "Up to 30 min"),
                (
                    "#449f87",
                    2.5,
                    "rainy_mixed > 30 AND rainy_mixed <= 60",
                    "30 to 60 min",
                ),
                (
                    "#d4a044",
                    2.6,
                    "rainy_mixed > 60 AND rainy_mixed <= 120",
                    "1 to 2 hours",
                ),
                ("#b74b36", 2.7, "rainy_mixed > 120", "Over 2 hours"),
                ("#392644", 2.9, "rainy_mixed IS NULL", "No route"),
            ]
        ],
    )
    labels(
        trip,
        "CASE WHEN residents >= 20000 OR id IN ('ST-0904','ST-0739') OR @map_scale < 85000 THEN name || ' · ' || round(rainy_mixed) END",
        size=8,
    )
    trip.setDisplayExpression('"name"')
    hospital = new(data, "services", "Mapped hospitals", dot("#274366", 4.4, "square"))
    assert hospital.setSubsetString("kind IN ('district-hospital','referral-hospital')")
    for key, title in [
        ("service_access", "All service journeys"),
        ("district_supply", "District service totals"),
        ("institutions", "Institutions"),
    ]:
        new(data, key, title)
    options = group("Planning scenarios")
    proposed = new(options, "hospital_candidates", "Hospital options")
    rules(
        proposed,
        [
            (
                dot("#653760", 3.3, "diamond"),
                "max_60=1 AND min_time=1",
                "Both plans",
                0,
            ),
            (
                dot("#bd4f35", 3.3, "diamond"),
                "max_60=1 AND min_time=0",
                "One-hour plan",
                0,
            ),
            (
                dot("#097571", 3.3, "diamond"),
                "max_60=0 AND min_time=1",
                "Mean-time plan",
                0,
            ),
        ],
    )
    new(options, "planning_access", "Journeys with additional hospitals")
    new(options, "walk_access", "Journeys from homes")
    walks = new(options, "walk_paths", "Inferred walks", line("#69325c", 0.35))
    scale(walks, 30000)
    assets = group("Energy, water and telecommunications")
    a = new(assets, "availability", "Sightline checks")
    rules(
        a,
        [
            (
                dot("#7d3354", 2.5, "diamond"),
                "review='service-shadow'",
                "Modelled service in shadow",
                0,
            ),
            (
                dot("#df8e3c", 2.5, "square"),
                "review='visible-gap'",
                "Gap with a visible mast",
                0,
            ),
        ],
    )
    labels(a, "CASE WHEN @map_scale < 155000 THEN name END", size=8)
    # Separate the symbols on shared alignments, leaving all corridor
    # coordinates untouched. Offsets and widths are in print millimetres.
    for k, title, colour, offset in [
        ("power", "Distribution lines", "#b95328", 0),
        ("water", "Water supply", "#1866a5", 0.66),
        ("fibre", "Fibre links", "#663583", -0.66),
    ]:
        stroke = line(colour, 0.46, "dash" if k == "fibre" else "solid")
        stroke.symbolLayer(0).setOffset(offset)
        corridor = new(assets, "utility_links", title, stroke)
        if not corridor.setSubsetString(f"{k}=1"):
            raise ValueError(f"No {title}")
    hubs = new(assets, "utility_sites", "Supply hubs")
    rules(
        hubs,
        [
            (dot(col, 2.4, sym), f"utility='{kind}'", label, 0)
            for col, sym, kind, label in [
                ("#8b4930", "triangle", "power", "Generation"),
                ("#346387", "square", "water", "Water supply"),
                ("#69468a", "diamond", "fibre", "Exchange"),
            ]
        ],
    )
    for k, title, symbol in [
        ("tower_supply", "Mast dependencies", dot("#504c76", 2.1, "triangle")),
        ("facility_supply", "Service continuity", dot("#49677c", 2.1)),
        ("utility_routes", "Links by place", None),
    ]:
        new(assets, k, title, symbol)
    network = group("Local network")
    x = new(network, "net_crossings", "All crossings")
    rules(
        x,
        [
            (dot("#953e43", 1.8, "diamond"), "modelled=1", "Assumed footbridge", 0),
            (dot("#613e2d", 1.6, "square"), "modelled=0", "Existing crossing", 0),
        ],
    )
    for k, title, col in [
        ("net_stops", "Named stops", "#b77432"),
        ("net_nodes", "Local junctions", "#935c47"),
    ]:
        new(network, k, title, dot(col, 1.3))
    streets = new(network, "net_edges", "Connected routes")
    rules(
        streets,
        [
            (line("#247389", 0.45, "dash"), "class='ferry'", "Ferry", 0),
            (trail(), "class='trail' AND modelled=0", "Footpath", 0),
            (line("#9c533c", 0.3, "dash"), "modelled=1", "Modelled approach", 0),
            (road("#fff9ec", 0.45), "class='local road'", "Local road", 0),
            (
                road("#ffcf7e", 0.64),
                "class='main road' OR class='causeway'",
                "Main road or causeway",
                0,
            ),
        ],
    )
    labels(
        streets,
        "CASE WHEN @map_scale<8500 AND modelled=0 THEN name END",
        "#704137",
        7,
        4,
        along=True,
    )
    # Keep route centrelines off the market hall in the cadastral view.
    # The connectivity model deliberately retains its generalised stop.
    homes = group("Places and property")
    for key, title, col in [
        ("premises_links", "Premises", "#725a4a"),
        ("household_links", "Story homes", "#83618d"),
        ("residential_points", "Weighted residential origins", "#5f826b"),
    ]:
        new(homes, key, title, dot(col, 1.5))
    local_roads = new(homes, "net_edges", "Street context")
    local_roads.setRenderer(streets.renderer().clone())
    # Display the detailed perimeter in place of coarse centre segments.
    local_roads.setOpacity(0.75)
    doors = new(homes, "addresses", "Entrances", dot("#34484b", 1.0))
    scale(doors, 12000)
    labels(
        doors,
        """CASE WHEN site_id IS NOT NULL THEN site_id || '  ·  ' || address WHEN @map_scale < 4200 THEN to_string("number") END""",
        size=8,
    )
    doors.setDisplayExpression('"address"')
    market = new(homes, "market_perimeter", "Market perimeter", road("#fffeee", 1.35))
    scale(market, 20000)
    buildings = new(homes, "buildings", "Buildings", fill("#cb8962", "#805739", 0.14))
    scale(buildings, 31000)
    lots = new(homes, "parcels", "Land parcels")
    rules(
        lots,
        [
            (fill("#d4d699", "#7b8e63", 0.13), "place_id IS NULL", "Field plots", 0),
            (
                fill("#ece2bb", "#ad9d70", 0.14),
                "place_id IS NOT NULL",
                "Illustrative lots",
                0,
            ),
        ],
    )
    scale(lots, 45000)
    # Put the graph below buildings in this view. The entrance layer
    # remains above footprints and shows both doors of shared premises.
    local_node = homes.findLayer(local_roads.id())
    homes.insertChildNode(len(homes.children()) - 1, local_node.clone())
    homes.removeChildNode(local_node)
    # The elevation tint in Relief is opaque. Analysis rasters belong
    # immediately above it so switching a theme changes the visible map.
    relief = next(
        i for i, group in enumerate(root.children()) if group.name() == "Relief"
    )
    additional = root.insertGroup(relief, "Terrain analysis")
    additional.setExpanded(False)
    viewshed = new(additional, "visibility", "Visible masts")
    palette(
        viewshed,
        [(0, "#d9b891", "None"), (1, "#93b7a3", "One"), (2, "#569d99", "Two")]
        + [(i, "#1c7989", str(i)) for i in range(3, 30)],
    )
    for key, title in [
        ("slope_100m", "Slope (degrees)"),
        ("flow_direction_100m", "Fine flow direction"),
        ("water_100m", "Fine drainage network"),
        ("contributing_area_100m", "Fine upstream area (km²)"),
        ("outlet_100m", "Fine outlet index"),
        ("marindi_25m", "Marindi · 25 m"),
        ("orvan_25m", "Orvan · 25 m"),
        ("elevation", "Parent terrain · 400 m"),
    ]:
        grid = new(additional, key, title)
        if key in ("marindi_25m", "orvan_25m", "elevation"):
            tint(grid)
        if key == "water_100m":
            palette(grid, [(1, "#067395", "Rivers"), (2, "#499bba", "Lake")])
    new(additional, "basin_crosswalk", "Fine and parent basins")
    # Non-spatial register tables use the same local GeoPackage.
    registration = root.addGroup("Data register")
    registration.setExpanded(False)
    first = layers["Settlements"]
    uri = first.source().split("|")[0]
    for key, title in [
        ("model_layers", "Layer register"),
        ("model_links", "Relationships"),
        ("model_releases", "Release history"),
        ("model_inputs", "Source fingerprints"),
    ]:
        obj = QgsVectorLayer(uri + "|layername=" + key, title, "ogr")
        if not obj.isValid():
            raise ValueError("Missing register " + key)
        project.addMapLayer(obj, False)
        registration.addLayer(obj)
    by_table = {}
    for obj in project.mapLayers().values():
        table = obj.source().partition("|layername=")[2].split("|")[0]
        if table and not obj.subsetString():
            by_table[table] = obj
    # Add an unfiltered corridor layer for generic joins.
    by_table["utility_links"] = new(
        assets, "utility_links", "Shared corridors", line("#b05d3a", 0.35)
    )
    for source in (
        "walk_paths.id",
        "walk_access.origin_id",
        "hospital_candidates.id",
        "planning_access.place_id",
        "places.commune_code",
        "addresses.building_id",
        "buildings.parcel_id",
        "residential_points.address_id",
        "premises_links.address_id",
        "household_links.address_id",
        "addresses.site_id",
        "utility_routes.link_id",
        "utility_routes.place_id",
        "service_access.place_id",
        "service_access.service_id",
        "facility_supply.id",
        "tower_supply.id",
        "utility_links.edge_id",
        "net_edges.from_node",
        "net_edges.to_node",
        "basin_crosswalk.basin_id",
    ):
        table, field = source.split(".")
        target = catalog["joins"][source].rstrip("?")
        relation = QgsRelation()
        relation.setId(source.replace(".", "_"))
        relation.setName(by_table[table].name() + " · " + field)
        relation.setReferencingLayer(by_table[table].id())
        relation.setReferencedLayer(by_table[target].id())
        relation.addFieldPair(field, catalog["layers"][target]["key"])
        if not relation.isValid():
            raise ValueError("Invalid relationship " + source)
        project.relationManager().addRelation(relation)
    p = next(x for x in layers["Service points"].getFeatures() if x["id"] == "MK-001")
    xy = QgsCoordinateTransform(first.crs(), project.crs(), project).transform(
        p.geometry().asPoint()
    )
    for name, r in [("Marindi market", 300), ("Marindi valley", 5500)]:
        bookmark(
            project,
            name,
            QgsRectangle(xy.x() - r, xy.y() - r * 0.8, xy.x() + r, xy.y() + r * 0.8),
        )
    model = QgsLayerTreeModel(root)
    collection = project.mapThemeCollection()
    dark = {"Settlements", "Summits"}
    hide = {"Roads, trails and ferries"}
    for title, extra, remove in [
        (
            "Rainy hospital access",
            {"Hospital journey · rainy minutes", "Mapped hospitals"},
            dark,
        ),
        (
            "Local addresses",
            {
                "Entrances",
                "Land parcels",
                "Buildings",
                "Market perimeter",
                "Street context",
            },
            hide | dark,
        ),
        (
            "Hospital locations",
            {"Hospital options", "Mapped hospitals", "Districts"},
            dark,
        ),
        (
            "Walking approaches",
            {
                "Inferred walks",
                "Weighted residential origins",
                "Connected routes",
                "Buildings",
            },
            hide | dark,
        ),
        ("Local paths", {"Connected routes", "All crossings"}, hide),
        (
            "Mast visibility",
            {"Sightline checks", "Illustrative masts", "Visible masts"},
            dark,
        ),
        (
            "Supply corridors",
            {"Distribution lines", "Water supply", "Fibre links", "Supply hubs"},
            hide,
        ),
        ("National geography", set(), set()),
    ]:
        for node in root.findLayers():
            node.setItemVisibilityChecked(node.name() in (base | extra) - remove)
        collection.insert(
            title, QgsMapThemeCollection.createThemeFromCurrentState(root, model)
        )


def main(folder):
    # Build on disposable copies so no QGIS side files enter the snapshot.
    with tempfile.TemporaryDirectory() as work:
        scratch = Path(work)
        for file in [
            folder / "catalog.json",
            folder / "national.gpkg",
            *folder.glob("*.tif"),
        ]:
            shutil.copyfile(file, scratch / file.name)
        app = QgsApplication([], False)
        app.setFont(QFont("Arial"))
        app.initQgis()
        try:
            build(
                scratch,
                package="national.gpkg",
                elevation_key="elevation_100m",
                customise=customise,
            )
        finally:
            QgsProject.instance().clear()
            app.exitQgis()
        portable_copy(scratch / PROJECT, folder / "Solmara.qgz")


if __name__ == "__main__":
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    gdal.SetConfigOption("OGR_SQLITE_JOURNAL", "DELETE")
    main(Path(sys.argv[1]).resolve())
