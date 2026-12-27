"""Build the Solmara OpenCRVS countryconfig seeds and separate tabletop exercises."""

import csv
import io
import json
from pathlib import Path


ANNUAL = "registers/country/population-by-year.csv"
P2_FILES = (
    "population/area_services.csv",
    "directory/sites.csv",
    "population/registration/offices.csv",
    "population/registration/staff.csv",
    "registers/country/timeline.csv",
    "registers/health/timeline.csv",
    "registers/country/facts.csv",
    ANNUAL,
)


def csv_bytes(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def administration(areas, country_code):
    rows = []
    for commune in areas.values():
        if commune["level"] != "commune":
            continue
        row = {}
        area = commune
        for n, level in enumerate(("commune", "district", "province", "country")):
            if area["level"] != level:
                raise ValueError(
                    f"{commune['code']} has no {level} in its parent chain"
                )
            prefix = f"admin{3 - n}"
            row[prefix + "Name_en"] = row[prefix + "Name_alias"] = area["name"]
            row[prefix + "Pcode"] = country_code if level == "country" else area["code"]
            if level != "country":
                area = areas[area["parent"]]
        rows.append(row)
    return rows


def statistics(areas, annual):
    """Use published rates, keeping just the opening year and seeded levels."""
    rows = []
    seen = set()
    for row in annual:
        if row["year"] != "2026":
            continue
        code = row["areaCode"]
        area = areas[code]
        if (
            code in seen
            or any(area[k] != row[k] for k in ("male", "female", "residents"))
            or area["births"] != row["estimatedBirths"]
            or float(row["birthsPer1000"])
            != round(1000 * int(area["births"]) / int(area["residents"]), 2)
        ):
            raise ValueError(f"Inconsistent 2026 statistics for {code}")
        seen.add(code)
        if area["level"] != "country":
            rows.append(
                dict(
                    adminPcode=code,
                    name=area["name"],
                    male_population_2026=area["male"],
                    female_population_2026=area["female"],
                    population_2026=area["residents"],
                    crude_birth_rate_2026=row["birthsPer1000"],
                )
            )
    if seen != areas.keys():
        raise ValueError("Missing 2026 area statistics")
    return rows


def check_registrar(person, office):
    if person["role"] != "Registrar" or person["siteId"] != office:
        raise ValueError(f"{person['id']} is not a registrar at {office}")


def locations(areas, sites, offices, staff):
    seeds, links = [], []
    counters = {key for key, office in offices.items() if office["role"] == "counter"}
    if counters != {
        key for key, site in sites.items() if site["service"] == "civilOffices"
    }:
        raise ValueError("Civil site list must match the permanent counter roster")
    for key, site in sites.items():
        commune = site["commune_code"]
        if areas[commune]["level"] != "commune":
            raise ValueError(f"Expected a commune for {key}")
        if key in counters:
            check_registrar(staff[site["registrar_id"]], key)
        seeds.append(
            dict(
                id=key,
                name=site["name"],
                partOf=f"Location/{commune}",
                locationType="CRVS_OFFICE" if key in counters else "HEALTH_FACILITY",
            )
        )
        links.append(
            dict(
                site_id=key,
                name=site["name"],
                place_id=site["place_id"],
                commune_code=commune,
                role="counter" if key in counters else "health",
                seed_id=key,
                reporting_office="",
                position=site["position"],
                stop_id=site["stop_id"],
                door_id=site["door_id"],
            )
        )
    for key, office in offices.items():
        if office["role"] != "visiting":
            continue
        (worker,) = [r for r in staff.values() if r["siteId"] == key]
        registrar = staff[worker["reportsTo"]]
        base = registrar["siteId"]
        if (
            worker["role"] != "Community registration worker"
            or base not in counters
            or sites[base]["registrar_id"] != registrar["id"]
            or key in sites
        ):
            raise ValueError(f"Check visiting worker and reporting office for {key}")
        links.append(
            dict(
                site_id=key,
                name=office["name"],
                place_id=office["place_id"],
                commune_code=office["commune_code"],
                role="visiting",
                seed_id="",
                reporting_office=base,
                position="",
                stop_id="",
                door_id="",
            )
        )
    return seeds, links


def marindi(country, health, sites):
    notice, record, registration = country["E-012"], health["E-159"], country["E-013"]
    if (
        any(record[k] != notice[k] for k in ("personId", "date", "siteId"))
        or notice["personId"] != registration["personId"]
        or registration["date"] <= notice["date"]
    ):
        raise ValueError("Expected one hospital birth followed by civil registration")
    office = registration["siteId"]
    return {
        "case_ref": "NELA-01",
        "birth_ref": "BIRTH-01",
        "mother_id": notice["personId"],
        "birth": dict(
            date=notice["date"],
            place="HEALTH_FACILITY",
            site_id=notice["siteId"],
            source_ids=[notice["id"], record["id"]],
            child="Nela Corgan",
            person_id=None,
            sex=None,
        ),
        "notification": dict(sent=notice["date"], received=None),
        "registration": dict(
            date=registration["date"],
            source_id=registration["id"],
            office=office,
            registrar=sites[office]["registrar_id"],
            number=None,
        ),
    }


def pyr(staff, offices):
    worker = staff["STF-55"]
    visitor, registrar = worker["siteId"], worker["reportsTo"]
    actor = worker["id"]

    # Scripted checkpoints for one hypothetical declaration. No system calls.
    def step(action, actor, result, version=1, **detail):
        return dict(
            action=action,
            actor=actor,
            result=result,
            version=version,
            declarations=int(action != "draft_offline"),
            registered=False,
            **detail,
        )

    return {
        "case_ref": "PYR-01",
        "fictional": True,
        "place": "PRIVATE_HOME",
        "commune_code": offices[visitor]["commune_code"],
        "visiting_site": visitor,
        "worker": actor,
        "registrar": registrar,
        "office": staff[registrar]["siteId"],
        "steps": [
            step("draft_offline", actor, "Save one local draft at the visit."),
            step(
                "submit",
                actor,
                "Assume one declaration arrives after reconnecting. The reply is lost.",
                operation="PYR-01-A",
            ),
            step(
                "retry",
                actor,
                "Match the existing declaration. Confirm once.",
                operation="PYR-01-A",
            ),
            step("check_role", actor, "record.register denied"),
            step(
                "edit",
                actor,
                "The informant corrects the spelling. Retain the first version.",
                2,
                operation="PYR-01-B",
                field="child.name",
                before="Liora",
                after="Leora",
            ),
            step(
                "retry_edit",
                actor,
                "Confirm version 2 without another edit.",
                2,
                operation="PYR-01-B",
            ),
            step(
                "review",
                registrar,
                "Check the declaration, both versions and jurisdiction. Stop before a decision.",
                2,
            ),
        ],
    }


def build(data: Path) -> dict[str, bytes]:
    def indexed(filename, key):
        with (data / "reconciled" / filename).open(
            encoding="utf-8", newline=""
        ) as stream:
            return {r[key]: r for r in csv.DictReader(stream)}

    areas, sites, offices, staff, country, health, facts = [
        indexed(path, key)
        for path, key in zip(
            P2_FILES[:-1],
            ("code", "site_id", "site_id", "id", "id", "id", "id"),
            strict=True,
        )
    ]
    with (data / "reconciled" / ANNUAL).open(encoding="utf-8", newline="") as stream:
        stats = statistics(areas, csv.DictReader(stream))
    seeds, links = locations(areas, sites, offices, staff)
    exercises = {
        "purpose": "Tabletop rehearsal only. Do not import as event data.",
        "marindi": marindi(country, health, sites),
        "pyr": pyr(staff, offices),
    }
    return {
        "administrative-areas.csv": csv_bytes(
            administration(areas, facts["alpha3"]["value"])
        ),
        "locations.csv": csv_bytes(seeds),
        "statistics.csv": csv_bytes(stats),
        "check-locations.py": Path(__file__)
        .with_name("partner_demo_locations.py")
        .read_bytes(),
        "crosswalk.csv": csv_bytes(links),
        "rehearsals.json": (
            json.dumps(exercises, ensure_ascii=False, indent=2) + "\n"
        ).encode(),
        "README.md": Path(__file__).with_suffix(".md").read_bytes(),
    }
