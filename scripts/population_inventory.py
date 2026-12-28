"""Reconcile planned service offerings with G2 examples and story workplaces."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import sqlite3

import population_households as ph
from reference_release import digest, read


# Mirror national_services.reconcile without requiring GIS libraries. The sealed
# counts below must match separately for every district and every service.
KINDS = {
    "primarySchools": {"primary-school", "combined-school"},
    "secondarySchools": {"secondary-school", "combined-school"},
    "hospitals": {"referral-hospital", "district-hospital"},
    "healthCentres": {"health-centre"},
    "nursingStations": {"nursing-station"},
    "idCentres": {"id-centre"},
    "bankBranches": {"bank-branch"},
    "atms": {"atm"},
    "moneyAgents": {"agent-shop"},
    "civilOffices": {"civil-registration-office", "cr-office"},
    "welfareOffices": {"welfare-office"},
}
OUTREACH = {
    "civil-registration-outreach",
    "outreach",
    "health-outreach",
    "id-outreach",
    "welfare-outreach",
}
OTHER = {
    "collection-point",
    "emergency-store",
    "ferry-terminal",
    "market",
    "packing-house",
    "permit-office",
    "post-office",
    "technical-college",
    "university",
}


def classify(kind):
    keys = [k for k, kinds in KINDS.items() if kind in kinds]
    if keys:
        return "counted", "|".join(keys)
    if kind in OUTREACH:
        return "outreach", ""
    if kind in OTHER:
        return "other", ""
    raise ValueError(f"Review service classification for {kind}")


def staff_examples(db):
    """Keep staff at their story workplaces even when there is no map marker."""
    workplaces = {
        r["id"]: r
        for r in db.execute("""
            SELECT p.id,p.address_id,p.site_id FROM premises_links p
            JOIN addresses a ON a.id=p.address_id AND a.site_id IS p.site_id
                            AND a.place_id=p.place_id
        """)
    }
    offices = {r[0] for r in db.execute("SELECT id FROM institutions")}
    examples = []
    seen = set()
    for r in ph.read_csv(ph.COUNTRY / "staff.csv"):
        key, workplace = r["id"], r["workplaceId"]
        if (
            not key
            or key in seen
            or workplace not in workplaces
            or r["officeCode"] not in offices
        ):
            raise ValueError(f"Invalid story staff or workplace link for {key}")
        seen.add(key)
        p = workplaces[workplace]
        examples.append(
            dict(
                staff_id=key,
                workplace_id=workplace,
                address_id=p["address_id"],
                site_id=p["site_id"],
                role=r["role"],
                office_code=r["officeCode"],
            )
        )
    if not examples:
        raise ValueError("Missing story staff examples")
    return sorted(examples, key=lambda x: x["staff_id"])


def directory(db, staff):
    by_site = defaultdict(list)
    for example in staff:
        if example["site_id"]:
            by_site[example["site_id"]].append(example["staff_id"])
    # An ATM can share the market's building. A shelter door at a school
    # contributes an entrance but never a second school.
    rows = db.execute("""
        SELECT s.id site_id, s.settlementId place_id, s.place, s.districtCode district_code,
               s.name, s.kind, s.category, s.operator, s.services, s.access, s.link,
               a.id address_id, a.building_id, a.access_point, h.id shelter_address_id,
               f.basis, f.power, f.connection, f.water, f.on_grid_loss, r.paired_outdoor
        FROM services s
        JOIN addresses a ON a.site_id=s.id AND a.place_id=s.settlementId
                        AND a.access_point IN ('main','atm')
        LEFT JOIN addresses h ON h.site_id=s.id AND h.building_id=a.building_id
                             AND h.access_point='shelter'
        JOIN facility_supply f ON f.id=s.id AND f.place_id=s.settlementId
        JOIN service_readiness r ON r.id=s.id AND r.place_id=s.settlementId
        ORDER BY s.id
    """)
    sites = []
    for row in rows:
        scope, keys = classify(row["kind"])
        sites.append(
            dict(
                row,
                scope=scope,
                supply_keys=keys,
                staff_ids="|".join(by_site[row["site_id"]]),
            )
        )
    ids = {s["site_id"] for s in sites}
    if len(ids) != len(sites) or ids != {
        r[0] for r in db.execute("SELECT id FROM services")
    }:
        raise ValueError("Incomplete or duplicated service site join")
    return sites


def reconcile(db, sites):
    index = defaultdict(list)
    for site in sites:
        if site["scope"] == "counted":
            for key in site["supply_keys"].split("|"):
                index[site["district_code"], key].append(site["site_id"])
    rows = []
    for r in db.execute("""
        SELECT d.district_code, a.adm2_name district, d.service,
               d.planned, d.authored, d.unplaced
        FROM district_supply d JOIN adm2 a ON d.district_code=a.adm2_pcode
        ORDER BY d.district_code, d.service
    """):
        code, key = r["district_code"], r["service"]
        examples = index.pop((code, key), [])
        if (
            len(examples) != r["authored"]
            or r["unplaced"] < 0
            or r["planned"] != r["unplaced"] + r["authored"]
        ):
            raise ValueError(f"Inconsistent district supply for {code}/{key}")
        rows.append(dict(r, site_ids="|".join(examples)))
    expected = {
        (c, k) for (c,) in db.execute("SELECT adm2_pcode FROM adm2") for k in KINDS
    }
    if (
        index
        or len(rows) != len(expected)
        or {(r["district_code"], r["service"]) for r in rows} != expected
    ):
        raise ValueError("Incomplete district supply crosswalk")
    return rows


def totals(rows):
    return {
        key: sum(r[key] for r in rows) for key in ("planned", "authored", "unplaced")
    }


def build(reference: Path, out: Path):
    folder = out / "inventory"
    if (
        folder.exists()
        or out.resolve().is_relative_to(reference.resolve())
        or out.resolve().is_relative_to(ph.ROOT / "data")
    ):
        raise FileExistsError(
            "Use a fresh inventory folder outside the reference and data"
        )
    manifest = reference / "SHA256SUMS"
    if digest(manifest) != ph.G2:
        raise ValueError("Expected the sealed G2 reference")
    hashes = manifest.read_text(encoding="utf-8").splitlines()
    for name in ("reference.json", "solmara.gpkg"):
        if f"{digest(reference / name)}  {name}" not in hashes:
            raise ValueError(f"Different G2 input {name}")
    release = read(reference / "reference.json")
    with closing(ph.open_db(reference / "solmara.gpkg")) as db:
        db.row_factory = sqlite3.Row
        staff = staff_examples(db)
        sites = directory(db, staff)
        rows = reconcile(db, sites)

    services = {}
    for key in KINDS:
        group = [r for r in rows if r["service"] == key]
        services[key] = dict(
            **totals(group),
            districts_with_gap=sum(r["unplaced"] > 0 for r in group),
            districts_without_example=sum(
                r["planned"] > 0 and not r["authored"] for r in group
            ),
        )
    scopes = Counter(s["scope"] for s in sites)
    basis = Counter(s["basis"] for s in sites)
    summary = dict(
        edition=release["edition"],
        as_of=release["as_of"],
        manifest_sha256=ph.G2,
        staff_sha256=digest(ph.COUNTRY / "staff.csv"),
        **totals(rows),
        services=services,
        cells_with_gap=sum(s["districts_with_gap"] for s in services.values()),
        cells_without_example=sum(
            s["districts_without_example"] for s in services.values()
        ),
        mapped_sites=len(sites),
        counted_sites=scopes["counted"],
        outreach_sites=scopes["outreach"],
        other_sites=scopes["other"],
        entrances=len(sites) + sum(bool(s["shelter_address_id"]) for s in sites),
        buildings=len({s["building_id"] for s in sites}),
        facility_profiles=basis["facility"],
        place_profiles=basis["place scenario"],
        staff_examples=len(staff),
        staff_linked_to_sites=sum(bool(s["site_id"]) for s in staff),
    )
    folder.mkdir()
    ph.write_csv(folder / "district_supply.csv", rows)
    ph.write_csv(folder / "sites.csv", sites)
    ph.write_csv(folder / "staff.csv", staff)
    ph.write_json(folder / "summary.json", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path, help="Existing staging directory outside data")
    stage = cli.parse_args().out
    result = build(ph.selected(), stage)
    print(result["mapped_sites"], "mapped sites in", stage / "inventory")
