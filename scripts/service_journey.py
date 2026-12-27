"""Trace an M2 trip to a service, directly or via two G2 transfer stops."""

import argparse
from datetime import datetime
import json
import math
from pathlib import Path

import mobility_n_data as m2
from mobility_profiles import PROFILES, WEATHER
from mobility_query import route, read_rules, INVERSE
from service_journey_regional import paths


def minute(value):
    if value == "24:00":
        return 1440
    dt = datetime.strptime(value, "%H:%M")
    return dt.hour * 60 + dt.minute


def window(site, day, departure, seconds):
    if not 1 <= day <= 7 or not 0 <= departure < 1440:
        raise ValueError("Invalid departure")
    if seconds is None:
        return "no_arrival"
    if site["category"] == "shelter":
        return "activation_unknown"
    if not site["days"]:
        return "hours_unknown"
    rollover, at = divmod(departure + seconds / 60, 1440)
    weekday = (day - 1 + int(rollover)) % 7 + 1
    if site.get("special_hours") == "early_ferry_days" and at < minute(site["opens"]):
        return "early_opening_unknown"
    opened = str(weekday) in site["days"] and minute(site["opens"]) <= at < minute(
        site["closes"]
    )
    return "in_session" if opened else "outside_session"


def local(data, rules, door, destination, profile, weather, proposal, reverse):
    goal = (
        destination
        if isinstance(destination, int)
        else data["stop"]
        if not destination
        else next(x[0] for x in data["doors"] if x[1] == destination)
    )
    label = (
        "Temporary site junction"
        if isinstance(destination, int)
        else destination or data["name"] + " stop"
    )
    graph = dict(data, targets=[[goal, label]])
    result = route(
        graph,
        rules,
        door,
        profile=profile,
        weather=weather,
        proposal=proposal,
        return_trip=reverse,
    )
    result.update(kind="local", xy=[data["nodes"][i][:2] for i in result.pop("nodes")])
    if isinstance(destination, int):
        result.update(
            junction_node=goal,
            direction="junction_to_door" if reverse else "door_to_junction",
        )
    return result


def transfer(network, a, b, mode, weather, closed):
    trip = paths(network, a, mode, weather, closed).get(b)
    leg = dict(
        kind="regional",
        origin=a,
        destination=b,
        mode=mode,
        xy=[],
        edges=[],
        ferries=[],
        modes=[],
        status="disconnected",
        seconds=None,
        distance_m=None,
        wait=None,
    )
    if not trip:
        return leg
    for index in trip["edges"]:
        e = network["edges"][abs(index) - 1]
        leg["edges"].append(e["id"])
        coords = e["xy"] if index > 0 else e["xy"][::-1]
        if leg["xy"] and math.dist(leg["xy"][-1], coords[0]) > 0.05:
            raise ValueError("Discontinuous G2 route")
        leg["xy"].extend(coords[1:] if leg["xy"] else coords)
        ferry = e["ferry"]
        if ferry:
            leg["ferries"].append(ferry)
        leg["modes"].append(
            "ferry"
            if ferry
            else "drive"
            if mode == "mixed" and e["vehicle"][int(weather != "dry")]
            else "walk"
        )
    leg.update(
        status="unknown",
        seconds=trip["seconds"],
        distance_m=trip["metres"],
        wait=trip["wait"],
    )
    return leg


def journey(
    folder,
    network,
    sites,
    place,
    door,
    site_id,
    profile="walk",
    weather="dry",
    proposal=False,
    mode="mixed",
    back=False,
    day=2,
    departure=540,
    closed=(),
):
    site = next((s for s in sites if s["site_id"] == site_id), None)
    if not site:
        raise ValueError("Unknown service")
    if (
        profile not in PROFILES
        or weather not in WEATHER
        or mode not in ("walk", "mixed")
    ):
        raise ValueError("Invalid travel options")
    if place not in network["places"]:
        raise ValueError("Unknown origin")
    dest = site["place_id"]
    target = site["door_id"]
    rules = read_rules(folder)
    source = m2.load(folder, place)
    camp = site.get("approach")
    endpoint = site["node"] if camp else target
    legs = [
        local(
            source,
            rules,
            door,
            endpoint if dest == place else "",
            profile,
            weather,
            proposal,
            back,
        )
    ]
    if dest != place:
        a, b = (dest, place) if back else (place, dest)
        legs.append(transfer(network, a, b, mode, weather, closed))
        if target:
            legs.append(
                local(
                    m2.load(folder, dest),
                    rules,
                    target,
                    "",
                    profile,
                    weather,
                    proposal,
                    not back,
                )
            )
        if camp:
            remote = m2.load(folder, dest)
            # The connection is an existing public node. No private door or new link is created.
            remote["doors"].append([site["node"], site_id])
            legs.append(
                local(remote, rules, site_id, "", profile, weather, proposal, not back)
            )
            legs[-1].update(
                door_id="",
                junction_node=site["node"],
                direction="junction_to_stop" if back else "stop_to_junction",
            )
        if back:
            legs.reverse()
    elif closed:
        raise ValueError("Regional closures do not apply to a direct M2 journey")
    if camp:
        legs.insert(
            0 if back else len(legs),
            dict(
                kind="approach",
                status="unknown",
                xy=camp[::-1] if back else camp,
                seconds=None,
                distance_m=site["approach_m"],
            ),
        )
    for left, right in zip(legs, legs[1:]):
        if (
            left["xy"]
            and right["xy"]
            and math.dist(left["xy"][-1], right["xy"][0]) > 0.05
        ):
            raise ValueError("G2 stop mismatch")
    order = ["accessible", "assistance", "unknown", "blocked", "disconnected"]
    status = max(
        [r["status"] for r in legs] + ([] if target else ["unknown"]), key=order.index
    )
    timed = [r for r in legs if r["kind"] != "approach"]
    mapped = (
        None
        if any(r["seconds"] is None for r in timed)
        else sum(r["seconds"] for r in timed)
    )
    seconds = mapped if target else None
    when = window(site, day, departure, seconds)
    return dict(
        place_id=place,
        door_id=door,
        site_id=site_id,
        destination_place=dest,
        destination_door=target,
        source=site["source"],
        name=site["name"],
        category=site["category"],
        profile=profile,
        weather=weather,
        proposal=proposal,
        mode=mode,
        return_trip=back,
        legs=legs,
        status=status,
        mapped_seconds=mapped,
        seconds=seconds,
        window="return" if back else when,
        day=day,
        departure_min=departure,
        regional_closures=list(closed),
        basis="Incomplete approach"
        if not target
        else "Regional access unverified"
        if dest != place
        else "M2 direct",
        arrival_note="Illustrative I1 hours only. Activation, capacity and service availability unverified.",
    )


