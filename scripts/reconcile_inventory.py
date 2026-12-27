"""Combine the G2 examples, I1 services, P2 school plan and permanent registers."""

from collections import Counter
from pathlib import Path

from population_households import read_csv, write_csv, write_json
from reconcile_civil import index
from reconcile_population import check_source

I1 = "dccf89ca77fbfb6b5cf6c101627fec0b6c50c1718ac4988b7ab954a82c6a9c0c"
REGISTER = {"hospitals", "healthCentres", "nursingStations", "civilOffices"}
CONTROLS = REGISTER | {
    "primarySchools",
    "secondarySchools",
    "idCentres",
    "bankBranches",
    "atms",
    "moneyAgents",
    "welfareOffices",
}


def permanent(folder, old, blank):
    """Replace district slots. An ID and entrance match is required to carry forward hours."""
    sites = index(read_csv(folder / "sites.csv"), "site_id")
    pairs = list(read_csv(folder / "i1_crosswalk.csv"))
    previous = {k for k, row in old.items() if row["service"] in REGISTER}
    if (
        index(pairs, "i1_site_id").keys() != previous
        or index(pairs, "site_id").keys() != sites.keys()
    ):
        raise ValueError("Incomplete facility crosswalk")
    for pair in pairs:
        key = pair["site_id"]
        source = sites[key]
        before = old[pair["i1_site_id"]]
        retained = before["source"] == "authored"
        match = before["place_id"] == source["place_id"]
        relation = (
            "retained" if retained else ("same-place" if match else "different-place")
        )
        if (
            pair["relation"] != relation
            or pair["place_id"] != source["place_id"]
            or pair["i1_place_id"] != before["place_id"]
            or any(
                source[f] != pair[f] or pair[f] != before[f]
                for f in ("service", "district_code")
            )
            or (not retained and key in old)
        ):
            raise ValueError(f"Invalid facility crosswalk at {key}")
        if retained:
            for field in (
                "site_id",
                "name",
                "place_id",
                "kind",
                "stop_id",
                "door_id",
                "host_building_id",
                "address_id",
                "building_id",
            ):
                if before[field] != source[field]:
                    raise ValueError(f"Changed entrance identity {key} {field}")
            row = before.copy()
        else:
            if source["door_id"] or source["stop_id"] != source["place_id"]:
                raise ValueError(f"Unexpected entrance for {key}")
            row = dict(blank, source="register", position="point")
            for field in (
                "site_id",
                "name",
                "place_id",
                "place",
                "district_code",
                "service",
                "kind",
                "operator",
                "access",
                "stop_id",
                "longitude",
                "latitude",
            ):
                row[field] = source[field]
        row["services"] = source["services"]
        if source["service"] != "civilOffices":
            row.update(
                power=source["power"],
                water=source["water"],
                mobile=source["connection"],
                dependency_scope="facility",
                link=source["refers_to"],
            )
        yield row


def schools(folder, places, old, bands, blank):
    """Keep the ordinal only if the same place, service and band still need the provision."""
    named = Counter()
    upper = Counter()
    remaining = {k for k in bands if old[k[0]]["source"] == "authored"}
    for item in read_csv(folder / "named.csv"):
        key, place, level = item["site_id"], item["place_id"], item["level"]
        offer = key, level + "Schools"
        if (
            offer not in remaining
            or old[key]["place_id"] != place
            or old[key]["name"] != item["name"]
            or bands[offer] != item["band"]
        ):
            raise ValueError(f"Named school mismatch at {key}")
        remaining.remove(offer)
        named[place, level] += 1
        upper[place] += int(item["band"] == "lower_upper")
    if remaining:
        raise ValueError("Named school offering missing from P2")
    plan = index(read_csv(folder / "places.csv"), "place_id")
    if plan.keys() != places.keys():
        raise ValueError("School plan does not cover every settlement")
    for pid, p in plan.items():
        geo = places[pid]
        if geo["name"] != p["name"] or geo["district_code"] != p["district_code"]:
            raise ValueError(f"School settlement mismatch at {pid}")
        for level in ("primary", "secondary"):
            service = level + "Schools"
            count = int(p[level + "_offerings"]) - named[pid, level]
            both = int(p["upper_offerings"]) - upper[pid]
            if (
                named[pid, level] != int(p[level + "_named"])
                or count < 0
                or (level == "secondary" and not 0 <= both <= count)
            ):
                raise ValueError(f"School plan mismatch at {pid}")
            for i in range(1, count + 1):
                band = (
                    "primary"
                    if level == "primary"
                    else ("lower_upper" if i <= both else "lower")
                )
                suffix = f"SC-{pid}-{level[0].upper()}{i:03}"
                key = "I1-" + suffix
                if bands.get((key, service)) == band and old[key]["place_id"] == pid:
                    yield old[key], band
                else:
                    yield (
                        dict(
                            blank,
                            site_id="P2-" + suffix,
                            source="scenario",
                            place_id=pid,
                            place=p["name"],
                            district_code=p["district_code"],
                            service=service,
                            kind=level + "-school",
                            name=f"{p['name']} {level} provision {i}",
                            services=band.replace("_", " and ") + " classes",
                            access="P2 planning location only",
                            position="centre",
                            stop_id=pid,
                            longitude=geo["longitude"],
                            latitude=geo["latitude"],
                            power=geo["power"],
                            water=geo["water"],
                            mobile=geo["mobile"],
                            outdoor=geo["assessment"],
                            dependency_scope="settlement only",
                        ),
                        band,
                    )


