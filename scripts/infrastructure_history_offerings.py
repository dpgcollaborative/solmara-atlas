"""Service and operator lookup at the P2 opening date, independent of event dates."""

from collections import defaultdict

from infrastructure_history_model import DAY, read

HEALTH = {"hospitals", "healthCentres", "nursingStations"}


def checked_site(key, sites, directory):
    site = sites.get(key)
    source = directory.get(key)
    fields = ("site_id", "operator", "service", "services", "place_id", "district_code")
    if not site or not source or any(site[f] != source[f] for f in fields):
        raise ValueError(f"Site does not match P2 at {key}")
    return site


def build(root, sites, chosen):
    """Return one row per P2 offering, including both levels of a combined school."""
    operators = {}
    for row in read(root / "registers/country/institutions.csv"):
        code = row["code"]
        if code in operators or not code or not row["name"]:
            raise ValueError(f"Invalid or duplicate P2 institution {code}")
        operators[code] = row["name"]

    directory = {s["site_id"]: s for s in read(root / "directory/combined.csv")}
    selected = set(chosen)
    if len(selected) != len(chosen):
        raise ValueError("Duplicate case site")
    offerings = defaultdict(list)
    for row in read(root / "directory/offerings.csv"):
        if row["site_id"] in selected:
            offerings[row["site_id"]].append(row)

    result = []
    for key in sorted(selected):
        site = checked_site(key, sites, directory)
        operator = site["operator"]
        if operator not in operators:
            raise ValueError(f"Unknown operator {operator} at {key}")
        rows = sorted(offerings[key], key=lambda r: r["service"])
        if [r["service"] for r in rows] != sorted(site["service"].split("|")):
            raise ValueError(f"Offering mismatch at {key}")

        # A health site's example link can be blank even with a published referral.
        referral = site.get("refers_to", "") if site["service"] in HEALTH else ""
        office = site["link"] if site["service"] == "outreach" else ""
        target = referral or office
        if target != directory[key]["link"]:
            raise ValueError(f"Link mismatch at {key}")
        if target:
            allowed = HEALTH if referral else {"civilOffices"}
            destination = checked_site(target, sites, directory)
            if (
                destination["service"] not in allowed
                or destination["operator"] != operator
            ):
                raise ValueError(f"Invalid P2 destination {target} from {key}")

        for row in rows:
            if any(row[f] != site[f] for f in ("place_id", "district_code")):
                raise ValueError(f"Offering location mismatch at {key}")
            result.append(
                dict(
                    as_of=DAY,
                    site_id=key,
                    service=row["service"],
                    band=row["band"],
                    operator=operator,
                    operator_name=operators[operator],
                    place_id=row["place_id"],
                    district_code=row["district_code"],
                    site_services=site["services"],
                    referral_site_id=referral,
                    civil_office_site_id=office,
                )
            )
    return result
