"""Reconcile the permanent facility registers to the frozen G2 and I1 editions."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import math
from pathlib import Path

import shapely as sh

from map_districts import shapes
from place_setting import UTM, WGS
from population_households import G2, open_db, read_csv, write_csv, write_json
from reconcile_sites_access import access
from reconcile_population import check_source

I1 = "dccf89ca77fbfb6b5cf6c101627fec0b6c50c1718ac4988b7ab954a82c6a9c0c"
SERVICES = {
    "referral-hospital": "hospitals",
    "district-hospital": "hospitals",
    "health-centre": "healthCentres",
    "nursing-station": "nursingStations",
    "civil-registration-office": "civilOffices",
    "cr-office": "civilOffices",
}
TOTALS = dict(hospitals=14, healthCentres=102, nursingStations=145, civilOffices=22)


def index(rows, key="id"):
    result = {}
    for row in rows:
        k = row[key]
        if not k or k in result:
            raise ValueError(f"Duplicate or missing {key} {k}")
        result[k] = row
    return result


def validate_referrals(health):
    for k in health:
        node = k
        seen = set()
        while node:
            if node in seen or node not in health:
                raise ValueError(f"Invalid referral chain from {k}")
            seen.add(node)
            node = health[node]["refers_to"]
        if "HF-001" not in seen:
            raise ValueError(f"Missing national referral from {k}")


def directory(data, places):
    health = index(read_csv(data / "health/facilities.csv"))
    staffing = index(read_csv(data / "health/staffing.csv"), "facilityId")
    equipment = index(read_csv(data / "health/infrastructure.csv"), "facilityId")
    if not health.keys() == staffing.keys() == equipment.keys():
        raise ValueError("Incomplete facility roster")
    examples = index(
        r
        for r in read_csv(data / "country/services.csv")
        if r["operator"] in {"MOH", "CRPD"}
    )
    offices = index(read_csv(data / "country/registration-offices.csv"))
    # Shared health IDs must agree before the fuller health record can take precedence.
    for k, r in examples.items():
        if r["operator"] == "MOH" and r["kind"] != "health-outreach":
            h = health[k]
            if (
                (r["name"], r["kind"], r["settlementId"])
                != (h["name"], h["level"], h["settlementId"])
                or any(float(r[c]) != float(h[c]) for c in ("longitude", "latitude"))
                or (r["link"] and r["link"] != h["refersTo"])
            ):
                raise ValueError(f"Conflicting source example {k}")
    if (health.keys() | examples.keys()) & offices.keys():
        raise ValueError("Overlapping registration directories")
    rows = {}
    for k, r in sorted((examples | offices | health).items()):
        example = examples.get(k, {})
        pid = r["settlementId"]
        p = places[pid] if pid else {}
        commune, district = p.get("commune_code", ""), p.get("district_code", "")
        kind = r.get("level") or r["kind"]
        if (r.get("districtCode", district), r.get("communeCode", commune)) != (
            district,
            commune,
        ):
            raise ValueError(f"Assigned geography mismatch {k}")
        if not pid and kind != "embassy-desk":
            raise ValueError(f"Missing location {k}")
        staff, eq = staffing.get(k, {}), equipment.get(k, {})
        rows[k] = dict(
            site_id=k,
            name=r["name"],
            service=SERVICES.get(kind, kind),
            kind=kind,
            place_id=pid,
            place=p.get("name", ""),
            district_code=district,
            commune_code=commune,
            longitude=float(r["longitude"]) if pid else None,
            latitude=float(r["latitude"]) if pid else None,
            operator=r.get("operator", "MOH"),
            responsible_area=r.get("responsibleArea", ""),
            services=r.get("services", ""),
            access=r.get("access", example.get("access", "")),
            link=example.get("link", ""),
            opening_year=r.get("openingYear", ""),
            refers_to=r.get("refersTo", ""),
            assigned_residents=r.get("catchmentPopulation", ""),
            midwives=staff.get("midwives", ""),
            nurses=staff.get("nurses", ""),
            beds=eq.get("beds", ""),
            power=eq.get("power", ""),
            reliable_power=eq.get("reliablePower", ""),
            water=eq.get("water", ""),
            running_water=eq.get("runningWater", ""),
            connection=eq.get("connection", ""),
            registrar_id="",
            source="health/facilities.csv"
            if k in health
            else "country/registration-offices.csv"
            if k in offices
            else "country/services.csv",
        )
    validate_referrals({k: rows[k] for k in health})
    return rows, examples


def personnel(data, rows):
    result = []
    for r in read_csv(data / "country/registration-staff.csv"):
        k = r["siteId"]
        site = rows[k]
        if r["role"] == "Registrar":
            if site["registrar_id"] or site["service"] != "civilOffices":
                raise ValueError(f"Invalid registrar assignment at {k}")
            site["registrar_id"] = r["id"]
        result.append(
            dict(
                staff_id=r["id"],
                person_id=r["personId"],
                name=r["givenName"] + " " + r["familyName"],
                operator=r["officeCode"],
                role=r["role"],
                site_id=k,
                reports_to=r["reportsTo"],
                responsibility=r["responsibility"],
                source="country/registration-staff.csv",
            )
        )
    for r in read_csv(data / "health/staff.csv"):
        result.append(
            dict(
                staff_id=r["id"],
                person_id="",
                name=r["name"],
                operator="MOH",
                role=r["role"],
                site_id=r["facilityId"],
                reports_to=r["reportsTo"],
                responsibility=r["responsibility"],
                source="health/staff.csv",
            )
        )
    people = index(result, "staff_id")
    for r in result:
        if (r["site_id"] and r["site_id"] not in rows) or (
            r["reports_to"] and r["reports_to"] not in people
        ):
            raise ValueError(f"Unknown staff join {r['staff_id']}")
    if any(
        not r["registrar_id"] for r in rows.values() if r["service"] == "civilOffices"
    ):
        raise ValueError("Missing registrar")
    return result


def assignments(data, places, rows):
    result = []
    origins, destinations = Counter(), Counter()
    for r in read_csv(data / "health/catchments.csv"):
        pid, k, n = r["placeId"], r["facilityId"], int(r["residents"])
        if rows[k]["service"] not in ("healthCentres", "nursingStations") or n <= 0:
            raise ValueError(f"Invalid planning assignment to {k}")
        origins[pid] += n
        destinations[k] += n
        result.append(dict(place_id=pid, site_id=k, residents=n))
    if origins != {pid: int(p["residents"]) for pid, p in places.items()} or any(
        destinations[k] != int(r["assigned_residents"] or 0) for k, r in rows.items()
    ):
        raise ValueError("Catchments must balance by both origin and destination")
    return result


def geometries(db, query):
    records = list(db.execute(query))
    return dict(
        zip((r[0] for r in records), shapes(r[1] for r in records), strict=True)
    )


def locate(reference, rows, examples, i1):
    with closing(open_db(reference / "solmara.gpkg")) as db:
        communes = geometries(
            db, "SELECT admin_code,geom FROM adm3 ORDER BY admin_code"
        )
        stops = geometries(db, "SELECT id,geom FROM net_stops")
    with closing(open_db(reference / "addresses/addresses.gpkg")) as db:
        doors = list(
            db.execute("""
          SELECT d.site_id,d.place_id,d.id,d.label,d.building_id,d.source_id,b.source_id,d.geom
          FROM doors d JOIN structures b ON b.id=d.building_id
          WHERE d.site_id IS NOT NULL AND d.access_point <> 'shelter'""")
        )
    mapped = {}
    for row, point in zip(doors, shapes(d[-1] for d in doors), strict=True):
        k, pid, door, label, building, address, base, _ = row
        if k not in examples:
            continue
        prev = i1[k]
        if (
            k in mapped
            or (pid, door, label, building, address, base, k, "authored")
            != tuple(
                prev[f]
                for f in (
                    "place_id",
                    "door_id",
                    "label",
                    "host_building_id",
                    "address_id",
                    "building_id",
                    "stop_id",
                    "source",
                )
            )
            or (pid, prev["name"], prev["kind"])
            != (rows[k]["place_id"], rows[k]["name"], rows[k]["kind"])
        ):
            raise ValueError(f"G2 or I1 anchor mismatch {k}")
        lon, lat = WGS(point.x, point.y)
        if (
            math.dist((lon, lat), (float(prev["longitude"]), float(prev["latitude"])))
            > 1e-7
        ):
            raise ValueError(f"A4 location differs from I1 at {k}")
        mapped[k] = dict(
            door_id=door,
            label=label,
            host_building_id=building,
            address_id=address,
            building_id=base,
            door_lon=round(lon, 8),
            door_lat=round(lat, 8),
        )
    if mapped.keys() != examples.keys():
        raise ValueError("Unmapped authored example")
    for k, r in rows.items():
        stop = k if k in mapped else r["place_id"]
        r.update(
            stop_id=stop,
            position="entrance" if k in mapped else "centre" if stop else "unlocated",
            door_id="",
            label="",
            host_building_id="",
            address_id="",
            building_id="",
            door_lon=None,
            door_lat=None,
            stop_lon=None,
            stop_lat=None,
            offset_m=None,
            door_offset_m=None,
            in_commune=None,
            point_commune="",
        )
        if not stop:
            continue
        p = sh.Point(r["longitude"], r["latitude"])
        xy = UTM(p.x, p.y)
        target = stops[stop]
        r.update(
            stop_lon=target.x,
            stop_lat=target.y,
            offset_m=round(math.dist(xy, UTM(target.x, target.y)), 3),
            in_commune=int(communes[r["commune_code"]].covers(p)),
            point_commune="|".join(
                code for code, area in communes.items() if area.covers(p)
            ),
        )
        if k in mapped:
            r.update(mapped[k])
            r["door_offset_m"] = round(
                math.dist(xy, UTM(r["door_lon"], r["door_lat"])), 3
            )
            if r["offset_m"] > 0.1:
                raise ValueError(f"Official point differs from G2 service stop at {k}")


def crosswalk(data, sites, i1):
    """Displace district slots, matching the same place first. Only authored IDs persist."""
    groups = defaultdict(list)
    old = defaultdict(list)
    for k, r in sites.items():
        groups[r["district_code"], r["service"]].append(k)
    for k, r in sorted(i1.items()):
        if r["service"] in TOTALS:
            old[r["district_code"], r["service"]].append(k)
    expected = {
        (r["districtCode"], s): int(r[s])
        for r in read_csv(data / "country/districts.csv")
        for s in TOTALS
        if int(r[s])
    }
    if any({key: len(v) for key, v in m.items()} != expected for m in (old, groups)):
        raise ValueError("District capacity mismatch")
    result = []
    for key, keys in sorted(old.items()):
        left = list(groups[key])
        pairs = {}
        for i in keys:
            if i1[i]["source"] == "authored":
                left.remove(i)
                pairs[i] = i
        for i in keys:
            if i in pairs:
                continue
            matching = next(
                (k for k in left if sites[k]["place_id"] == i1[i]["place_id"]), None
            )
            if matching:
                left.remove(matching)
                pairs[i] = matching
        pairs.update(zip([i for i in keys if i not in pairs], left, strict=True))
        for i, k in sorted(pairs.items()):
            a, b = i1[i], sites[k]
            result.append(
                dict(
                    i1_site_id=i,
                    i1_place_id=a["place_id"],
                    i1_name=a["name"],
                    site_id=k,
                    place_id=b["place_id"],
                    name=b["name"],
                    district_code=key[0],
                    service=key[1],
                    relation="retained"
                    if i == k
                    else "same-place"
                    if a["place_id"] == b["place_id"]
                    else "different-place",
                    i1_connection=a["mobile"],
                    i1_power=a["power"],
                    i1_water=a["water"],
                    i1_scope=a["dependency_scope"],
                )
            )
    return result


def build(data, reference, infrastructure, out):
    check_source(
        reference,
        G2,
        [
            "solmara.gpkg",
            "addresses/addresses.gpkg",
            "current_places.csv",
            "walks/effective.csv.gz",
        ],
    )
    check_source(infrastructure, I1, ["sites.csv"])
    places = index(read_csv(reference / "current_places.csv"))
    i1 = index(read_csv(infrastructure / "sites.csv"), "site_id")
    rows, examples = directory(data, places)
    staff = personnel(data, rows)
    locate(reference, rows, examples, i1)
    assigned = assignments(data, places, rows)
    sites = {k: r for k, r in rows.items() if r["service"] in TOTALS}
    extra = [r for k, r in rows.items() if k not in sites]
    if Counter(r["service"] for r in sites.values()) != TOTALS or len(extra) != 10:
        raise ValueError("Permanent and supplementary sites differ from the registers")
    bridge = crosswalk(data, sites, i1)
    out.mkdir(parents=True)
    for name, records in (
        ("sites", sites.values()),
        ("supplementary", extra),
        ("assignments", assigned),
        ("staff", staff),
        ("i1_crosswalk", bridge),
    ):
        write_csv(out / (name + ".csv"), records)
    write_json(
        out / "sites.geojson",
        dict(
            type="FeatureCollection",
            features=[
                dict(
                    type="Feature",
                    geometry=dict(
                        type="Point", coordinates=[r["longitude"], r["latitude"]]
                    ),
                    properties=r,
                )
                for r in sites.values()
            ],
        ),
    )
    summary = dict(
        g2_manifest=G2,
        i1_manifest=I1,
        sites=len(sites),
        services=TOTALS,
        supplementary=len(extra),
        staff=len(staff),
        positions=Counter(r["position"] for r in sites.values()),
        i1_relations=Counter(r["relation"] for r in bridge),
        outside_commune=[k for k, r in sites.items() if not r["in_commune"]],
        max_offset_m=max(r["offset_m"] for r in sites.values()),
        access=access(reference, sites, places, out / "access"),
    )
    write_json(out / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("data", "reference", "infrastructure", "out"):
        parser.add_argument(arg, type=Path)
    print(build(**vars(parser.parse_args())))