def feature(trip):
    geometry = None
    if trip["seconds"] is not None:
        lines = [
            [list(INVERSE.transform(*p, errcheck=True)) for p in leg["xy"]]
            for leg in trip["legs"]
            if len(leg["xy"]) > 1
        ]
        if lines:
            geometry = dict(type="MultiLineString", coordinates=lines)
        else:
            geometry = dict(
                type="Point",
                coordinates=list(
                    INVERSE.transform(*trip["legs"][0]["xy"][0], errcheck=True)
                ),
            )
    details = [{k: v for k, v in leg.items() if k != "xy"} for leg in trip["legs"]]
    return dict(type="Feature", geometry=geometry, properties=dict(trip, legs=details))


def load(folder):
    manifest = (folder / "SHA256SUMS").read_text().splitlines()
    files = set()
    for line in manifest:
        name = line[66:]
        p = (folder / name).resolve()
        if not p.is_relative_to(folder.resolve()) or m2.digest(p) != line[:64]:
            raise ValueError("Package mismatch at " + name)
        files.add(name)
    if (
        not {
            "journeys.js",
            "rules.js",
            "index.html",
            "graph.js",
            "reach.js",
            "cost.js",
            "map.js",
            "view.js",
            "view.css",
            "inventory.csv",
            "destinations.csv",
            "destinations.geojson",
            "SERVICE-JOURNEYS.md",
            "simulation/service_journey.py",
            "simulation/service_journey_regional.py",
            "simulation/mobility_data.py",
            "simulation/mobility_n_data.py",
            "simulation/mobility_profiles.py",
            "simulation/mobility_route.py",
            "simulation/mobility_query.py",
            "national.csv",
            "local.csv",
            "places.csv.gz",
        }
        <= files
    ):
        raise ValueError("Incomplete J1 package")
    data = json.loads(
        (folder / "journeys.js")
        .read_text()
        .strip()
        .removeprefix("const study=")
        .removesuffix(";")
    )
    if (
        data["parent"] != m2.PARENT
        or data["inventory"] != m2.digest(folder / "inventory.csv")
        or data["edition"] != "2026.8-J1"
        or len(data["places"]) != 415
    ):
        raise ValueError("Incompatible G2 study")
    if not all("places/" + p["key"] + ".js" in files for p in data["places"]):
        raise ValueError("Missing local model")
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("place")
    p.add_argument("door")
    p.add_argument("site_id")
    p.add_argument("--profile", choices=PROFILES, default="walk")
    p.add_argument("--mode", choices=("mixed", "walk"), default="mixed")
    p.add_argument("--weather", choices=WEATHER, default="dry")
    p.add_argument("--day", type=int, default=2, help="Monday=1")
    p.add_argument("--departure", default="09:00")
    p.add_argument(
        "--close",
        dest="closed",
        action="append",
        default=[],
        help="Regional edge or ferry ID",
    )
    p.add_argument("--proposal", action="store_true")
    p.add_argument("--return-trip", dest="back", action="store_true")
    p.add_argument("--geojson", action="store_true")
    args = vars(p.parse_args())
    try:
        geo = args.pop("geojson")
        args["departure"] = minute(args["departure"])
        study = load(args["folder"])
        trip = journey(**args, network=study["network"], sites=study["sites"])
        print(
            json.dumps(
                feature(trip) if geo else trip, ensure_ascii=False, allow_nan=False
            )
        )
    except (ValueError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
