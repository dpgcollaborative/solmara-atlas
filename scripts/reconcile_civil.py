"""Fit settlement counts to the published civil tables, then replay the P1 visiting plans."""

from collections import Counter, defaultdict
import json
from pathlib import Path

from population_households import read_csv, write_csv, write_json
from population_profile import apportion, load
import population_registration as mobile
from population_registration import COUNTS

PUBLISHED = {
    "births": "estimatedBirths",
    "registered_by_one": "registeredWithinOneYear",
    "age0_4": "under5",
    "under5_registered": "under5Registered",
}
LEVELS = ("country", "province", "district", "commune")
MEASURES = {
    "registered_by_one": "births",
    "under5_registered": "age0_4",
    "adult_cardholders": "age18_plus",
}
ROLES = {
    "cr-office": "counter",
    "civil-registration-office": "counter",
    "outreach": "visiting",
    "civil-registration-outreach": "visiting",
    "headquarters": "headquarters",
    "provincial-office": "provincial-office",
    "embassy-desk": "embassy-desk",
}


def index(rows, key):
    result = {}
    for row in rows:
        code = row[key]
        if not code or code in result:
            raise ValueError(f"Missing or repeated {key} {code}")
        result[code] = row
    return result


def percent(part, whole):
    return f"{100 * part / whole:.1f}" if whole else ""


def gaps(total, population, weights):
    """Distribute missing cases without silently clipping a local shortfall."""
    result = apportion(total, [n * w for n, w in zip(population, weights, strict=True)])
    if any(x > n for x, n in zip(result, population, strict=True)):
        raise ValueError("Local gap exceeds its denominator")
    return result


def publication(country, population):
    areas = index(read_csv(population / "areas.csv"), "code")
    coverage = index(read_csv(country / "registration-coverage.csv"), "areaCode")
    current = index(
        (
            r
            for r in read_csv(country / "population-by-year.csv")
            if r["year"] == "2026"
        ),
        "areaCode",
    )
    children = Counter()
    for row in read_csv(country / "population-by-age.csv"):
        if row["ageBand"] == "0-4":
            children[row["areaCode"]] += int(row["residents"])
    if not (areas.keys() == coverage.keys() == current.keys() == children.keys()):
        raise ValueError("Civil and resident area lists differ")
    for key, c in coverage.items():
        a, y = areas[key], current[key]
        if int(a["age0_4"]) != int(c["under5"]) or children[key] != int(c["under5"]):
            raise ValueError(f"Wrong under-five denominator for {key}")
        if (
            LEVELS[int(c["admLevel"])] != a["level"]
            or a["residents"] != y["residents"]
            or c["estimatedBirths"] != y["estimatedBirths"]
            or c["withinOneYearPercent"]
            != percent(int(c["registeredWithinOneYear"]), int(c["estimatedBirths"]))
            or c["under5Percent"]
            != percent(int(c["under5Registered"]), int(c["under5"]))
        ):
            raise ValueError(f"Public controls disagree for {key}")
    return areas, coverage


def allocate(places, coverage, rates, controls):
    by_commune = defaultdict(list)
    for p in places:
        by_commune[p["commune_code"]].append(p)
    for code, group in by_commune.items():
        control = coverage[code]
        children = [p["age0_4"] for p in group]
        if sum(children) != int(control["under5"]):
            raise ValueError(f"Wrong settlement under-five denominators for {code}")
        zones = [rates[p["zone"]] for p in group]
        births = apportion(
            int(control["estimatedBirths"]),
            [
                p["residents"] * int(z["birthsPer1000"])
                for p, z in zip(group, zones, strict=True)
            ],
        )
        weights = [100 - int(z["registeredWithinOneYearPercent"]) for z in zones]
        missed = gaps(
            sum(births) - int(control["registeredWithinOneYear"]), births, weights
        )
        unknown = gaps(
            sum(children) - int(control["under5Registered"]), children, weights
        )
        for i, p in enumerate(group):
            p.update(
                births=births[i],
                registered_by_one=births[i] - missed[i],
                missed_by_one=missed[i],
                under5_registered=children[i] - unknown[i],
                under5_unregistered=unknown[i],
            )
    # The adult card stock is a P1 planning control. Only its distribution changes.
    scale, card = mobile._weights(
        [controls["zones"][p["zone"]] for p in places], "adult_id"
    )
    adults = [p["age18_plus"] for p in places]
    missing = gaps(
        sum(adults) - controls["derived"]["nationalIdHolders"],
        adults,
        [scale - x for x in card],
    )
    for p, n in zip(places, missing, strict=True):
        p.update(adult_cardholders=p["age18_plus"] - n, adults_without_card=n)


