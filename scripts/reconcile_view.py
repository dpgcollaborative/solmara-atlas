"""Draw the 2026 national service edition directly from its registered inputs."""

from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from hillside_overview import chart, project, path, xy, UTM
from population_view import hillshade, numbers
from population_households import open_db
from reconcile_verify import read

HERE = Path(__file__).resolve().parent


def payload(reference, folder):
    # Closing the PyQGIS project can deregister GDAL's drivers in this process.
    from osgeo import gdal

    if not gdal.GetDriverCount():
        gdal.AllRegister()
    population = folder / "population"
    directory = folder / "directory"
    areas = {r["code"]: numbers(r) for r in read(population / "area_services.csv")}
    places = {r["place_id"]: numbers(r) for r in read(population / "places.csv")}
    years = defaultdict(list)
    for r in read(folder / "registers/country/population-by-year.csv"):
        years[r["areaCode"]].append([int(r["year"]), int(r["residents"])])
    for r in read(population / "registration/places.csv") + read(
        population / "schools/places.csv"
    ):
        places[r["place_id"]].update(numbers(r))
    for p in places.values():
        p["parents"] = ["XS", p["province_code"], p["district_code"], p["commune_code"]]
        p.update(code=p["place_id"], level="settlement")
    all_areas = areas | places
    for r in read(population / "registration/denominators.csv"):
        if r["measure"] == "under5_registered":
            all_areas[r["code"]]["p1_u5"] = int(r["p1_denominator"])
    pyramids = defaultdict(lambda: [[0, 0] for i in range(17)])
    for r in read(population / "ages.csv"):
        place = r["place_id"]
        band = min(int(r["age_years"]) // 5, 16)
        for code in [place, *places[place]["parents"]]:
            for i, sex in enumerate(["male", "female"]):
                pyramids[code][band][i] += int(r[sex])
    for r in read(population / "area_age_sex.csv"):
        band = int(r["ageBand"].split("-")[0].removesuffix("+")) // 5
        if pyramids[r["areaCode"]][band][r["sex"] == "female"] != int(r["residents"]):
            raise ValueError("The chart disagrees with the published age and sex table")
    sites = {}
    quality = {r["site_id"]: r for r in read(directory / "point_quality.csv")}
    for r in read(directory / "sites.csv"):
        key = r["site_id"]
        pos = xy(UTM(float(r["longitude"]), float(r["latitude"])))
        stop = xy(UTM(float(r["stop_lon"]), float(r["stop_lat"])))
        sites[key] = (
            r
            | dict(pos=pos, stop=stop)
            | {k: quality[key][k] for k in ("status", "issues", "shift_m")}
        )
    assignments = defaultdict(list)
    for r in read(directory / "assignments.csv"):
        assignments[r["place_id"]].append([r["site_id"], int(r["residents"])])
    reach = defaultdict(dict)
    for r in read(directory / "access/places.csv"):
        k = r["place_id"]
        scenario = "-".join(r[c] for c in ("service", "season", "case"))
        if int(r["residents"]) != places[k]["residents"] or scenario in reach[k]:
            raise ValueError(f"Wrong denominator for {k}")
        reach[k][scenario] = [
            int(r["within60"]),
            int(r["unreachable"]),
            r["plurality_site"],
            r["p50_min"],
            r["centre_position"],
        ]
    with closing(open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        base = chart(db)
        del base["bands"]
        rows = db.execute(
            "select place_id,geom from places order by place_id"
        ).fetchall()
        for r, g in zip(rows, project(rows), strict=True):
            places[r["place_id"]]["pos"] = xy(g.coords[0])
        rows = db.execute(
            "select adm3_pcode,geom from adm3 order by adm3_pcode"
        ).fetchall()
        communes = {
            r["adm3_pcode"]: path(g) for r, g in zip(rows, project(rows), strict=True)
        }
    if (
        len(places) != 415
        or set(places) != set(reach)
        or set(areas) != set(years)
        or any(len(r) != 16 for r in reach.values())
    ):
        raise ValueError("Incomplete service comparison")
    capacity = defaultdict(dict)
    counters = defaultdict(dict)
    handoffs = defaultdict(dict)
    for r in read(folder / "capacity/places.csv"):
        variant = r["season"] + "-" + r["case"]
        values = int(r["served"]), int(r["unmet"])
        if sum(values) != reach[r["place_id"]]["hospitals-" + variant][0]:
            raise ValueError("Wrong hospital reach")
        capacity[r["place_id"]][variant] = values
    for r in read(folder / "counters/places.csv"):
        variant = r["scenario"].removesuffix("_mixed") + "-" + r["case"]
        if int(r["births"]) != places[r["place_id"]]["births"]:
            raise ValueError("Wrong counter denominator")
        counters[r["place_id"]][variant] = r["screen"]
    for r in read(folder / "counters/notifications.csv"):
        variant = r["scenario"].removesuffix("_mixed") + "-" + r["case"]
        handoffs[r["origin_id"]][variant] = r
    return dict(
        capacity=capacity,
        counters=counters,
        handoffs=handoffs,
        base=base,
        relief=hillshade(reference),
        communes=communes,
        areas=areas,
        places=places,
        sites=sites,
        reach=reach,
        years=years,
        pyramids=pyramids,
        assignments=assignments,
    )


def build(reference, folder, output=None, standalone=False):
    data = payload(reference, folder)
    template = (HERE / "reconcile_view.html").read_text()
    payload_json = json.dumps(
        data, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).replace("<", "\\u003c")
    body = template.replace(
        "__SCRIPT__", (HERE / "reconcile_view.js").read_text()
    ).replace("__DATA__", payload_json)
    links = "" if standalone else '<a href="journeys/index.html">Door journeys ↗</a>'
    case_link = (
        ""
        if standalone
        else '<a class="route" href="cases/index.html">Follow Nela, Halvi and Orra ↗</a>'
    )
    body = body.replace("__CASES__", case_link)
    (output or folder / "index.html").write_text(
        body.replace("__LINKS__", links), encoding="utf8"
    )
