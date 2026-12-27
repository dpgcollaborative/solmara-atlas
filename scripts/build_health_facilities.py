"""Place every hospital, health centre and nursing station in the district totals.

Writes the facilities, their catchments, staff and infrastructure to data/health. The
15 facilities already named in the atlas keep their ids and values. The
script adds the others, then gives every resident one first-contact facility.
Straight-line distances are used because small places have no mapped roads.
"""

import argparse
import csv
import json
import math
from collections import defaultdict
from itertools import pairwise
from pathlib import Path
from random import Random

DATA = Path(__file__).resolve().parents[1] / "data"
SEED = "solmara-health-2026.1"
FIELDS = (
    "id",
    "name",
    "level",
    "settlementId",
    "settlementName",
    "communeCode",
    "districtCode",
    "longitude",
    "latitude",
    "services",
    "openingYear",
    "refersTo",
    "catchmentPopulation",
)
HOSPITALS = ("referral-hospital", "district-hospital")
# One midwife for each 10,000 people is about 150 births a year in a facility.
PEOPLE_PER_MIDWIFE = 10000
BEDS_PER_1000 = 0.6
FEWEST_HOSPITAL_NURSES = 30  # Enough for every shift in a small hospital.
# The national hospital keeps beds for other districts. In the capital, adults go to
# the harbour hospital, and the mother and child hospital is smaller.
BEDS = {"HF-001": 160, "HF-213": 80, "HF-214": 40}
CONNECTED_ZONES = ("metropolitan", "industrial-port", "peri-urban", "market-town")
FAR_ZONES = ("remote-highland", "outer-island")
SIGNAL = {
    "reliable-4g": "fixed",
    "patchy-4g": "intermittent",
    "voice-only": "offline-radio",
    "none": "offline-radio",
}
URBAN = ("port-city", "market-town", "town")
# A new district hospital stands in the first place listed for its district.
NEW_HOSPITALS = {
    "XS-0201": [("Salvet Quay", "Salvet District Hospital")],
    "XS-0202": [("Varen", "Varen Hospital")],
    "XS-0301": [("Lydessa", "Lydessa District Hospital")],
    "XS-0302": [("Orivale", "Orivale District Hospital")],
    "XS-0401": [
        ("Eastmere", "Eastmere District Hospital"),
        ("Vellano", "Vellano Hospital"),
    ],
    "XS-0402": [
        ("Navaro", "Navaro Harbour Hospital"),
        ("Navaro", "Navaro Mother and Child Hospital"),
    ],
    "XS-0403": [("Vestrel", "Vestrel District Hospital")],
}
# Fictional neighbourhoods, used where a town has several health centres.
QUARTERS = (
    "Weavers Row",
    "Tamarind",
    "Mill Lane",
    "Lantern Street",
    "Orchard",
    "Potters",
    "Cistern Square",
    "Pepper Lane",
    "Ropewalk",
    "Quarry Road",
    "Banyan",
    "Schoolhouse",
    "Almond Walk",
    "Bellfield",
    "Coopers",
    "Fountain",
    "Cinnamon",
    "Long Wall",
    "Copper Gate",
    "Station Road",
)
# Nurses walk to the visiting clinic in Arnyr. The village has no permanent facility.
VISITED_ONLY = {"XS-040305"}
# Two districts have no hospital. COUNTRY.md sends Ketterin residents to Marindi
# and Brenholm residents to Mero Quay.
HOSPITAL_ELSEWHERE = {"XS-0101": "HF-002", "XS-0103": "HF-003"}
# Published services of the two health centres in sites.csv, as facility codes.
SITE_SERVICES = {
    "HC-001": ("antenatal,immunisation,outpatient", "HF-002"),
    "HC-002": ("antenatal,outpatient", "HF-002"),
}


def read(path):
    with (DATA / path).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source, strict=True))


def point(row):
    return float(row["longitude"]), float(row["latitude"])


def metres(a, b):
    dx = (b[0] - a[0]) * math.cos(math.radians(a[1]))
    return 111_200 * math.hypot(dx, b[1] - a[1])


def in_ring(here, ring):
    x, y = here
    inside = False
    for (x1, y1), (x2, y2) in pairwise(ring):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def contains(geometry, here):
    polygons = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        polygons = [polygons]
    return any(
        in_ring(here, outer) and not any(in_ring(here, hole) for hole in holes)
        for outer, *holes in polygons
    )


# Reproduce the published assignment before moving any illustrative symbols.
# Demand, referrals and institutional connectivity must not drift with a redraw.
PUBLIC = DATA / "source/services"


