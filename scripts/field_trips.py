"""Publish comparable journeys for the story households, service sites and crossings."""

import argparse
from contextlib import closing
import csv
from collections import Counter
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile

import crossing_access
from current_model import write_csv
from field_network import DATA, PARENT, EDITION
import national_catalog as nc
from national_transport import Router
import study_view


def travel(field):
    package = field / "solmara.gpkg"
    routed = Router(package)
    old = Router(PARENT / "solmara.gpkg")
    with (DATA / "country/facility-travel.csv").open() as stream:
        samples = list(csv.DictReader(stream))
    origins = sorted(
        k for k, v in routed.stops.items() if v["kind"] in {"place", "home"}
    )
    destinations = sorted(k for k, v in routed.stops.items() if v["kind"] == "facility")
    totals = Counter()
    values = {}
    for site in destinations:
        for season in ("dry", "rainy"):
            for mode in ("mixed", "walk", "drive"):
                now = routed.targets([site], mode, season)
                prior = old.targets([site], mode, season)
                for key in origins:
                    a, b = prior.get(key), now.get(key)
                    totals[mode + "_runs"] += 1
                    if a != b:
                        totals[mode + "_changed"] += 1
                        if not a or not b:
                            totals[mode + ("_lost" if a else "_gained")] += 1
                    values[key, site, season, "foot" if mode == "walk" else mode] = b
    for row in samples:
        key = tuple(row[k] for k in ("originId", "siteId", "season", "mode"))
        r = values[key]
        row.update(
            status="reachable" if r else "unreachable",
            minutes=round(r[0], 5) if r else "",
            metres=round(r[1], 3) if r else "",
            ferryWait=r[2] if r else "",
        )
    write_csv(field / "facility-travel.csv", samples)
    nc.write(field / "trip_changes.json", dict(totals))
    trips = [
        routed.route("HH-0000001", site, mode, season)
        for site in ("MK-001", "AT-002")
        for season in ("dry", "rainy")
        for mode in ("walk", "mixed")
    ]
    nc.write(field / "market/journeys.json", trips)
    print(totals, flush=True)
    # The crossing viewer needs a DEM next to the file, only for relief construction.
    with tempfile.TemporaryDirectory() as work:
        local = Path(work) / package.name
        shutil.copyfile(package, local)
        shutil.copyfile(
            DATA / "national/elevation_100m.tif", local.parent / "elevation_100m.tif"
        )
        runs = {}
        rows = [
            r
            for season in ("dry", "rainy")
            for plan in crossing_access.PLANS
            for r in crossing_access.screen(local, season, plan, runs=runs)
        ]
        write_csv(field / "crossings.csv", rows)
        crossing_access.write_view(local, field / "Crossings.html", runs)


def context(field):
    """Serve the existing study renderer the same unchanged regional rasters."""
    runoff = field.parent / "studies/runoff"
    if not runoff.exists():
        shutil.copytree(DATA / "studies/runoff", runoff)
    study_view.render(field)
    for name in ("Simulations.html", "Access.html", "Crossings.html"):
        path = field / name
        text = path.read_text().replace(
            "Fictional geography &nbsp; / &nbsp; 2026.6</small>",
            f"Fictional geography &nbsp; / &nbsp; {EDITION}</small>",
        )
        text = text.replace(
            "Hospital route from the centre", "Hospital route from the stop"
        )
        text = text.replace(
            "metres of water head at the centre",
            "metres of water head at the modelled connection",
        )
        text = text.replace(
            "AccessMod supplies travel times over land.",
            "A directed 100 m travel grid reproduces the previous AccessMod study and uses the revised roads.",
        )
        text = text.replace(
            "AccessMod 5 · capacity model", "Travel grid · capacity model"
        )
        text = text.replace(
            "journeys start at place centres.",
            "journeys start at settlement stops. Marindi uses the River Road stop.",
        )
        text = text.replace(
            "from each of 415 place centres.",
            "from each of 415 settlement stops. In Marindi this is the River Road stop.",
        )
        text = text.replace(
            "The total counts every resident at their centre.",
            "Times use the corresponding stop. Marindi boards on River Road, 41 m from the place marker.",
        )
        text = text.replace(
            "have a route from their place centre.",
            "have a route from their settlement stop.",
        )
        text = text.replace(
            "Starting near homes, ", "In the weighted sample of 16,326 door walks, "
        )
        path.write_text(text)
    with closing(nc.read(field / "solmara.gpkg")) as db:
        counts = dict(db.execute("SELECT id, features FROM model_layers"))
    if counts["net_edges"] != 1280:
        raise ValueError("Check market edges")
    # Keep projects portable when a user takes just this release out of the tree.
    support = field / "basemaps"
    support.mkdir()
    with (
        ZipFile(PARENT / "Studies.qgz") as src,
        ZipFile(field / "Studies.qgz", "x") as dst,
    ):
        for item in src.infolist():
            data = src.read(item)
            if item.filename.endswith(".qgs"):
                for path in (
                    "national/elevation_100m.tif",
                    "studies/runoff/cyclone_excess_mm.tif",
                    "studies/runoff/marindi_severe_depth.tif",
                    "studies/runoff/orvan_severe_depth.tif",
                ):
                    label = ("../" + path).encode()
                    if label not in data:
                        raise ValueError("Unknown study layer " + path)
                    shutil.copyfile(DATA / path, support / Path(path).name)
                    data = data.replace(
                        label, ("./basemaps/" + Path(path).name).encode()
                    )
                data = data.replace(
                    b"journeys from place centres", b"journeys from settlement stops"
                )
                data = data.replace(b"AccessMod", b"Travel grid").replace(
                    b"Simulated service", b"2026.8 service"
                )
            dst.writestr(item, data)


def build(field):
    if json.loads((field / "summary.json").read_text())["release"] != EDITION:
        raise ValueError("Build the 2026.8 register first")
    travel(field)
    context(field)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("field", type=Path)
    build(cli.parse_args().field.resolve())
