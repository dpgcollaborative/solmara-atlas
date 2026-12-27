"""Join the national service supply, authored entrances and reversible I1 locations."""

from collections import Counter, defaultdict
from contextlib import closing
import csv
import gzip
import re
import sqlite3

import numpy as np
import shapely as sh

from infrastructure_banks import MAX_APPROACH_M
from map_districts import shapes
from place_setting import UTM, WGS
import population_households as ph

VERSION = "2026.8-I1"
P1 = "c80531499d261f941900c0b3e1e7dd3276d4780afefec58f318eba93da5c203f"
BASIC = "site_id place_id place district_code service kind source name operator services access".split()
DETAIL = """link host_site_id cash_out cash_in transfer account_service counter_pension requires days opens closes
special_hours tier stalls appointment_slots""".split()
AUTH = "address_id building_id shelter_address_id".split()
POINT = """door_id host_building_id unit_id label stop_id edge_id fraction approach_m dry_walk_min rainy_walk_min
dry_vehicle rainy_vehicle max_grade_pct""".split()


def minutes(value):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]|24:00", value):
        raise ValueError(f"Bad service clock {value}")
    return int(value[:2]) * 60 + int(value[3:])


def operating(row, day, minute):
    """I1 public session, Monday=1. Blank means no hours available."""
    days = row["days"]
    if not days and not row["opens"] and not row["closes"]:
        return False
    start, end = minutes(row["opens"]), minutes(row["closes"])
    if (
        start >= end
        or not days
        or not set(days) <= set("1234567")
        or len(set(days)) != len(days)
        or not 1 <= day <= 7
        or not 0 <= minute < 1440
    ):
        raise ValueError("Invalid service calendar")
    return str(day) in days and start <= minute < end


def schools(population):
    for place in ph.read_csv(population / "schools/places.csv"):
        for level in ("primary", "secondary"):
            key = place["place_id"]
            count = int(place[level + "_offerings"]) - int(place[level + "_named"])
            upper = (
                int(place["upper_offerings"])
                - int(place["secondary_named"])
                + int(key == "ST-0739")
            )
            if count < 0 or (level == "secondary" and not 0 <= upper <= count):
                raise ValueError(f"Inconsistent bands at {key}")
            for n in range(1, count + 1):
                band = (
                    "primary"
                    if level == "primary"
                    else ("lower_upper" if n <= upper else "lower")
                )
                yield dict(
                    site_id=f"I1-SC-{key}-{level[0].upper()}{n:03}",
                    place_id=key,
                    place=place["name"],
                    district_code=place["district_code"],
                    service=level + "Schools",
                    kind=level + "-school",
                    source="scenario",
                    name=f"{place['name']} {level} provision {n}",
                    services=band.replace("_", " and ") + " classes",
                    band=band,
                    access="P1 planning location only",
                    days="12345",
                    opens="08:00",
                    closes="14:00",
                )


def inventory(population, out):
    base = {s["site_id"]: s for s in ph.read_csv(population / "inventory/sites.csv")}
    schools_named = {
        (s["site_id"], s["level"] + "Schools"): s["band"]
        for s in ph.read_csv(population / "schools/named.csv")
    }
    candidates = list(schools(population))
    for sector in ("banks", "markets", "public"):
        candidates.extend(ph.read_csv(out / sector / "sites.csv"))
    sites = {}
    for candidate in candidates:
        k = candidate["site_id"]
        if k in sites or (k in base) != (candidate["source"] == "authored"):
            raise ValueError(f"Unexpected or duplicate site {k}")
        original = base.get(k, {})
        if original and any(
            candidate[field] != original[field]
            for field in ("name", "place_id", "district_code", "kind")
        ):
            raise ValueError(f"Moved authored service {k}")
        if (
            original.get("supply_keys")
            and candidate["service"] != original["supply_keys"]
        ):
            raise ValueError(f"Service disagreement {k}")
        sites[k] = candidate | original
    for k, s in base.items():
        if k not in sites:
            school = (k, s["supply_keys"].split("|")[0]) in schools_named
            if s["supply_keys"] and not school:
                raise ValueError(f"Missing sector record {k}")
            service = s["supply_keys"] or s["kind"]
            sites[k] = dict(s, source="authored", service=service)
            if school:
                sites[k].update(days="12345", opens="08:00", closes="14:00")
    supply = {
        (r["district_code"], r["service"]): int(r["planned"])
        for r in ph.read_csv(population / "inventory/district_supply.csv")
    }
    offers = []
    counts = Counter()
    for k, s in sorted(sites.items()):
        for service in s["service"].split("|"):
            key = (s["district_code"], service)
            if key in supply:
                counts[key] += 1
            offers.append(
                dict(
                    site_id=k,
                    place_id=s["place_id"],
                    district_code=s["district_code"],
                    service=service,
                    district_control=int(key in supply),
                    band=schools_named.get((k, service), s.get("band", "")),
                )
            )
    if counts != Counter(supply):
        raise ValueError("I1 does not reconcile to P1 district totals")
    return sites, offers