def comparison(places, areas, coverage, parent):
    """Build both sides from the respective settlement counts using the same geography."""
    old = index(read_csv(parent / "registration/places.csv"), "place_id")
    if old.keys() != {p["place_id"] for p in places}:
        raise ValueError("P1 and P2 settlement sets differ")
    totals, former = defaultdict(Counter), defaultdict(Counter)
    audit = []

    def compare(level, key, name, before, after):
        for measure, denom in MEASURES.items():
            x, d = before[measure], before[denom]
            y, e = after[measure], after[denom]
            if not (0 <= x <= d and 0 <= y <= e):
                raise ValueError(f"Invalid {measure} coverage for {key}")
            audit.append(
                dict(
                    level=level,
                    code=key,
                    name=name,
                    measure=measure,
                    denominator=denom,
                    p1_numerator=x,
                    p1_denominator=d,
                    p1_percent=percent(x, d),
                    p2_numerator=y,
                    p2_denominator=e,
                    p2_percent=percent(y, e),
                    excess_over_p1_denominator=max(0, y - d),
                )
            )

    for p in places:
        key = p["place_id"]
        before = {field: int(old[key][field]) for field in COUNTS}
        compare("settlement", key, p["name"], before, p)
        for code in ("XS", p["province_code"], p["district_code"], p["commune_code"]):
            totals[code].update({k: p[k] for k in COUNTS})
            former[code].update(before)
    if totals.keys() != areas.keys():
        raise ValueError("Unexpected settlement geography")
    rows = []
    for code, area in areas.items():
        now = totals[code]
        if any(
            now[k] != int(coverage[code][field]) for k, field in PUBLISHED.items()
        ) or any(now[k] != int(area[k]) for k in ("residents", "age0_4", "age18_plus")):
            raise ValueError(f"Settlement counts do not reconcile at {code}")
        compare(area["level"], code, area["name"], former[code], now)
        rows.append(
            dict(
                level=area["level"],
                code=code,
                name=area["name"],
                parent=area["parent"],
                **now,
                within_one_year_percent=coverage[code]["withinOneYearPercent"],
                under5_percent=coverage[code]["under5Percent"],
            )
        )
    return rows, audit


