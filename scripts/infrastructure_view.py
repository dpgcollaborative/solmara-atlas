"""Compose a portable field atlas. All displayed paths and counts come from the I1 run."""

import argparse
import re
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import shapely as sh

from hillside_overview import chart, project, xy, path
from infrastructure_sites import VERSION
import infrastructure_detail as local
from place_setting import UTM
import population_households as ph
from population_view import hillshade


def typed(r):
    def cast(x):
        if x == "":
            return ""
        if x.lstrip("-").isdigit():
            return int(x)
        if "." in x:
            try:
                return float(x)
            except ValueError:
                return x
        return x

    keep = {"number", "code", "source_ids", "label", "isic4_division", "special_hours"}
    return {k: (v if k in keep else cast(v)) for k, v in r.items()}


def coordinates(db, reference):
    layer = chart(db)
    del layer["bands"]
    layer["relief"] = hillshade(reference)

    def select(sql):
        rows = list(db.execute(sql))
        return {r["id"]: p for r, p in zip(rows, project(rows), strict=True)}

    points = select("SELECT geom,id FROM net_stops ORDER BY id")
    edges = select("SELECT geom,id FROM net_edges ORDER BY id")
    roads = defaultdict(list)
    for e in db.execute(
        "SELECT id,dry_vehicle,ferry_id FROM net_edges WHERE kind<>'approach' ORDER BY id"
    ):
        kind = "ferry" if e["ferry_id"] else "roads" if e["dry_vehicle"] else "trails"
        roads[kind].append(path(edges[e["id"]].simplify(35)))
    for k, v in roads.items():
        layer[k] = "".join(v)
    return layer, points, edges


def exercises():
    """Keep the portable reveal cards and the facilitator guide in sync."""
    text = (ph.ROOT / "INFRASTRUCTURE-DEMOS.md").read_text(encoding="utf-8")
    sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    items = []
    for i, section in enumerate(sections, 1):
        heading, body = section.strip().split("\n\n", 1)
        prefix, _, question = body.split("**", 2)
        roles = body.split("**")[1].rstrip(".")
        prompt, reveal = question.strip().split("\n\n", 1)
        if (
            not heading.startswith(f"{i}. ")
            or prefix
            or not roles
            or not prompt
            or not reveal
        ):
            raise ValueError("Malformed workshop exercise")
        items.append(
            dict(
                number=i,
                title=heading.split(". ", 1)[1],
                roles=roles,
                question=prompt,
                evidence=reveal,
            )
        )
    if len(items) != 8:
        raise ValueError("Missing exercise")
    return items


