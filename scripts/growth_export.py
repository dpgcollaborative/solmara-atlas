"""An offline, self-contained timeline. Local metre coordinates keep the file compact."""

from argparse import ArgumentParser
from base64 import b64encode
from contextlib import closing
import csv
import gzip
import json
from pathlib import Path

from osgeo import ogr, gdal
import shapely as s
import numpy as np

from address_build import Atlas, rows, geom
from address_export import context
from growth_build import BASE, HOMES, SOURCE, read, digest
from growth_model import YEARS, KEYS
from growth_uplands import nights, gardens
from growth_national import (
    COUNTRY,
    REGISTER,
    HOMES as FIELD_HOMES,
    field_inputs,
    TERRACES,
)
from place_setting import grades, grid, screen


def export_place(db, src, atlas, k, writer, exercises):
    loc = src.execute("select * from localities where id=?", (k,)).fetchone()
    centre = geom(loc["geom"])
    x, y = round(centre.x), round(centre.y)

    def xy(g):
        coords = s.get_coordinates(g)
        if g.geom_type == "Polygon":
            coords = coords[:-1]
        return ((coords - [x, y]) * 10).round().astype(int).ravel().tolist()

    extent = atlas.zones[k]["residential"].envelope.buffer(1350)
    areas, lines, _ = context(atlas, loc, extent)

    def shift(items, omit):
        return [
            [
                kind,
                name,
                [round(10 * (v - (y if i % 2 else x))) for i, v in enumerate(coords)],
            ]
            for kind, name, coords in items
            if kind not in omit
        ]

    terrain = shift(areas, {"built"}) + shift(lines, {"trail", "road", "ferry"})
    lanes = [
        [r["kind"], r["first_year"], r["upgrade_year"], r["name"], xy(geom(r["geom"]))]
        for r in rows(db, "lanes", k)
    ]
    former = [
        [r["kind"], r["name"], xy(geom(r["geom"]))]
        for r in rows(src, "lanes", k)
        if r["kind"] != "terrace"
    ]
    axes = [[r["kind"], r["name"], xy(geom(r["geom"]))] for r in rows(db, "axes", k)]
    marks = [[r["name"], *xy(geom(r["geom"]))] for r in rows(src, "h.waymarks", k)]
    lots = {r["id"]: r for r in rows(db, "lots", k)}
    original = {r["id"]: xy(geom(r["geom"])) for r in rows(src, "structures", k)}
    history = {r["id"]: r for r in rows(src, "h.homes", k)}
    buildings = list(rows(db, "structures", k))
    index = {r["id"]: i for i, r in enumerate(buildings)}
    parents = {
        r["parcel_id"]: i for i, r in enumerate(buildings) if r["use"] != "store"
    }
    plots = []
    for r in buildings:
        lot = lots[r["parcel_id"]]
        h = history[r["id"]]
        plots.append(
            [
                r["id"],
                xy(geom(r["geom"])),
                None if r["locked"] else original[r["id"]],
                r["first_year"],
                r["built_year"],
                r["finish"],
                r["use"],
                r["floors"],
                r["roof"],
                r["locked"],
                lot["process"],
                parents.get(lot["parent_id"]),
                xy(geom(lot["geom"])) if r["use"] != "store" else [],
                h["original_roof"],
                h["roof_year"],
            ]
        )
    # Store every shared walk suffix just once.
    nodes = {}
    walks = {}
    for r in rows(db, "walks", k):
        path = xy(geom(r["geom"]))
        nxt = -1
        for a, b in reversed(list(zip(path[::2], path[1::2]))):
            nxt = nodes.setdefault((a, b, nxt), len(nodes))
        walks[r["door_id"]] = [nxt, round(r["distance_m"]), r["grade_pct"]]
    visits = [
        [index[r["building_id"]], r["id"], r["reference_label"], *walks[r["id"]]]
        for r in rows(db, "doors", k)
    ]
    # Show just the approach to the first path vertex on the street network.
    # The full onward walk is displayed only when requested. Distances here
    # are in decimetres and allow for rounding both sets of vertices.
    network = s.STRtree(
        [s.LineString(np.reshape(a[-1], (-1, 2))) for a in axes + lanes]
    )
    coords = np.array(list(nodes))
    on_route = np.zeros(len(nodes), dtype=bool)
    on_route[
        network.query(s.points(coords[:, :2]), predicate="dwithin", distance=1.5)[0]
    ] = True
    for visit in visits:
        j = coords[visit[3], 2]
        count = 2
        while j >= 0 and not on_route[j]:
            j = coords[j, 2]
            count += 1
        if j < 0:
            raise ValueError(f"No public connection for {visit[1]}")
        visit.append(count)
    for year in YEARS:
        active = [p for p in plots if p[6] != "store" and p[3] <= year]
        lengths = {"path": 0, "lane": 0}
        for kind, start, upgrade, _, coords in lanes:
            if kind == "jetty" or year < start:
                continue
            category = "lane" if upgrade and upgrade <= year else "path"
            lengths[category] += (
                sum(
                    ((u - a) ** 2 + (v - b) ** 2) ** 0.5
                    for a, b, u, v in zip(
                        coords[::2], coords[1::2], coords[2::2], coords[3::2]
                    )
                )
                / 10
            )
        writer.writerow(
            [
                k,
                loc["name"],
                year,
                len(active),
                sum(p[4] <= year for p in active),
                sum(p[10] == "court" for p in active),
                sum(p[10] == "subdivision" for p in active),
                round(lengths["path"] / 1000, 2),
                round(lengths["lane"] / 1000, 2),
            ]
        )
    payload = dict(
        name=loc["name"],
        origin=[x, y],
        terrain=terrain,
        axes=axes,
        lanes=lanes,
        former=former,
        marks=marks,
        plots=plots,
        visits=visits,
        nodes=list(nodes),
        exercises=exercises if k == "ST-0904" else None,
    )
    packed = gzip.compress(
        json.dumps(payload, separators=(",", ":"), allow_nan=False).encode(),
        compresslevel=5,
        mtime=0,
    )
    return (
        '<script type="application/octet-stream" id="'
        + k
        + '">'
        + b64encode(packed).decode()
        + "</script>"
    )


