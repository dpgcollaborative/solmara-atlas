"""Extract comparative emergency journeys without changing their source editions."""

import argparse
from contextlib import closing
import csv
import gzip
import json
from pathlib import Path
import sqlite3
import subprocess

from emergency_geography import MANIFEST_SHA256, verified_root
from reference_release import digest

DATA = Path(__file__).resolve().parents[1] / "data"
M2 = "dfb0c21503c4706165e51fc5d9d6fd954fe9ffe7e586c1055bc0e5b74756cf43"
J1 = "89a57c7d1ea4d761b23f85bb7c0ebc3f36b5b731c97fcdbb3b7c3b9da3511ba9"
PROFILES = ("walk", "chair")
BINS = ("accessible", "assistance", "unknown", "blocked", "disconnected")


def verified(folder, expected, names):
    manifest = folder / "SHA256SUMS"
    if digest(manifest) != expected:
        raise ValueError(f"Unexpected {folder.name} manifest")
    checks = {line[66:]: line[:64] for line in manifest.read_text().splitlines()}
    for name in names:
        if name not in checks or digest(folder / name) != checks[name]:
            raise ValueError(f"Changed {folder.name} input {name}")
    return folder


def storm_edges(root, network):
    """C3 combined inspections pause every public link touching a flagged node."""
    flags = {}
    with (root / "climate/storms/crossings.csv").open() as f:
        for r in csv.DictReader(f):
            if r["flag"] == "all":
                flags.setdefault(r["scenario"], set()).add(r["crossing_id"])
    with closing(
        sqlite3.connect((root / "solmara.gpkg").as_uri() + "?mode=ro", uri=True)
    ) as db:
        nodes = dict(db.execute("SELECT id,node_id FROM net_crossings"))

    def edges(suffix, clear=None):
        sites = flags["drained" + suffix] & flags["cyclone" + suffix]
        if clear:
            sites.remove(clear)
        closed = {nodes[k] for k in sites}
        return sorted(e["id"] for e in network["edges"] if {e["a"], e["b"]} & closed)

    return edges(""), edges("_p14"), edges("_p14", "TC-TN-47066619_-49184198")


def scenarios(storm):
    reference, wet, detour = storm
    return {
        "cyclone": dict(
            place="LC-040105-03",
            door="D-040105-03-100191",
            site="HF-005",
            weather="storm",
            departure="12:45",
            alt={"departure": "11:00"},
            baseline=reference,
            closed=wet,
            restored=detour,
            question="Can Fioreta reach the clinic before it closes?",
            changes=[
                "Reference storm",
                "Stronger storm",
                "Improve local paths",
                "Clear one crossing",
            ],
            brief="Keep storm conditions on local paths. Compare the reference inspection list with the list under 14% more rain. Test local improvements while crossings stay shut, or release one crossing after a hypothetical inspection.",
            limit="HF-005 is the health centre. The story map tracks a different trip to a hospital. A clearance here is an assumption, never an inspection finding.",
            run="11111",
            decision=1,
            metric="clinic_slots",
            second="heard",
            discussion="The generator can protect appointment slots or speed up reports. Who could use those slots while the road is cut?",
        ),
        "drought": dict(
            place="LC-020207-02",
            door="D-020207-02-100439",
            site="MK-001",
            weather="dry",
            departure="07:00",
            alt={"departure": "15:00"},
            closed=[],
            question="Can a grower get to the market without a ride?",
            changes=[
                "Public transport",
                "No ride",
                "Improve local paths",
                "Restore the ride",
            ],
            brief="Try a drought briefing at Marindi Market Hall. Galel loses an affordable ride. Keep roads dry and compare walking the regional leg with local path improvements or renewed access to public transport.",
            limit="The market is an alternative meeting point. The story distributes seed at Odrena or Galel. No route to the irrigation store or ability to pay a fare is inferred.",
            run="10110",
            decision=3,
            metric="timely",
            second="tenant_timely",
            discussion="Moving the counter to Galel changes who can collect seed. Which households would a market briefing still miss?",
        ),
        "ash": dict(
            place="ST-0739",
            door="D-0739-16145",
            site="BK-006",
            weather="dry",
            departure="05:30",
            alt={"departure": "10:00"},
            closed=["FR-02"],
            question="Does the ferry get you to the bank in time?",
            changes=[
                "Ordinary sailing",
                "Ferry suspended",
                "Improve local paths",
                "Resume sailings",
            ],
            brief="Hold land conditions fixed. Suspend only the Pyr ferry in both directions. Compare local improvements during the closure with restoring the ordinary passenger timetable.",
            limit="The timetable tests normal service recovery. The story’s cargo clearance and limited passenger trips do not reopen scheduled service. Boarding, available cash and successful withdrawal remain unverified.",
            run="01100",
            decision=2,
            metric="pairs_waiting",
            second="stock_days",
            discussion="Transfer gear helps at the landing. What happens if someone cannot get from their front door to the ferry?",
        ),
        "slope": dict(
            place="ST-0904",
            door="D-0904-100702",
            site="SC-006",
            weight_place="ST-0271",
            weather="rain",
            weight_weather="storm",
            departure="06:00",
            alt={"walkLimit": 600},
            closed=["NE-1ff0c6efe6cacdcb"],
            question="Can a later arrival get to the harbour hall?",
            changes=[
                "Rainy day",
                "Orvan trail shut",
                "Improve local paths",
                "Reopen the trail",
            ],
            brief="The original families have already left Orvan. Test a separate journey from the hillside. Close one trail after ground movement, then try local improvements or a hypothetical reopening.",
            limit="This is the separate hall door. Only choice B on night one opens it for four nights. A modelled trip establishes neither safe passage nor an available place.",
            run="00001",
            decision=0,
            metric="harbour_hall",
            second="gap_nights",
            discussion="Opening one hall helps three families. Where would you meet people who cannot reach either reception site?",
        ),
    }