def candidates(reference):
    # Door IDs, national source IDs and units are deliberately distinct.
    with closing(ph.open_db(reference / "addresses/addresses.gpkg")) as db:
        db.row_factory = sqlite3.Row
        rows = [
            dict(r)
            for r in db.execute("""
        SELECT d.id door_id,d.geom,d.place_id,d.site_id,d.source_id,d.building_id host_building_id,
        b.source_id base_id,d.label,d.use,d.slope_pct,u.id unit_id,w.max_grade_pct
        FROM doors d JOIN structures b ON b.id=d.building_id
        JOIN walks w ON w.door_id=d.id
        LEFT JOIN address_units u ON u.door_id=d.id AND u.kind='shop' AND u.level=0
        WHERE (d.site_id IS NOT NULL AND d.access_point<>'shelter') OR
        (d.site_id IS NULL AND (d.use='office' OR (d.use='mixed' AND u.id IS NOT NULL))
           AND d.elevation_m IS NOT NULL AND d.id NOT IN (
           SELECT u.door_id FROM address_units u JOIN premises p ON u.id=p.unit_id
           UNION SELECT u.door_id FROM address_units u JOIN occupancy o ON u.id=o.unit_id WHERE o.source='story'))
        ORDER BY d.id""")
        ]
    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        vehicles = {
            k: (dry, wet)
            for k, dry, wet in db.execute(
                "SELECT id,dry_vehicle,rainy_vehicle FROM net_edges"
            )
        }
    geo = sh.get_coordinates(shapes(r.pop("geom") for r in rows))
    lon, lat = WGS(geo[:, 0], geo[:, 1])
    inventory = {}
    for i, r in enumerate(rows):
        r.update(
            longitude=round(float(lon[i]), 8),
            latitude=round(float(lat[i]), 8),
            xy=geo[i],
        )
        if r["door_id"] in inventory:
            raise ValueError("Duplicate commercial candidate")
        inventory[r["door_id"]] = r
    with gzip.open(
        reference / "walks/effective.csv.gz", "rt", encoding="utf-8", newline=""
    ) as stream:
        for w in csv.DictReader(stream):
            r = inventory.get(w["door_id"])
            if r is not None:
                dry, wet = vehicles[w["edge_id"]]
                r.update(
                    edge_id=w["edge_id"],
                    fraction=w["fraction"],
                    approach_m=float(w["effective_m"]),
                    dry_vehicle=dry,
                    rainy_vehicle=wet,
                    dry_walk_min=w["dry_walk_min"],
                    rainy_walk_min=w["rainy_walk_min"],
                )
    registered = {}
    pool = defaultdict(list)
    for r in rows:
        if r["site_id"]:
            if r["site_id"] in registered:
                raise ValueError("Ambiguous main entrance")
            registered[r["site_id"]] = r
        else:
            pool[r["place_id"]].append(r)
    return registered, pool