def inventory(folder, db, src):
    """Keep local comparisons and review counts available outside the viewer."""
    catalog = {}
    dem = grid("elevation")
    steep_ids = set()
    floor_review = []
    reports = []
    for r in rows(db, "localities"):
        k = r["id"]
        record = {
            field: r[field]
            for field in (
                "name",
                "district",
                "commune",
                "zone",
                "style",
                "residents",
                "households",
            )
        }
        record["foot"] = bool(r["foot"])
        catalog[k] = record
        postcode = src.execute(
            "select postcode from localities where id=?", (k,)
        ).fetchone()[0]
        lots = list(rows(db, "lots", k))
        doors = list(rows(db, "doors", k))
        inhabited = {d["building_id"] for d in doors if d["residents"]}
        roofs = list(rows(db, "structures", k))
        homes = [r for r in roofs if r["id"] in inhabited]
        households = {d["building_id"]: d["households"] for d in doors}
        for home in homes:
            floors = home["floors"] - int(home["use"] == "mixed")
            count = households[home["id"]]
            floor_area = geom(home["geom"]).area * floors / count
            if floor_area < 48 - 1e-5:
                floor_review.append([k, home["id"], count, round(floor_area, 4)])
        steep, unknown = screen(
            grades(s.centroid([geom(h["geom"]) for h in homes]), *dem)
        )
        steep_ids.update(h["id"] for h, b in zip(homes, steep, strict=True) if b)
        walks = list(rows(db, "walks", k))
        distances = [w["distance_m"] for w in walks]
        reports.append(
            dict(
                place_id=k,
                **record,
                postcode=postcode,
                sites=len(lots),
                court_sites=sum(a["process"] == "court" for a in lots),
                moved_yards=sum(
                    a["process"] in ("court", "frontage", "backland") for a in lots
                ),
                buildings=len(roofs),
                doors=len(doors),
                mean_walk_m=round(float(np.mean(distances)), 1),
                longest_walk_m=round(max(distances), 1),
                walks_grade_unknown=sum(w["grade_pct"] is None for w in walks),
                walks_grade_12pct_plus=sum((w["grade_pct"] or 0) >= 12 for w in walks),
                occupied_buildings=len(homes),
                steep_homes=int(steep.sum()),
                home_grade_unknown=int(unknown.sum()),
            )
        )
    with TERRACES.open() as f:
        if steep_ids != {r["building_id"] for r in csv.DictReader(f)}:
            raise ValueError("Check occupied sites against the terraced homes")
    if len(catalog) != 415:
        raise ValueError("Incomplete national settlement catalogue")
    with (folder / "floor-review.csv").open("w", newline="") as stream:
        sheet = csv.writer(stream)
        sheet.writerow(["place_id", "building_id", "households", "m2_per_household"])
        sheet.writerows(floor_review)
    with (folder / "settlements.csv").open("w", newline="") as stream:
        out = csv.DictWriter(stream, fieldnames=reports[0].keys())
        out.writeheader()
        out.writerows(reports)
    return catalog


def export(folder):
    gdal.UseExceptions()
    ogr.UseExceptions()
    body = Path(__file__).with_name("growth_view.html").read_text()
    with closing(read(folder / "growth.gpkg")) as db:
        inputs = dict(db.execute("select edition,sha256 from inputs"))
        national = "2026.8" in inputs
        expected = (
            field_inputs()
            if national
            else {
                "2026.7": digest(SOURCE),
                "2026.7-A2": digest(BASE),
                "2026.7-H1": digest(HOMES),
            }
        )
        if inputs != expected:
            raise ValueError("Growth inputs changed")
    housing = FIELD_HOMES if national else HOMES
    with (
        closing(read(folder / "growth.gpkg")) as db,
        closing(read(REGISTER if national else BASE)) as src,
        closing(read(COUNTRY if national else SOURCE)) as nation,
        (folder / "phases.csv").open("w", newline="") as f,
    ):
        src.execute(
            "attach database ? as h", (housing.resolve().as_uri() + "?mode=ro",)
        )
        keys = KEYS
        if national:
            catalog = inventory(folder, db, src)
            keys = sorted(catalog)
            body = body.replace(
                "/*GROWTH_CATALOG*/null",
                json.dumps(catalog, separators=(",", ":")).replace("<", "\\u003c"),
            )
        atlas = Atlas(nation)
        writer = csv.writer(f)
        writer.writerow(
            [
                "place_id",
                "name",
                "year",
                "sites",
                "standing",
                "court_sites",
                "subdivision_sites",
                "paths_km",
                "lanes_km",
            ]
        )
        data = []
        exercises = {"nights": nights(src), "gardens": gardens()}
        for name, records in exercises.items():
            with (folder / f"orvan-{name}.csv").open("w", newline="") as output:
                sheet = csv.DictWriter(output, fieldnames=records[0].keys())
                sheet.writeheader()
                sheet.writerows(records)
        for k in keys:
            data.append(export_place(db, src, atlas, k, writer, exercises))
            print(k, "packed", len(data[-1]), "bytes", flush=True)
        if body.count("<!--DATA-->") != 1:
            raise ValueError("Missing timeline data slot")
        (folder / "Growth.html").write_text(body.replace("<!--DATA-->", "".join(data)))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    export(parser.parse_args().folder)