def regional(network, q, dest):
    """J1 has fixed regional costs. Do not combine its minutes with a timetable."""
    from service_journey_regional import paths

    mode = "walk" if q["mode"] == "walk" else "mixed"
    p = paths(network, q["place"], mode, q["weather"], q["closed"]).get(dest)
    edges = [] if not p else [network["edges"][abs(k) - 1]["id"] for k in p["edges"]]
    return dict(mode=mode, seconds=round(p["seconds"], 3) if p else None, edges=edges)


def weights(folder, demos):
    wanted = {}
    for ex in demos.values():
        ex["weights"] = {profile: {} for profile in PROFILES}
        wanted[ex["weight_place"], ex["site"], ex["weight_weather"]] = ex
    with gzip.open(folder / "places.csv.gz", "rt", newline="") as f:
        for r in csv.DictReader(f):
            ex = wanted.get((r["place_id"], r["site_id"], r["weather"]))
            if ex and r["profile"] in PROFILES and r["mode"] == "mixed":
                layout = {"0": "today", "1": "proposal"}[r["proposal"]]
                counts = {key: int(r[key]) for key in BINS}
                results = ex["weights"][r["profile"]]
                if layout in results or sum(counts.values()) != ex["residents"]:
                    raise ValueError("Invalid J1 resident weights")
                results[layout] = counts
    for ex in demos.values():
        if any(len(v) != 2 for v in ex["weights"].values()):
            raise ValueError("Missing J1 resident weights")