def allocate(requests, available, centre):
    """Prefer short all-season walks, then spread eligible contacts out within the town."""
    xy = np.array([r["xy"] for r in available])
    if not len(xy):
        raise ValueError(f"No commercial hosts at {requests[0]['place']}")
    distance = np.linalg.norm(xy - centre, axis=1)
    approach = np.array([r["approach_m"] for r in available])
    bank = np.array([r["dry_vehicle"] == 1 for r in available]) & (
        approach <= MAX_APPROACH_M
    )
    rainy = np.array([r["rainy_vehicle"] == 1 for r in available])
    office = np.array([r["use"] == "office" for r in available])
    grade = np.array(
        [
            float(r["max_grade_pct"] if r["max_grade_pct"] is not None else 20)
            for r in available
        ]
    )
    score = 0.9 * approach + 3 * np.minimum(grade, 50) + 0.04 * distance
    chosen = {}
    free = np.ones(len(xy), dtype=bool)
    rank = {"bankBranches": 0, "atms": 1, "moneyAgents": 2}
    for r in sorted(requests, key=lambda s: (rank[s["service"]], s["site_id"])):
        machine = r["service"] != "moneyAgents"
        allowed = free & (bank if machine else ~office)
        if r["service"] == "atms":
            allowed &= ~office
        if machine and np.any(allowed & rainy):
            allowed &= rainy
        if not np.any(allowed):
            raise ValueError(f"No candidate for {r['site_id']}")
        candidates = np.where(
            allowed,
            score - (office * 60 if r["service"] == "bankBranches" else 0),
            np.inf,
        )
        index = int(np.argmin(candidates))
        chosen[r["site_id"]] = available[index]
        free[index] = False
        # A capped spacing bonus discourages clustering without preferring the outermost parcels.
        gap = np.linalg.norm(xy - xy[index], axis=1)
        if len(chosen) == 1:
            nearest = gap
        else:
            nearest = np.minimum(nearest, gap)
        score = (
            0.9 * approach
            + 3 * np.minimum(grade, 50)
            + 0.04 * distance
            - 0.45 * np.minimum(nearest, 450)
        )
    return chosen


def build(reference, population, out):
    sites, offers = inventory(population, out)
    places = {r["id"]: r for r in ph.read_csv(reference / "current_places.csv")}
    registered, pool = candidates(reference)
    requests = defaultdict(list)
    for s in sites.values():
        if (
            s["source"] == "scenario"
            and s["service"] in ("bankBranches", "atms", "moneyAgents")
            and not s["host_site_id"]
        ):
            requests[s["place_id"]].append(s)
    assigned = {}
    for pid, group in requests.items():
        p = places[pid]
        assigned.update(
            allocate(group, pool[pid], UTM(float(p["longitude"]), float(p["latitude"])))
        )
    records = []
    for k, s in sorted(sites.items()):
        p = places[s["place_id"]]
        if (p["name"], p["district_code"]) != (s["place"], s["district_code"]):
            raise ValueError(f"Unexpected location {k}")
        row = {key: s.get(key, "") for key in BASIC + DETAIL + AUTH}
        row.update(dict.fromkeys(POINT, ""))
        row.update(
            position="centre",
            longitude=p["longitude"],
            latitude=p["latitude"],
            stop_id=p["id"],
            power=p["power"],
            water=p["water"],
            mobile=p["mobile"],
            outdoor=p["assessment"],
            power_loss=s.get("on_grid_loss", ""),
            dependency_scope=s.get("basis", "settlement only"),
        )
        if s["source"] == "authored":
            a = registered[k]
            if (a["place_id"], a["source_id"], a["base_id"]) != (
                p["id"],
                s["address_id"],
                s["building_id"],
            ):
                raise ValueError(f"Entrance mismatch {k}")
            row.update(
                position="entrance",
                stop_id=k,
                longitude=a["longitude"],
                latitude=a["latitude"],
                door_id=a["door_id"],
                host_building_id=a["host_building_id"],
                label=a["label"],
                water=s["water"],
                power=s["power"],
                outdoor=s["paired_outdoor"],
                mobile=s["connection"],
            )
        elif (a := assigned.get(s.get("host_site_id") or k)) is not None:
            if a["place_id"] != p["id"]:
                raise ValueError(f"Host mismatch {k}")
            row.update({field: a.get(field, "") for field in POINT})
            row.update(
                position="office" if a["use"] == "office" else "shop",
                longitude=a["longitude"],
                latitude=a["latitude"],
            )
        operating(row, 1, 600)
        records.append(row)
    report = dict(
        edition=VERSION,
        sites=len(records),
        offerings=len(offers),
        controlled=sum(r["district_control"] for r in offers),
        positions=Counter(r["position"] for r in records),
        sources=Counter(r["source"] for r in records),
        missing_hours=sum(not r["days"] for r in records),
        annual_calendar=False,
        wet_road_gaps=sum(
            r["position"] in ("shop", "office")
            and r["kind"] in ("atm", "bank-branch")
            and not r["rainy_vehicle"]
            for r in records
        ),
    )
    ph.write_csv(out / "sites.csv", records)
    ph.write_csv(out / "offerings.csv", offers)
    ph.write_json(out / "sites.json", report)
    return report