def offerings(data, sites, bands):
    rows = []
    counts = Counter()
    for site in sites:
        key = site["site_id"]
        district = site["district_code"]
        for service in site["service"].split("|"):
            controlled = service in CONTROLS
            counts[district, service] += int(controlled)
            rows.append(
                dict(
                    site_id=key,
                    place_id=site["place_id"],
                    district_code=district,
                    service=service,
                    district_control=int(controlled),
                    band=bands.get((key, service), ""),
                )
            )
    for district in read_csv(data / "country/districts.csv"):
        for service in CONTROLS:
            if counts[district["districtCode"], service] != int(district[service]):
                raise ValueError(
                    f"District supply mismatch at {district['districtCode']} {service}"
                )
    return rows


def build(data: Path, folder: Path) -> dict:
    directory = folder / "directory"
    for name in (
        "combined.csv",
        "offerings.csv",
        "school_changes.csv",
        "inventory.json",
    ):
        if (directory / name).exists():
            raise FileExistsError(directory / name)
    source = data / "infrastructure"
    check_source(source, I1, ["sites.csv", "offerings.csv"])
    old = index(read_csv(source / "sites.csv"), "site_id")
    blank = dict.fromkeys(next(iter(old.values())), "")
    bands = {
        (r["site_id"], r["service"]): r["band"]
        for r in read_csv(source / "offerings.csv")
        if r["band"]
    }
    places = index(read_csv(data / "reference/current_places.csv"), "id")
    original = [
        r
        for key, r in old.items()
        if r["service"] not in REGISTER and not key.startswith("I1-SC-")
    ]
    records = original + list(permanent(directory, old, blank))
    for row, band in schools(folder / "population/schools", places, old, bands, blank):
        bands[row["site_id"], row["service"]] = band
        records.append(row)
    records.sort(key=lambda r: r["site_id"])
    sites = index(records, "site_id")
    for k, r in sites.items():
        if any(r[f] and r[f] not in sites for f in ("host_site_id", "link")):
            raise ValueError(f"Orphaned service link at {k}")
    offers = offerings(data, records, bands)
    changes = []
    for key in sorted(old.keys() | sites.keys()):
        if key.startswith(("I1-SC-", "P2-SC-")):
            r = sites.get(key) or old[key]
            changes.append(
                dict(
                    site_id=key,
                    place_id=r["place_id"],
                    district_code=r["district_code"],
                    service=r["service"],
                    band=bands[key, r["service"]],
                    action="retired"
                    if key not in sites
                    else ("retained" if key in old else "added"),
                )
            )
    summary = dict(
        sites=len(sites),
        offerings=len(offers),
        controlled=sum(r["district_control"] for r in offers),
        sources=dict(Counter(r["source"] for r in records)),
        positions=dict(Counter(r["position"] for r in records)),
        school_changes=dict(Counter(r["action"] for r in changes)),
        missing_hours=sum(not r["days"] for r in records),
        i1_manifest=I1,
    )
    write_csv(directory / "combined.csv", records)
    write_csv(directory / "offerings.csv", offers)
    write_csv(directory / "school_changes.csv", changes)
    write_json(directory / "inventory.json", summary)
    return summary