def payload(reference, population, out):
    def read(name):
        return ph.read_csv(out / (name + ".csv"))

    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        layer, points, edges = coordinates(db, reference)
    profiles = {r["profile"]: typed(r) for r in read("economy/profiles")}
    names = {r["place_id"]: r for r in ph.read_csv(population / "places.csv")}
    positions = {
        r["id"]: xy(UTM(float(r["longitude"]), float(r["latitude"])))
        for r in ph.read_csv(reference / "current_places.csv")
    }
    places = {}
    for r in read("economy/places"):
        key = r["place_id"]
        x, y = positions[key]
        places[key] = dict(
            typed(r),
            x=x,
            y=y,
            district=names[key]["district_name"],
            commune=names[key]["commune_name"],
            activities=[],
            rain=[],
        )
    order = list(places)
    for r in read("economy/activities"):
        places[r["place_id"]]["activities"].append(
            [r["label"], r["flow"], r["evidence_scope"], r["source_ids"]]
        )
    for r in read("economy/seasonality"):
        if r["case"] == "baseline":
            series = places[r["place_id"]]["rain"]
            if int(r["month"]) != len(series) + 1:
                raise ValueError("Out of sequence monthly climate")
            series.append(round(float(r["rain_mm"])))
    sites = {}
    for r in read("sites"):
        coord = UTM(float(r["longitude"]), float(r["latitude"]))
        x, y = xy(coord)
        data = typed(
            {
                k: v
                for k, v in r.items()
                if v
                and k
                in (
                    "site_id place_id kind service name operator services access source label days opens closes special_hours "
                    "tier stalls position host_site_id door_id cash_out appointment_slots power water mobile outdoor".split()
                )
            }
        )
        if r["days"]:
            data["days"] = r["days"]
        if r["stop_id"]:
            data["stop_offset"] = round(
                sh.Point(coord).distance(points[r["stop_id"]]), 1
            )
        sites[r["site_id"]] = dict(data, x=x, y=y)
    cuts = list(map(typed, read("fallback/markets")))
    places_lost = defaultdict(dict)
    for r in read("fallback/places"):
        places_lost[r["site_id"], r["case"], r["season"]][r["place_id"]] = int(
            r["lost60"]
        )
    for r in cuts:
        r["losses"] = places_lost[r["site_id"], r["case"], r["season"]]
    routes = []
    for r in read("markets/supply"):
        keys = r.pop("edge_ids").split("|")
        coords = [xy(points[r[k]].coords[0]) for k in ("origin", "destination")]
        routes.append(
            dict(
                typed(r),
                path="".join(path(edges[k].simplify(12)) for k in keys),
                ends=coords,
            )
        )
    reach = {}
    for folder, plus in [("access", ""), ("sensitivity", "lanes/")]:

        def field(r):
            return plus + "/".join(r[k] for k in ("service", "case", "season"))

        for r in read(folder + ("/national" if not plus else "/access")):
            reach[field(r)] = dict(typed(r), values=[], nearest=[])
        for r in read(folder + "/places"):
            entry = reach[field(r)]
            if order[len(entry["values"])] != r["place_id"]:
                raise ValueError("Place access alignment")
            entry["values"].append(int(r["within60"]))
            entry["nearest"].append(r["plurality_site"])
    pay = {}
    for prefix, names in (
        ("regional", ("payday/national", "payday/places")),
        ("lanes", ("refit/trials", "sensitivity/origins", "refit/places")),
    ):
        trials = defaultdict(list)
        for r in read(names[0]):
            k = prefix + "/" + r["run"]
            if r["slot_min"] == "4":
                trials[k].append(int(r["paid"]))
                if r["seed"] == "2026":
                    pay[k] = dict(typed(r), values=[])
        if prefix == "regional":
            for r in read("payday/sensitivity"):
                if r["slot_min"] == "4":
                    trials[prefix + "/" + r["run"]].append(int(r["paid"]))
        for k, v in trials.items():
            pay[k].update(low=min(v), high=max(v))
        for name in names[1:]:
            for r in read(name):
                values = pay[prefix + "/" + r["run"]]["values"]
                if order[len(values)] != r["place_id"]:
                    raise ValueError("Payment origin alignment")
                values.append([int(r["credits"]), int(r["paid"])])
    accounts = {r["scenario"]: typed(r) for r in read("accounts/stress")}
    before = {r["household_id"]: typed(r) for r in read("accounts/households")}
    return dict(
        edition=VERSION,
        exercises=exercises(),
        detail=local.build(reference, out),
        map=layer,
        places=places,
        order=order,
        profiles=profiles,
        sites=sites,
        cuts=cuts,
        routes=routes,
        reach=reach,
        pay=pay,
        accounts=accounts,
        before=before,
        controls=json.loads((out / "sites.json").read_text()),
    )


def build(reference, population, out):
    data = payload(reference, population, out)
    base = Path(__file__)
    page = base.with_suffix(".html").read_text(encoding="utf-8")
    js = base.with_suffix(".js").read_text(encoding="utf-8")
    encoded = json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", r"\u003c")
    target = out / "Infrastructure.html"
    with target.open("x", encoding="utf-8") as f:
        f.write(page.replace("/*PROGRAM*/", js).replace("/*DATA*/", encoded))
    return target.stat().st_size


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(build(ph.selected(), ph.ROOT / "data/population", cli.parse_args().folder))