def shapes(name):
    grouped = defaultdict(list)
    source = json.loads((PUBLIC / name).read_text(encoding="utf-8"))
    for f in source["features"]:
        grouped[f["properties"]["settlementId"]].append(f)
    return grouped


def share(total, weights):
    """Split a whole number by weight. The largest remainders take the rest."""
    exact = [total * w / sum(weights) for w in weights]
    parts = [int(x) for x in exact]
    order = sorted(range(len(exact)), key=lambda i: parts[i] - exact[i])
    for i in order[: total - sum(parts)]:
        parts[i] += 1
    return parts


class Network:
    def __init__(self):
        self.places = {
            p["place_id"]: p for p in read("administrative/solmara-gazetteer.csv")
        }
        self.locations = {r["id"]: r for r in read("country/locations.csv")}
        self.facilities = []
        self.at = defaultdict(list)
        for r in read("context/facilities.csv"):
            if r["id"].startswith("HF-"):
                self.add(
                    r["name"],
                    r["level"],
                    r["settlementId"],
                    r["id"],
                    r["services"],
                    r["refersTo"],
                )
        for r in read("country/sites.csv"):
            if r["kind"] == "health-centre":
                services, refers = SITE_SERVICES[r["id"]]
                self.add(
                    r["name"], r["kind"], r["settlementId"], r["id"], services, refers
                )

    def add(self, name, level, place_id, key=None, services=None, refers=None):
        row = {
            "id": key,
            "name": name,
            "level": level,
            "settlementId": place_id,
            "services": services,
            "refersTo": refers,
        }
        self.facilities.append(row)
        self.at[place_id].append(row)
        return row

    def count(self, places, *levels):
        return sum(f["level"] in levels for p in places for f in self.at[p["place_id"]])

    def fill_district(self, target):
        code = target["districtCode"]
        places = [p for p in self.places.values() if p["district_code"] == code]
        by_name = {p["name"]: p for p in places}
        communes = defaultdict(list)
        for p in places:
            communes[p["commune_code"]].append(p)
        for c in communes.values():
            c.sort(key=lambda p: (-int(p["residents"]), p["place_id"]))

        for town, name in NEW_HOSPITALS.get(code, []):
            self.add(name, "district-hospital", by_name[town]["place_id"])

        # Centres go to the communes with the most residents per centre, and
        # inside a commune to the place with the most residents per centre.
        # Communes above 8,000 residents come first. The atlas already gives
        # Ridgegate, Nor and Pyr a nursing station as their main facility.
        eligible = {
            k: c
            for k, c in communes.items()
            if c[0]["zone"] != "remote-highland"
            and not self.count(c[:1], "nursing-station")
        }
        size = {k: sum(int(p["residents"]) for p in c) for k, c in communes.items()}
        while self.count(places, "health-centre") < int(target["healthCentres"]):
            commune = max(
                eligible,
                key=lambda k: (
                    size[k] > 8000 and not self.count(eligible[k], "health-centre"),
                    size[k] / (self.count(eligible[k], "health-centre") + 1),
                ),
            )
            place = max(
                eligible[commune],
                key=lambda p: (
                    int(p["residents"]) / (self.count([p], "health-centre") + 1)
                ),
            )
            self.add(None, "health-centre", place["place_id"])

        # Every commune gets a first-contact facility. The remaining stations
        # go where many people live far from the nearest one.
        first_contact = ("health-centre", "nursing-station")
        for key, commune in communes.items():
            if key not in VISITED_ONLY and not self.count(commune, *first_contact):
                self.add(None, "nursing-station", commune[0]["place_id"])
        while self.count(places, "nursing-station") < int(target["nursingStations"]):
            served = [p for p in places if self.count([p], *first_contact)]
            place = max(
                (
                    p
                    for p in places
                    if p not in served and p["commune_code"] not in VISITED_ONLY
                ),
                key=lambda p: (
                    int(p["residents"])
                    * min(8000, min(metres(point(p), point(q)) for q in served))
                ),
            )
            self.add(None, "nursing-station", place["place_id"])

    def name_new(self):
        for place_id, group in self.at.items():
            place = self.places[place_id]
            for level, label in (
                ("health-centre", "Health Centre"),
                ("nursing-station", "Nursing Station"),
            ):
                new = [f for f in group if f["level"] == level and not f["name"]]
                plain = f"{place['name']} {label}"
                # "Marindi Health Centre" would be confused with HC-001 next door.
                taken = {f["name"] for f in group if f["name"]}
                if any(f["level"] == level for f in group if f["name"]):
                    taken.add(plain)
                quarters = list(QUARTERS)
                Random(f"{SEED}/{place_id}/names").shuffle(quarters)
                for f in new:
                    f["name"] = (
                        plain
                        if plain not in taken
                        else f"{place['name']} {quarters.pop()} {label}"
                    )
                    taken.add(f["name"])

    def number_new(self):
        rank = {
            k: i for i, k in enumerate((*HOSPITALS, "health-centre", "nursing-station"))
        }
        new = [f for f in self.facilities if not f["id"]]
        new.sort(
            key=lambda f: (
                self.places[f["settlementId"]]["district_code"],
                rank[f["level"]],
                self.places[f["settlementId"]]["commune_code"],
                f["name"],
            )
        )
        for number, f in enumerate(new, 14):
            f["id"] = f"HF-{number:03}"
        self.facilities.sort(key=lambda f: f["id"])

    def locate(self):
        built, blocks = shapes("built-up.geojson"), shapes("blocks.geojson")
        taken = [point(r) for r in self.locations.values()]
        for f in self.facilities:
            place = self.places[f["settlementId"]]
            if f["id"] in self.locations:
                f["longitude"] = self.locations[f["id"]]["longitude"]
                f["latitude"] = self.locations[f["id"]]["latitude"]
                f["point"] = point(f)
                continue
            homes = [
                b["geometry"]
                for b in built[f["settlementId"]]
                if b["properties"]["kind"] == "residential"
            ]
            green = [
                b["geometry"]
                for b in blocks[f["settlementId"]]
                if b["properties"]["kind"] in ("park", "garden")
            ]
            corners = [
                c
                for g in homes
                for poly in (
                    g["coordinates"]
                    if g["type"] == "MultiPolygon"
                    else [g["coordinates"]]
                )
                for c in poly[0]
            ]
            west, east = min(c[0] for c in corners), max(c[0] for c in corners)
            south, north = min(c[1] for c in corners), max(c[1] for c in corners)
            rng = Random(f"{SEED}/{f['id']}")
            centre = point(place)
            limit = (
                5500
                if place["place_type"] == "port-city"
                else (2800 if place["place_type"] in URBAN else 750)
            )
            options = []
            for _ in range(20000):
                here = (
                    round(rng.uniform(west, east), 6),
                    round(rng.uniform(south, north), 6),
                )
                if (
                    any(contains(g, here) for g in homes)
                    and not any(contains(g, here) for g in green)
                    and metres(here, centre) < limit
                    and min(metres(here, t) for t in taken) > 40
                ):
                    options.append(here)
                if len(options) == 60:
                    break
            if place["place_type"] in URBAN:
                # Spread the facilities of a town across its neighbourhoods.
                peers = [g["point"] for g in self.at[f["settlementId"]] if "point" in g]
                best = max(
                    options,
                    key=lambda o: min(
                        [metres(o, p) for p in peers] or [-metres(o, centre)]
                    ),
                )
            else:
                best = min(options, key=lambda o: metres(o, centre))
            taken.append(best)
            f["point"] = best
            f["longitude"], f["latitude"] = (f"{v:.6f}" for v in best)

    def refer(self):
        hospitals = [f for f in self.facilities if f["level"] in HOSPITALS]
        centres = [f for f in self.facilities if f["level"] == "health-centre"]

        def district(f):
            return self.places[f["settlementId"]]["district_code"]

        def nearest(f, options):
            local = [o for o in options if district(o) == district(f)] or options
            return min(local, key=lambda o: (metres(f["point"], o["point"]), o["id"]))

        with_midwife = set()

        def hospital_for(f):
            elsewhere = HOSPITAL_ELSEWHERE.get(district(f))
            options = [h for h in hospitals if elsewhere in (None, h["id"])]
            return nearest(f, options)["id"]

        for f in self.facilities:
            if f["services"]:
                f["refersTo"] = f["refersTo"] or ""
                continue
            if f["level"] == "district-hospital":
                f["services"] = (
                    "birth-notification,death-notification,emergency,planned-delivery"
                )
                f["refersTo"] = "HF-001"
            elif f["level"] == "health-centre":
                f["refersTo"] = hospital_for(f)
                f["services"] = "antenatal,immunisation,outpatient"
                away = min(metres(f["point"], h["point"]) for h in hospitals)
                if away > 5000:
                    f["services"] += ",stabilisation"
                # Centres far from a hospital have a small delivery room.
                if away > 15000 and f["settlementId"] not in with_midwife:
                    with_midwife.add(f["settlementId"])
                    f["services"] = (
                        "antenatal,birth-notification,immunisation,outpatient,"
                        "planned-delivery,stabilisation"
                    )
            else:
                f["services"] = "antenatal,immunisation,stabilisation"
                zone = self.places[f["settlementId"]]["zone"]
                if zone == "outer-island":
                    # The ferry decides. Follow the island's published referral.
                    f["refersTo"] = next(
                        k["refersTo"]
                        for k in self.facilities
                        if k["id"] in self.locations
                        and self.places[k["settlementId"]]["zone"] == zone
                        and district(k) == district(f)
                    )
                elif zone == "remote-highland":
                    f["refersTo"] = hospital_for(f)
                else:
                    f["refersTo"] = nearest(f, centres)["id"]

    def date(self):
        spans = {
            "referral-hospital": (1958, 1966),
            "district-hospital": (1964, 1998),
            "health-centre": (1968, 2016),
            "nursing-station": (1974, 2022),
        }
        for f in self.facilities:
            f["openingYear"] = Random(f"{SEED}/{f['id']}/year").randint(
                *spans[f["level"]]
            )

    def catchments(self):
        """Give each resident one centre or station, in the home commune if it has one."""
        served = [f for f in self.facilities if f["level"] not in HOSPITALS]
        weight = {
            f["id"]: (3 if f["level"] == "health-centre" else 1)
            * Random(f"{SEED}/{f['id']}/share").uniform(0.85, 1.15)
            for f in served
        }
        rows = []
        load = defaultdict(int)
        # Places with their own facility come first, then the others by size.
        # A busy facility counts as further away than a quiet one.
        order = sorted(
            self.places.items(),
            key=lambda item: (
                not any(f["settlementId"] == item[0] for f in served),
                -int(item[1]["residents"]),
                item[0],
            ),
        )
        for place_id, p in order:
            local = [f for f in served if f["settlementId"] == place_id]
            if not local:
                area = (
                    "district_code"
                    if p["commune_code"] in VISITED_ONLY
                    else "commune_code"
                )
                near = [
                    f for f in served if self.places[f["settlementId"]][area] == p[area]
                ]
                local = [
                    min(
                        near,
                        key=lambda f: (
                            metres(point(p), f["point"])
                            * max(
                                1,
                                (load[f["id"]] + int(p["residents"]))
                                / (3000 * weight[f["id"]]),
                            ),
                            f["id"],
                        ),
                    )
                ]
            parts = share(int(p["residents"]), [weight[f["id"]] for f in local])
            for f, n in zip(local, parts, strict=True):
                load[f["id"]] += n
                if n:
                    rows.append(
                        {"placeId": place_id, "facilityId": f["id"], "residents": n}
                    )
        for f in self.facilities:
            f["catchmentPopulation"] = load[f["id"]]
        return sorted(rows, key=lambda r: (r["placeId"], r["facilityId"]))

    def served(self):
        """People sent to each hospital, and the commune of each delivery room."""
        by_id = {f["id"]: f for f in self.facilities}
        people = defaultdict(int)
        for f in self.facilities:
            key = f["id"]
            while by_id[key]["level"] not in HOSPITALS:
                key = by_id[key]["refersTo"]
            people[key] += f["catchmentPopulation"]
        for f in self.facilities:
            if f["level"] == "health-centre" and "planned-delivery" in f["services"]:
                commune = self.places[f["settlementId"]]["commune_code"]
                people[f["id"]] = sum(
                    int(p["residents"])
                    for p in self.places.values()
                    if p["commune_code"] == commune
                )
        return people

    def staffing(self):
        """Give each facility midwives and nurses that suit its size."""
        served = self.served()
        for f in self.facilities:
            rng = Random(f"{SEED}/{f['id']}/staff")
            people = f["catchmentPopulation"]
            if f["level"] == "referral-hospital":
                midwives, nurses = 42, 180
            elif f["level"] == "district-hospital":
                midwives = rng.randint(8, 14)
                nurses = max(
                    FEWEST_HOSPITAL_NURSES,
                    hospital_beds(f["id"], served) + rng.randint(-4, 6),
                )
            elif f["level"] == "health-centre":
                midwives, nurses = (
                    max(1, round(people / 6000)),
                    2 + round(people / 3000),
                )
            else:
                midwives, nurses = int(people > 2500), 1 + int(people > 3500)
            if f["id"] in served:  # One midwife cannot always be on call.
                enough = math.ceil(served[f["id"]] / PEOPLE_PER_MIDWIFE)
                midwives = max(2, midwives, enough)
            yield {"facilityId": f["id"], "midwives": midwives, "nurses": nurses}

    def infrastructure(self):
        """Beds, power, water and connection. Facilities on the map keep theirs."""
        known = {r["id"]: r for r in read("context/facilities.csv")}
        coverage = json.loads(
            (PUBLIC / "mobile-coverage.geojson").read_text(encoding="utf-8")
        )["features"]
        served = self.served()
        for f in self.facilities:
            rng = Random(f"{SEED}/{f['id']}/infrastructure")
            zone = self.places[f["settlementId"]]["zone"]
            hospital = f["level"] in HOSPITALS
            signal = next(
                (
                    c["properties"]["mobile"]
                    for c in coverage
                    if contains(c["geometry"], f["point"])
                ),
                None,
            )
            if hospital or zone in CONNECTED_ZONES:
                connection = "fixed"
            elif signal:
                connection = SIGNAL[signal]
            else:
                connection = "offline-radio" if zone in FAR_ZONES else "intermittent"
            urgent = "stabilisation" in f["services"] or f["id"] in served
            if hospital:
                power = "grid-backup"
            elif connection == "offline-radio":
                power = "solar-battery"
            elif f["level"] == "health-centre":
                power = "grid-backup" if urgent else "grid"
            elif connection == "fixed":
                power = "grid"
            else:
                power = "solar-battery" if rng.random() < 0.5 else "grid"
            if f["id"] in known:
                power = known[f["id"]]["power"]
                connection = known[f["id"]]["connection"]
            if hospital or zone in CONNECTED_ZONES:
                water = "piped"
            elif f["level"] == "health-centre":
                water = "piped" if rng.random() < 0.5 else "borehole"
            elif zone in FAR_ZONES:
                water = "rainwater" if rng.random() < 0.7 else "carried"
            else:
                water = rng.choices(("borehole", "rainwater", "carried"), (6, 3, 1))[0]
            if hospital:
                beds = hospital_beds(f["id"], served)
            else:
                beds = 2 * midwives_room(served[f["id"]]) if f["id"] in served else 0
            yield {
                "facilityId": f["id"],
                "beds": beds,
                "power": power,
                "reliablePower": "yes"
                if power != "grid" or zone in CONNECTED_ZONES
                else "no",
                "water": water,
                "runningWater": "yes" if water in ("piped", "borehole") else "no",
                "connection": connection,
            }

    def rows(self):
        for f in self.facilities:
            place = self.places[f["settlementId"]]
            f.update(
                settlementName=place["name"],
                communeCode=place["commune_code"],
                districtCode=place["district_code"],
            )
            yield {k: f[k] for k in FIELDS}


