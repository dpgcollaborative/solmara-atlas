"""Build the three Solmara demos against one fixed opening and infrastructure record."""

import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path

import infrastructure_history_model as model
from infrastructure_history_query import verify
import partner_demo_dhis2 as dhis2
import partner_demo_islands as islands
import partner_demo_tracker as tracker
import partner_demo_opencrvs as crvs
import partner_demo_openspp as spp
import partner_demo_story as story

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
HISTORY = "d8f59e1f744ad31e07e7fc742256cf312d9c131e40ecfd0b7204f7ff12222fe3"
INPUTS = {"G2": model.G2, "P2": model.P2, "history": HISTORY}
MODULES = {"dhis2": (dhis2, tracker, islands), "opencrvs": (crvs,), "openspp": (spp,)}


def sources(data):
    model.sealed(data)
    p2 = data / "reconciled"
    consumed = {f for modules in MODULES.values() for m in modules for f in m.P2_FILES}
    for release, folder, paths in (
        ("P2", p2, sorted(consumed.difference(model.FILES))),
        ("G2", data / "reference", islands.G2_FILES),
    ):
        hashes = {}
        for line in (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            digest, name = line.split("  ", 1)
            hashes[name] = digest
        for path in paths:
            if model.sha(folder / path) != hashes.get(path):
                raise ValueError(f"Changed {release} input {path}")
    history = data / "infrastructure-history"
    if model.sha(history / "SHA256SUMS") != HISTORY:
        raise ValueError("Unexpected infrastructure history")
    info = verify(history)
    if any(info["inputs"][k] != INPUTS[k] for k in ("G2", "P2")):
        raise ValueError("Infrastructure history and opening disagree")
    return p2


def rows(content, name):
    return list(csv.DictReader(io.StringIO(content[name].decode())))


def reconcile(content):
    """Reject divergent locations, participants, dates or double-counted deliveries."""
    sites = {x["code"]: x for x in rows(content, "dhis2/crosswalk.csv")}
    locations = {x["site_id"]: x for x in rows(content, "opencrvs/crosswalk.csv")}
    shared = {code for code, loc in locations.items() if loc["role"] == "health"}
    if len(shared) != 261 or shared != {
        code for code, site in sites.items() if site["opening_year"]
    }:
        raise ValueError("Health directories disagree")
    for code in shared:
        site, loc = sites[code], locations[code]
        if (site["name"], site["parent"], site["position"]) != (
            loc["name"],
            loc["commune_code"],
            loc["position"],
        ):
            raise ValueError(f"Health directories disagree on {code}")

    day = json.loads(content["checkpoints.json"])[-1]
    clinical = day["dhis2"]["events"]
    tracking = rows(content, "dhis2/tracker-readback.csv")
    if len(tracking) != len(clinical) or any(
        (
            row["occurredAt"][:10],
            row["site"],
            row["orgUnit"],
            row["subject"],
            row["source_ids"].split("|"),
        )
        != (
            event["date"],
            event["site"],
            sites[event["site"]]["uid"],
            event["subject"],
            event["sources"],
        )
        for row, event in zip(tracking, clinical)
    ):
        raise ValueError("Tracker contacts and timeline disagree")
    delivery = clinical[1]
    case = json.loads(content["opencrvs/rehearsals.json"])["marindi"]
    birth, reg = case["birth"], case["registration"]
    civil = day["opencrvs"]
    if (
        (case["case_ref"], case["birth_ref"], case["mother_id"])
        != (delivery["newborn"], delivery["occurrence"], delivery["subject"])
        or (birth["date"], birth["site_id"], birth["source_ids"])
        != (delivery["date"], delivery["site"], delivery["sources"])
        or case["notification"]["sent"] != birth["date"]
        or (reg["date"], reg["office"], reg["source_id"])
        != (civil["registered"], civil["office"], civil["source"])
        or tracking[1]["child_at_birth"] != tracking[2]["trackedEntity"]
        or tracking[1]["reference"] != case["birth_ref"]
    ):
        raise ValueError("Delivery and civil rehearsal disagree")
    intake = day["openspp"]
    timeline = rows(content, "openspp/timeline.csv")
    for row in timeline:
        if (row["date"], row["siteId"]) != story.EXPECTED[row["id"]] or row[
            "personId"
        ] != case["mother_id"]:
            raise ValueError("OpenSPP timeline and case disagree")
    people = rows(content, "openspp/people.csv")
    members = [r["id"] for r in people if r["householdId"] == intake["group"]]
    groups = {
        r["id"]: r["settlementId"] for r in rows(content, "openspp/households.csv")
    }
    communes = {
        r["place_id"]: r["commune_code"]
        for r in rows(content, "openspp/solmara-gazetteer.csv")
    }
    home = groups[intake["group"]]
    if (
        [r["id"] for r in timeline] != list(spp.STOPS)
        or len(people) + 1 != intake["people"]
        or len(members) + 1 != intake["members"]
        or len(groups) != intake["groups"]
        or case["mother_id"] not in members
        or intake["exercise_child"] != case["case_ref"]
        or birth["person_id"] is not None
        or any(
            (locations[k]["place_id"], locations[k]["commune_code"])
            != (home, communes[home])
            for k in (delivery["site"], reg["office"], clinical[0]["site"])
        )
    ):
        raise ValueError("OpenSPP household and Marindi case disagree")
    return len(shared)


def encode(value):
    return (
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode()


def viewer(content):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    program = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    uids = {r["code"]: r["uid"] for r in rows(content, "dhis2/crosswalk.csv")}
    places = {
        p["place_id"]: p["name"] for p in rows(content, "openspp/solmara-gazetteer.csv")
    }
    people = rows(content, "openspp/people.csv")
    embedded = {
        "measures": {"XS_" + code: label for code, label in dhis2.ELEMENTS.items()},
        "locations": [
            dict(r, dhis2=uids.get(r["site_id"]))
            for r in rows(content, "opencrvs/crosswalk.csv")
        ],
        "families": {
            h["id"]: dict(
                place=places[h["settlementId"]],
                members=[
                    dict(id=r["id"], name=r["givenName"] + " " + r["familyName"])
                    for r in people
                    if r["householdId"] == h["id"]
                ],
            )
            for h in rows(content, "openspp/households.csv")
        },
        "days": json.loads(content["checkpoints.json"]),
        "answers": json.loads(content["checks.json"]),
        "cases": json.loads(content["opencrvs/rehearsals.json"]),
        "cells": rows(content, "dhis2/readback.csv")
        + rows(content, "dhis2/islands-readback.csv"),
        "sites": {r["code"]: r["name"] for r in rows(content, "dhis2/crosswalk.csv")},
        "tracker": rows(content, "dhis2/tracker-readback.csv"),
        "files": {k: v.decode() for k, v in content.items() if "/" in k},
    }
    packed = json.dumps(embedded, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    theme = Path(__file__).with_suffix(".css").read_text(encoding="utf-8")
    return (
        template.replace("/* THEME */", theme)
        .replace("/* SCRIPT */", program)
        .replace("<!-- PACK -->", packed)
        .encode()
    )


def files(data=DATA):
    p2 = sources(data)
    content = {}
    for folder, modules in MODULES.items():
        for module in modules:
            for name, body in module.build(data).items():
                key = f"{folder}/{name}"
                if key in content or Path(name).name != name:
                    raise ValueError(f"Bad package path {key}")
                content[key] = body
    content["dhis2/check-values.py"] = (
        Path(__file__).with_name("partner_demo_values.py").read_bytes()
    )
    content["openspp/README.md"] = Path(spp.__file__).with_suffix(".md").read_bytes()
    events = model.read(p2 / "registers/country/timeline.csv") + model.read(
        p2 / "registers/health/timeline.csv"
    )
    days = story.checkpoints(events)
    content["checkpoints.json"] = encode(days)
    content["checks.json"] = encode(story.answers())
    directory = {s["site_id"]: s for s in model.read(p2 / "directory/combined.csv")}
    if any(directory[k]["place_id"] != "ST-0516" for _, k in story.EXPECTED.values()):
        raise ValueError("Check Marindi service locations")
    count = reconcile(content)
    content["manifest.json"] = encode(
        dict(
            fictional=True,
            as_of=model.DAY,
            inputs=INPUTS,
            shared_health_sites=count,
            checkpoints=[x["date"] for x in days],
            use="Offline training. Only use product inputs as described in each operator guide.",
        )
    )
    for license_name in ("LICENSE", "Azgaar-MIT.txt"):
        content[license_name] = (p2 / license_name).read_bytes()
    guide = (ROOT / "PARTNER-DEMOS.md").read_text(encoding="utf-8")
    content["README.md"] = guide.replace("](data/partner-demos/", "](").encode()
    content["index.html"] = viewer(content)
    content["SHA256SUMS"] = "".join(
        f"{sha256(body).hexdigest()}  {name}\n"
        for name, body in sorted(content.items())
    ).encode()
    return content


def check(root, expected):
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"Expected a local package directory at {root}")
    actual = set()
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(f"Unexpected link {name}")
        if path.is_file():
            actual.add(name)
    for name in sorted(actual | expected.keys()):
        if (
            name not in actual
            or name not in expected
            or (root / name).read_bytes() != expected[name]
        ):
            raise ValueError(f"Missing, extra or changed file {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "check"))
    parser.add_argument("folder", nargs="?", type=Path, default=DATA / "partner-demos")
    parser.add_argument(
        "--openspp",
        type=Path,
        metavar="ADDON",
        help="Compare the four P2 extracts in a local spp_demo_solmara add-on",
    )
    args = parser.parse_args()
    root = args.folder
    try:
        if args.mode == "build" and root.exists():
            raise ValueError(f"{root} already exists. Choose a new directory.")
        output = files()
        if args.openspp:
            for name, body in output.items():
                if name.startswith("openspp/") and name.endswith(".csv"):
                    target = args.openspp / "data" / Path(name).name
                    if not target.is_file() or target.read_bytes() != body:
                        raise ValueError(
                            f"OpenSPP P2 extract missing or changed at {target}"
                        )
            print("Matched the four OpenSPP P2 extracts.")
        if args.mode == "build":
            root.mkdir(parents=True)
            for name, body in output.items():
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as stream:
                    stream.write(body)
        check(root, output)
        print(f"Verified {len(output)} partner demo files in {root}")
    except (OSError, ValueError, KeyError) as err:
        parser.exit(1, f"Partner demo check failed. {err}\n")


if __name__ == "__main__":
    main()