def roster(country, places, districts):
    services = index(read_csv(country / "services.csv"), "id")
    people = index(read_csv(country / "people.csv"), "id")
    staff = index(read_csv(country / "registration-staff.csv"), "id")
    sites = index(
        [s for s in services.values() if s["operator"] == "CRPD"]
        + list(read_csv(country / "registration-offices.csv")),
        "id",
    )
    by_place = index(places, "place_id")
    employees = Counter()
    registrars = Counter()
    for person in staff.values():
        site = person["siteId"]
        location = sites.get(site) or services[site]
        if person["officeCode"] != location["operator"] or (
            person["reportsTo"] and person["reportsTo"] not in staff
        ):
            raise ValueError(f"Unknown staff or workplace link for {person['id']}")
        if person["personId"]:
            named = people[person["personId"]]
            if any(
                person[k] != named[k] for k in ("givenName", "familyName", "siteId")
            ):
                raise ValueError(f"Wrong named staff link for {person['id']}")
        if person["role"] == "Registrar":
            registrars[site] += 1
        employees[site] += 1

    offices = []
    for key, site in sites.items():
        role = ROLES[site["kind"]]
        if registrars[key] != int(role == "counter"):
            raise ValueError(
                f"Registrar assignment disagrees with public counter at {key}"
            )
        place = site["settlementId"]
        home = {} if role == "embassy-desk" else by_place[place]
        district = home.get("district_code", "")
        commune = home.get("commune_code", "")
        if (
            site.get("districtCode", district) != district
            or site.get("communeCode", commune) != commune
        ):
            raise ValueError(f"Misplaced registration office {key}")
        offices.append(
            dict(
                site_id=key,
                name=site["name"],
                role=role,
                kind=site["kind"],
                place_id=place,
                commune_code=commune,
                district_code=district,
                staff=employees[key],
                registrars=registrars[key],
                g2_site=int(key in services),
            )
        )
    for code, d in districts.items():
        counters = [
            s for s in offices if s["district_code"] == code and s["role"] == "counter"
        ]
        if (
            len(counters) != d["civil_offices"]
            or sum(s["g2_site"] for s in counters) != d["mapped_civil_offices"]
        ):
            raise ValueError(f"Counter inventory disagrees with G2 at {code}")
        d["g2_civil_offices"] = d["mapped_civil_offices"]
        d["mapped_civil_offices"] = len(counters)
        d["visiting_sites"] = sum(
            s["district_code"] == code and s["role"] == "visiting" for s in offices
        )
    return offices, list(staff.values())


def build(country: Path, reference: Path, parent: Path, population: Path) -> dict:
    """Only create registration/ in a fresh P2 stage. Leave G2, P1 and public files alone."""
    folder = population / "registration"
    if folder.exists():
        raise FileExistsError(folder)
    areas, coverage = publication(country, population)
    controls = load(parent / "controls.json")
    places, districts, ferries = mobile._read(
        reference, population, controls["derived"]
    )
    geography = index(read_csv(population / "places.csv"), "place_id")
    for p in places:
        source = geography[p["place_id"]]
        p.update(
            commune_code=source["commune_code"], province_code=source["province_code"]
        )
    allocate(
        places, coverage, index(read_csv(country / "zone-rates.csv"), "zone"), controls
    )
    rows, audit = comparison(places, areas, coverage, parent)
    offices, staff = roster(country, places, districts)
    for row in rows:
        if row["level"] == "district":
            districts[row["code"]].update({k: row[k] for k in COUNTS})
    policies, queue, scenarios = mobile._outreach(places, districts, ferries)
    routes = {}
    for scenario, ferry in mobile.FERRIES.items():
        lost = [p for p in places if ferries.get(p["place_id"]) == ferry]
        routes[ferry] = dict(
            scenario=scenario,
            places=len(lost),
            **mobile._sum(lost, ("residents", "births", "missed_by_one")),
        )
    old = json.loads((parent / "registration/summary.json").read_text(encoding="utf-8"))
    summary = dict(
        edition="2026.8-P2",
        parent="2026.8-P1",
        geography="2026.8-G2",
        as_of=controls["as_of"],
        **mobile._sum(
            districts.values(),
            [k for k in next(iter(districts.values())) if k != "district_code"],
        ),
        scenarios=scenarios,
        ferries=routes,
        assumptions=old["assumptions"],
        staff=len(staff),
        health_staff=sum(r["officeCode"] == "MOH" for r in staff),
        timing="Annual births followed to age one. Resident children and adult cardholders counted on 1 January 2026.",
        scope="Published area controls. Estimated settlement shares. G2 ferry circuits and additional visiting appointments from P1. No individual status or office caseload.",
    )
    folder.mkdir()
    for name, table in (
        ("places", places),
        ("areas", rows),
        ("districts", list(districts.values())),
        ("denominators", audit),
        ("offices", offices),
        ("staff", staff),
        ("policies", policies),
        ("queue", queue),
    ):
        write_csv(folder / f"{name}.csv", table)
    write_json(folder / "summary.json", summary)
    return summary