def hospital_beds(key, served):
    """Beds for the people sent to this hospital, in steps of five."""
    return BEDS.get(key) or 5 * math.ceil(served[key] * BEDS_PER_1000 / 1000 / 5)


def midwives_room(people):
    """Midwives on the staff of a small delivery room."""
    return max(2, math.ceil(people / PEOPLE_PER_MIDWIFE))


def write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as dest:
        writer = csv.DictWriter(dest, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def local_symbols(rows):
    """Use one point per ID. Never reassign a service during a redraw."""
    if [{k: str(v) for k, v in r.items()} for r in rows] != read(
        "source/services/facilities.csv"
    ):
        raise ValueError(
            "Published facility definitions changed. Reconcile the source before use."
        )
    edits = {r["id"]: r for r in read("source/services/placements.csv")}
    for row in rows:
        change = edits.pop(row["id"], None)
        if not change:
            continue
        if row["settlementId"] != change["settlementId"] or any(
            row[k] != change["original_" + k] for k in ("longitude", "latitude")
        ):
            raise ValueError("Placement does not match source " + row["id"])
        row.update(longitude=change["longitude"], latitude=change["latitude"])
    if edits:
        raise ValueError(f"Unknown facility points {sorted(edits)}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATA / "health")
    args = parser.parse_args()
    network = Network()
    for district in read("country/districts.csv"):
        network.fill_district(district)
    network.name_new()
    network.number_new()
    network.locate()
    network.refer()
    network.date()
    links = network.catchments()
    write(args.output / "facilities.csv", local_symbols(list(network.rows())))
    write(args.output / "catchments.csv", links)
    write(args.output / "staffing.csv", list(network.staffing()))
    write(args.output / "infrastructure.csv", list(network.infrastructure()))
