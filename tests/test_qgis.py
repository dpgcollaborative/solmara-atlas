"""Inspect the offline QGIS delivery without requiring a desktop GIS."""

import json
import sqlite3
import unittest
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

DATA = Path(__file__).resolve().parents[1] / "data"
QGIS = DATA / "qgis"
COUNTRY = json.loads((DATA / "country/map.json").read_text(encoding="utf-8"))


class AtlasProjectTests(unittest.TestCase):
    def test_land_use_and_streets_draw_without_covering_roads(self):
        with ZipFile(QGIS / "solmara-context.qgz") as project:
            document = ET.fromstring(project.read("solmara-context.qgs"))
        tree = document.find("layer-tree-group")
        layers = {layer.get("name"): layer for layer in tree.iter("layer-tree-layer")}
        order = [item.text for item in tree.findall("custom-order/item")]
        names = [
            "Roads",
            "Local streets and paths",
            "Lakes",
            "Rivers",
            "Roofs",
            "Blocks",
            "Built-up areas",
            "Farmland",
            "Land",
        ]
        positions = [order.index(layers[name].get("id")) for name in names]
        self.assertEqual(positions, sorted(positions))
        coverage = document.find(
            "./projectlayers/maplayer[layername='Mobile coverage']"
        )
        self.assertEqual(coverage.get("hasScaleBasedVisibilityFlag"), "1")
        self.assertEqual(float(coverage.get("maxScale")), 30000)
        for name in ("Districts", "Provinces"):
            rendering = document.find(
                f"./projectlayers/maplayer[layername='{name}']/labeling/settings/rendering"
            )
            self.assertEqual(rendering.get("scaleVisibility"), "1")
            # QGIS writes the label maximumScale denominator as scaleMin.
            self.assertEqual(float(rendering.get("scaleMin")), 30000)
        rivers = document.find("./projectlayers/maplayer[layername='Rivers']/labeling")
        expression = ET.tostring(rivers, encoding="unicode")
        self.assertIn("difference($geometry, geom_from_wkt(", expression)
        self.assertNotIn("aggregate(", expression)
        with closing(
            sqlite3.connect(
                (QGIS / "solmara-country.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            for name, table in (
                ("Roofs", "roofs"),
                ("Blocks", "blocks"),
                ("Built-up areas", "built_up"),
                ("Farmland", "farmland"),
                ("Local streets and paths", "streets"),
            ):
                self.assertEqual(layers[name].get("checked"), "Qt::Checked")
                self.assertEqual(
                    layers[name].get("source"),
                    f"./solmara-country.gpkg|layername={table}",
                )
                path = DATA / "country" / (table.replace("_", "-") + ".geojson")
                features = json.loads(path.read_text(encoding="utf-8"))["features"]
                fields = list(features[0]["properties"])
                self.assertCountEqual(
                    db.execute(
                        f"SELECT {','.join(fields)} FROM {table} WHERE geom IS NOT NULL"
                    ),
                    [
                        tuple(
                            None if f["properties"][key] == "" else f["properties"][key]
                            for key in fields
                        )
                        for f in features
                    ],
                )
                field = "tone" if table == "farmland" else "kind"
                categories = document.findall(
                    f"./projectlayers/maplayer[layername='{name}']//categories/category"
                )
                self.assertEqual(
                    {str(f["properties"][field]) for f in features},
                    {c.get("value") for c in categories},
                )

    def test_land_colours_and_detail_match_the_shared_palette(self):
        with ZipFile(QGIS / "solmara-context.qgz") as project:
            document = ET.fromstring(project.read("solmara-context.qgs"))
        palette = json.loads(
            (DATA / "country/land-palette.json").read_text(encoding="utf-8")
        )
        for name, key, scale in (
            ("Roofs", "roofs", 25000),
            ("Blocks", "blocks", 100000),
            ("Built-up areas", "builtUp", None),
            ("Farmland", "farmland", None),
        ):
            layer = document.find(f"./projectlayers/maplayer[layername='{name}']")
            if scale:
                self.assertEqual(layer.get("hasScaleBasedVisibilityFlag"), "1")
                self.assertEqual(float(layer.get("minScale")), scale)
            renderer = layer.find("renderer-v2")
            self.assertEqual(
                renderer.get("attr"), "tone" if key == "farmland" else "kind"
            )
            colours = {}
            for category in renderer.findall("categories/category"):
                number = category.get("symbol")
                options = renderer.findall(
                    f"symbols/symbol[@name='{number}']/layer/Option/Option"
                )
                style = {option.get("name"): option.get("value") for option in options}
                rgb = bytes(map(int, style["color"].split(",")[:3]))
                colours[category.get("value")] = "#" + rgb.hex()
                if key in {"farmland", "blocks"}:
                    self.assertEqual(float(style["outline_width"]), 0.1)
                    self.assertEqual(style["outline_style"], "solid")
                else:
                    self.assertEqual(style["outline_style"], "no")
            expected = palette[key]
            if key == "farmland":
                expected = {str(i): colour for i, colour in enumerate(expected)}
            self.assertEqual(colours, {k: v.lower() for k, v in expected.items()})

    def test_facility_trips_keep_seasonal_results_and_draw_only_chosen_routes(self):
        with ZipFile(QGIS / "solmara-context.qgz") as project:
            document = ET.fromstring(project.read("solmara-context.qgs"))
        group = document.find(
            "./layer-tree-group/layer-tree-group[@name='Demo context']"
            "/layer-tree-group[@name='Facility trips']"
        )
        self.assertIsNotNone(group)
        layers = {node.get("name"): node for node in group.findall("layer-tree-layer")}
        self.assertTrue(
            all(node.get("checked") == "Qt::Unchecked" for node in layers.values())
        )
        selection = document.find(
            "./projectlayers/maplayer[layername='All facility trips (select rows)']"
        )
        self.assertEqual(selection.find("renderer-v2").get("type"), "nullSymbol")
        self.assertIsNotNone(selection.find("selection//symbol"))
        with closing(
            sqlite3.connect(
                (QGIS / "solmara-country.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            for name, site, season, minutes in (
                ("Elvessa · hospital walk", "HF-002", "dry", 21),
                ("Elvessa · hospital walk", "HF-002", "rainy", 27),
                ("Lina · school walk", "SC-001", "dry", 3),
                ("Lina · school walk", "SC-001", "rainy", 4),
            ):
                label = f"{name} ({season}, {minutes} min)"
                route = document.find(f"./projectlayers/maplayer[layername='{label}']")
                ink = route.findall(".//renderer-v2//Option[@name='line_color']")[-1]
                expected = "6,79,169," if site == "HF-002" else "121,54,174,"
                self.assertTrue(ink.get("value").startswith(expected), label)
                subset = layers[label].get("source").split("|subset=")[1]
                self.assertEqual(
                    db.execute(
                        "SELECT originId, siteId, season, mode, status, minutes FROM facility_trips "
                        f"WHERE {subset}"
                    ).fetchall(),
                    [("HH-0000001", site, season, "foot", "reachable", minutes)],
                )
            trips = json.loads(
                (DATA / "country/travel.json").read_text(encoding="utf-8")
            )["trips"]
            self.assertCountEqual(
                db.execute(
                    "SELECT DISTINCT originId, originName FROM facility_trips "
                    "WHERE originId LIKE 'HH-%'"
                ),
                [
                    (
                        home["id"],
                        ", ".join(
                            person["name"]
                            for person in COUNTRY["people"]
                            if person["householdId"] == home["id"]
                        ),
                    )
                    for home in COUNTRY["homes"]
                ],
            )
            self.assertCountEqual(
                db.execute(
                    "SELECT originId, siteId, season, mode, minutes, metres, ferryWait, status, "
                    "geom IS NOT NULL FROM facility_trips"
                ),
                [
                    (
                        *key.split("/"),
                        row["minutes"],
                        row["metres"],
                        row["ferryWait"],
                        row["status"],
                        row["status"] == "reachable" and bool(row["path"]),
                    )
                    for key, row in trips.items()
                ],
            )

    def test_project_opens_offline_with_one_set_of_facilities(self):
        with ZipFile(QGIS / "solmara-context.qgz") as project:
            xml = project.read("solmara-context.qgs")
        document = ET.fromstring(xml)
        self.assertNotIn("saveUser", document.attrib)
        self.assertNotIn(b"/Users/", xml)
        self.assertNotIn(b"/Volumes/", xml)
        languages = COUNTRY["languages"]
        self.assertEqual(
            document.findtext("./projectMetadata/language"), languages["default"]
        )
        self.assertIn(
            ", ".join(languages["official"]),
            document.findtext("./projectMetadata/abstract"),
        )
        self.assertEqual(
            {layout.get("name") for layout in document.findall("./Layouts/Layout")},
            {"Country", "Marindi valley"},
        )
        self.assertCountEqual(
            [
                bookmark.get("name")
                for bookmark in document.findall("./Bookmarks/Bookmark")
            ],
            [
                "Country",
                "Marindi valley",
                "Navaro approaches",
                "Marindi services",
                "Pyr services",
            ],
        )
        for source in document.findall("./Layouts//LayerSet/Layer"):
            self.assertTrue(source.get("source").startswith("./solmara.gpkg|"))
        layers = document.findall("./projectlayers/maplayer")
        label_font = next(
            layer.find(".//text-style").get("fontFamily")
            for layer in layers
            if layer.findtext("layername") == "Settlements"
        )
        for layer in layers:
            path = layer.findtext("datasource").split("|")[0]
            if path == "./solmara-country.gpkg":
                for style in layer.findall(".//text-style"):
                    self.assertEqual(style.get("fontFamily"), label_font)
            self.assertIn(
                path,
                {"./solmara.gpkg", "./solmara-context.gpkg", "./solmara-country.gpkg"},
            )
            self.assertTrue((QGIS / path).is_file())
        self.assertEqual(
            {
                item.text
                for item in document.findall("./layer-tree-group/custom-order/item")
            },
            {layer.findtext("id") for layer in layers},
        )
        context = document.find(
            "./layer-tree-group/layer-tree-group[@name='Demo context']"
        )
        family = context.find("./layer-tree-group[@name='People and services']")
        self.assertIsNotNone(family)
        visible = [
            node.get("name")
            for node in family.findall("layer-tree-layer")
            if node.get("checked") == "Qt::Checked"
        ]
        self.assertEqual(visible, ["Facilities"])
        self.assertEqual(
            family.find("./layer-tree-layer[@name='Facilities']").get("expanded"), "1"
        )
        home = document.find(
            "./projectlayers/maplayer[layername='Households (approximate)']"
        )
        self.assertIn("Home · ", home.find(".//labeling//text-style").get("fieldName"))
        totals = family.find("./layer-tree-layer[@name='District service totals']")
        self.assertEqual(totals.get("checked"), "Qt::Unchecked")
        self.assertEqual(
            totals.get("source"), "./solmara-country.gpkg|layername=districts"
        )
        sample = context.find(
            "./layer-tree-layer[@name='Health and government facilities']"
        )
        self.assertEqual(sample.get("checked"), "Qt::Unchecked")
        shading = context.find("./layer-tree-group[@name='Area shading']")
        self.assertEqual(shading.get("mutually-exclusive"), "1")
        self.assertEqual(
            {node.get("name") for node in shading.findall("layer-tree-layer")},
            {
                "Mobile coverage",
                "Population density",
                "Development zones",
                "Account access",
                "Poverty",
                "Livelihoods",
                "Cyclone exposure",
            },
        )
        categories = document.findall(
            "./projectlayers/maplayer[layername='Facilities']//categories/category"
        )
        self.assertEqual(
            {node.get("value") for node in categories},
            {site["category"] for site in COUNTRY["sites"]},
        )

    def test_service_story_tables_match_the_map_and_open_by_name(self):
        with ZipFile(QGIS / "solmara-context.qgz") as project:
            document = ET.fromstring(project.read("solmara-context.qgs"))
        group = document.find(
            "./layer-tree-group/layer-tree-group[@name='Demo context']"
            "/layer-tree-group[@name='People and services']"
        )
        with closing(
            sqlite3.connect(
                (QGIS / "solmara-country.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            attributes = dict(
                db.execute(
                    "SELECT table_name, identifier FROM gpkg_contents "
                    "WHERE data_type='attributes'"
                )
            )
            for key, table, title, display in (
                ("businesses", "businesses", "Businesses", "name"),
                ("businessRoles", "business_roles", "Business roles", "role"),
                ("staff", "staff", "Staff", "name"),
                ("premises", "premises", "Premises", "name"),
                ("rules", "rules", "Service rules", "service"),
                ("scenarios", "scenarios", "Scenarios", "title"),
                ("caseSteps", "case_steps", "Case steps", "action"),
            ):
                with self.subTest(table=table):
                    self.assertEqual(attributes.get(table), title)
                    node = group.find(f"layer-tree-layer[@name='{title}']")
                    self.assertEqual(
                        node.get("source"), f"./solmara-country.gpkg|layername={table}"
                    )
                    layer = document.find(
                        f"./projectlayers/maplayer[layername='{title}']"
                    )
                    self.assertEqual(
                        layer.findtext("previewExpression"), f'"{display}"'
                    )
                    rows = db.execute(f"SELECT * FROM {table}")
                    fid, *fields = [column[0] for column in rows.description]
                    self.assertEqual(fid, "fid")
                    self.assertCountEqual(fields, COUNTRY[key][0])
                    self.assertCountEqual(
                        [row[1:] for row in rows],
                        [
                            tuple(row[field] or None for field in fields)
                            for row in COUNTRY[key]
                        ],
                    )

    def test_people_and_services_relations_use_the_right_keys(self):
        with ZipFile(QGIS / "solmara-context.qgz") as project:
            document = ET.fromstring(project.read("solmara-context.qgs"))
        names = {
            layer.findtext("id"): layer.findtext("layername")
            for layer in document.findall("./projectlayers/maplayer")
        }
        actual = []
        for relation in document.findall("./relations/relation"):
            parent = names[relation.get("referencedLayer")]
            child = names[relation.get("referencingLayer")]
            (pair,) = relation.findall("fieldRef")
            self.assertEqual(
                pair.get("referencedField"),
                "settlement_id" if parent == "Settlements" else "id",
            )
            actual.append((parent, child, pair.get("referencingField")))
        people = "People (by household)"
        links = "Story links (schematic)"
        self.assertCountEqual(
            actual,
            [
                ("Households (approximate)", people, "householdId"),
                (people, links, "personId"),
                ("Facilities", links, "siteId"),
                ("Facilities", "Timeline", "siteId"),
                (people, "Timeline", "personId"),
                ("Settlements", "Premises", "settlementId"),
                ("Facilities", "Premises", "siteId"),
                ("Premises", "Businesses", "premisesId"),
                ("Businesses", "Business roles", "businessId"),
                (people, "Business roles", "personId"),
                ("Timeline", "Business roles", "fromEventId"),
                ("Premises", "Staff", "workplaceId"),
                ("Staff", "Staff", "reportsTo"),
                (people, "Scenarios", "personId"),
                ("Businesses", "Scenarios", "businessId"),
                ("Premises", "Scenarios", "premisesId"),
                ("Service rules", "Scenarios", "ruleId"),
                ("Timeline", "Scenarios", "startsAfter"),
                ("Scenarios", "Case steps", "scenarioId"),
                ("Timeline", "Case steps", "eventId"),
                ("Staff", "Case steps", "staffId"),
            ],
        )

    def test_people_services_and_stories_match_the_map(self):
        with closing(
            sqlite3.connect(
                (QGIS / "solmara-country.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone(), ("ok",))
            db.row_factory = sqlite3.Row
            for table in ("sites", "homes", "people", "events"):
                actual = {}
                for row in db.execute(f"SELECT * FROM {table}"):
                    actual[row["id"]] = {
                        key: row[key]
                        for key in row.keys()
                        if key not in {"fid", "geom"}
                    }
                expected = {}
                for row in COUNTRY[table]:
                    fields = {}
                    for key, value in row.items():
                        if isinstance(value, list):
                            value = ", ".join(value)
                        fields[key] = None if value == "" else value
                    expected[row["id"]] = fields
                self.assertEqual(actual, expected, table)
            db.row_factory = None
            self.assertCountEqual(
                db.execute("SELECT personId, siteId FROM story_links"),
                [
                    (person["id"], site)
                    for person in COUNTRY["people"]
                    for site in person["siteIds"]
                ],
            )
            self.assertCountEqual(
                db.execute("SELECT fromId, toId FROM service_links"),
                [
                    (site["id"], site["link"])
                    for site in COUNTRY["sites"]
                    if site["link"]
                ],
            )
            self.assertEqual(
                db.execute(
                    "SELECT COUNT(*) FROM people p JOIN homes h ON p.householdId=h.id AND p.geom=h.geom"
                ).fetchone()[0],
                len(COUNTRY["people"]),
            )

    def test_district_totals_match_the_country_and_population_boundaries(self):
        with closing(
            sqlite3.connect(
                (QGIS / "solmara-country.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            db.row_factory = sqlite3.Row
            rows = [dict(row) for row in db.execute("SELECT * FROM districts")]
        with closing(
            sqlite3.connect(
                (QGIS / "solmara-context.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            geometry = dict(
                db.execute("SELECT districtCode, geom FROM demo_population")
            )
        for row in rows:
            row.pop("fid")
            self.assertEqual(row.pop("geom"), geometry[row["districtCode"]])
        self.assertCountEqual(rows, COUNTRY["districts"])

    def test_communes_inherit_zone_estimates_and_district_exposure(self):
        profiles = json.loads(
            (DATA / "context/commune-profiles.geojson").read_text(encoding="utf-8")
        )
        districts = {d["districtCode"]: d for d in COUNTRY["districts"]}
        expected = []
        for feature in profiles["features"]:
            props = feature["properties"]
            zone = COUNTRY["zones"][props["zone"]]
            expected.append(
                (
                    props["communeCode"],
                    zone["accounts"],
                    zone["poverty"],
                    zone["livelihoods"],
                    districts[props["districtCode"]]["cyclone"],
                )
            )
        with closing(
            sqlite3.connect(
                (QGIS / "solmara-country.gpkg").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            self.assertCountEqual(
                db.execute(
                    "SELECT communeCode, accounts, poverty, livelihoods, cyclone FROM communes"
                ),
                expected,
            )