def examples():
    root = verified(
        verified_root(),
        MANIFEST_SHA256,
        ["solmara.gpkg", "climate/storms/crossings.csv"],
    )
    mobility = verified(
        DATA / "mobility-national", M2, ["doors.csv", "settlements.csv"]
    )
    journeys = verified(
        DATA / "service-journeys",
        J1,
        [
            "journeys.js",
            "places.csv.gz",
            "destinations.csv",
            "simulation/service_journey_regional.py",
        ],
    )
    if digest(Path(__file__).with_name("service_journey_regional.py")) != digest(
        journeys / "simulation/service_journey_regional.py"
    ):
        raise ValueError("J1 regional solver differs from its published copy")
    study = json.loads(
        (journeys / "journeys.js")
        .read_text()
        .strip()
        .removeprefix("const study=")
        .removesuffix(";")
    )
    if (study["parent"], study["mobility"]) != (MANIFEST_SHA256, M2):
        raise ValueError("J1 geography or mobility mismatch")
    network = study["network"]
    demos = scenarios(storm_edges(root, network))
    with (mobility / "settlements.csv").open() as f:
        places = {r["place_id"]: r for r in csv.DictReader(f)}
    with (mobility / "doors.csv").open() as f:
        wanted = {ex["door"] for ex in demos.values()}
        homes = {
            r["door_id"]: r["place_id"]
            for r in csv.DictReader(f)
            if r["door_id"] in wanted
        }
    with (journeys / "destinations.csv").open() as f:
        sites = {
            r["site_id"]: r for r in csv.DictReader(f) if r["source"] == "authored"
        }
    for ex in demos.values():
        place, door, site = ex["place"], ex["door"], sites[ex["site"]]
        if homes[door] != place or not site["door_id"]:
            raise ValueError("Unexpected service or origin")
        dest = site["place_id"]
        weight = ex.setdefault("weight_place", place)
        ex.setdefault("weight_weather", ex["weather"])
        ex.update(
            origin=places[place]["name"],
            destination=site["name"],
            entrance=site["door_id"],
            end=dest,
            end_name=places[dest]["name"],
            weight_name=places[weight]["name"],
            residents=int(places[weight]["residents"]),
            hours=[site["opens"], site["closes"]],
            works=[places[p]["work"] for p in (place, dest)],
        )
        closed = ex.pop("closed")
        before = dict(
            place=place,
            door=door,
            site=ex["site"],
            day=2,
            departure=ex["departure"],
            mode="public",
            weather=ex["weather"],
            proposal=False,
            closed=ex.pop("baseline", []),
            walkLimit=480,
            visit=30,
        )
        shock = dict(before, closed=closed, mode="public" if closed else "walk")
        ex["stages"] = {}
        for key, q in [
            ("before", before),
            ("shock", shock),
            ("works", dict(shock, proposal=True)),
            ("response", dict(before, closed=ex.pop("restored", []))),
        ]:
            ex["stages"][key] = dict(query=q, regional=regional(network, q, dest))
        bounds = {
            e for stage in ex["stages"].values() for e in stage["regional"]["edges"]
        }
        # Thin the display copy to metre precision. Keep edge IDs for exact GIS joins.
        ex["map"] = {
            "edges": {
                e["id"]: [[round(x), round(y)] for x, y in e["xy"]]
                for e in network["edges"]
                if e["id"] in bounds
            },
            "from": [round(float(places[place][k])) for k in ("x", "y")],
            "to": [round(float(places[dest][k])) for k in ("x", "y")],
        }
        if ex["site"] == "BK-006":
            ex["map"]["land"] = [
                [[round(x), round(y)] for x, y in ring] for ring in study["land"]
            ]
    weights(journeys, demos)
    return demos


def validate_trip(trip):
    status = trip["status"]
    if status not in (*BINS, "no_service"):
        raise ValueError("Unexpected journey status")
    seconds = trip["seconds"]
    if status in ("blocked", "disconnected", "no_service"):
        if seconds is not None:
            raise ValueError("Failed trip has a duration")
    elif not isinstance(seconds, (float, int)) or not 0 <= seconds < float("inf"):
        raise ValueError("Invalid duration")


def extract(result, entrance):
    validate_trip(result)
    if result["destination_door"] != entrance or result["edition"] != "2026.8-R1":
        raise ValueError("Wrong R1 edition or service entrance")
    trip = {k: result[k] for k in ["status", "reason", "seconds", "arrival", "window"]}
    trip["legs"] = [
        {k: v for k, v in leg.items() if k not in ("xy", "edges", "skipped")}
        for leg in result["legs"]
    ]
    home = result["home"]
    if home:
        validate_trip(home)
    trip["home"] = (
        {k: home[k] for k in ("status", "reason", "seconds", "arrival", "lastFerries")}
        if home
        else None
    )
    if trip["seconds"] is not None:
        if (
            abs(sum(leg["seconds"] for leg in trip["legs"]) - trip["seconds"]) > 0.01
            or not home
        ):
            raise ValueError("Missing leg or return check")
    elif trip["arrival"] is not None or home or trip["legs"]:
        raise ValueError("Failed trip reported as complete")
    return trip


def assemble(demos, run, manifest):
    batch = []

    def ask(q, ex, store, key):
        batch.append((q, ex, store, key))

    for key, ex in demos.items():
        for stage in ex["stages"].values():
            stage["trips"] = {}
            for profile in PROFILES:
                for suffix, override in [("", {}), ("_alt", ex["alt"])]:
                    ask(
                        {**stage["query"], "profile": profile, **override},
                        ex,
                        stage["trips"],
                        profile + suffix,
                    )
        if key == "slope":
            ex["host_query"] = dict(
                place=ex["end"],
                door="D-0271-08149",
                site=ex["site"],
                weather="storm",
                day=2,
                departure="06:00",
            )
            ex["host"] = {}
            for profile in PROFILES:
                ex["host"][profile] = {}
                for label in ("today", "proposal"):
                    ask(
                        dict(
                            ex["host_query"],
                            profile=profile,
                            proposal=label == "proposal",
                        ),
                        ex,
                        ex["host"][profile],
                        label,
                    )
    results = run([q for q, _, _, _ in batch])
    for (q, ex, store, key), result in zip(batch, results, strict=True):
        if any(result["options"][k] != v for k, v in q.items()):
            raise ValueError("Regional result out of order")
        trip = extract(result, ex["entrance"])
        trip["stop_window"] = visit_window(
            trip["window"], trip["arrival"], ex["hours"][1], result["options"]["visit"]
        )
        if result["visitFits"] is not {"fits": True, "short": False}.get(
            trip["stop_window"]
        ):
            raise ValueError("Inconsistent service hours in R1 and J1")
        store[key] = trip
    return dict(
        parents={
            "reference": MANIFEST_SHA256,
            "mobility-national": M2,
            "service-journeys": J1,
            "regional-access": manifest,
        },
        cases=demos,
    )


def visit_window(window, arrival, closes, visit):
    if window != "in_session":
        return window
    h, m = map(int, closes.split(":"))
    return "short" if arrival + visit * 60 > h * 3600 + m * 60 else "fits"


def rows(payload):
    for slug, ex in payload["cases"].items():
        for stage, record in ex["stages"].items():
            for key, t in record["trips"].items():
                profile, _, alt = key.partition("_")
                q = {**record["query"], **(ex["alt"] if alt else {})}
                home = t["home"] or {}
                yield dict(
                    exercise=slug,
                    stage=stage,
                    profile=profile,
                    variant=alt or "base",
                    origin=q["place"],
                    door=q["door"],
                    site=q["site"],
                    entrance=ex["entrance"],
                    day=q["day"],
                    departure=q["departure"],
                    walk_limit_min=q["walkLimit"],
                    weather=q["weather"],
                    mode=q["mode"],
                    proposal=int(q["proposal"]),
                    closed="|".join(q["closed"]),
                    status=t["status"],
                    seconds=t["seconds"],
                    arrival_s=t["arrival"],
                    window=t["window"],
                    stop_window=t["stop_window"],
                    visit_min=q["visit"],
                    return_status=home.get("status"),
                    return_seconds=home.get("seconds"),
                    return_arrival_s=home.get("arrival"),
                    j1_mode=record["regional"]["mode"],
                    j1_stop_seconds=record["regional"]["seconds"],
                )


OUTPUT = DATA / "emergency/access.json"
R1 = "047f22e69ec6c06124a9354654ff4cdfd7ece8ebbde2f8245cfd5172437991f7"


def refresh():
    demos = examples()
    places = {ex[k] for ex in demos.values() for k in ("place", "end")}
    files = [
        "query.cjs",
        "model.cjs",
        "timetable.js",
        "journeys.js",
        *[f"places/{p}.js" for p in places],
    ]
    folder = verified(DATA / "regional-access", R1, files)
    timetable = json.loads(
        (folder / "timetable.js")
        .read_text()
        .strip()
        .removeprefix("const timetable=")
        .removesuffix(";")
    )
    if timetable["parents"] != {
        "reference": MANIFEST_SHA256,
        "mobility-national": M2,
        "service-journeys": J1,
    }:
        raise ValueError("R1 was built against different travel inputs")

    def run(queries):
        return json.loads(
            subprocess.run(
                ["node", str(folder / "query.cjs")],
                input=json.dumps(queries),
                text=True,
                stdout=subprocess.PIPE,
                check=True,
            ).stdout
        )

    return assemble(demos, run, R1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    data = json.dumps(refresh(), ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    if check:
        if OUTPUT.read_text() != data:
            raise SystemExit("Stale access journeys")
        print("Verified the emergency access snapshot")
    else:
        OUTPUT.write_text(data)
