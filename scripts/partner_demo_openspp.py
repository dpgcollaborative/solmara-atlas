"""Produce only the four files consumed by the Solmara OpenSPP wizard."""

from infrastructure_history_model import read
from infrastructure_history import tabulate

P2_FILES = (
    "registers/country/households.csv",
    "registers/country/people.csv",
    "population/places.csv",
    "registers/country/timeline.csv",
)
STOPS = {"E-008": "HC-001", "E-012": "HF-002", "E-013": "PS-002", "E-014": "SW-001"}


def build(data):
    families, people, places, events = (
        read(data / "reconciled" / name) for name in P2_FILES
    )
    residents = {p["id"] for p in people}
    groups = {h["id"] for h in families}
    locations = {h["settlementId"] for h in families}
    if (
        len(residents) != len(people)
        or len(groups) != len(families)
        or len(people) != 24
        or len(families) != 9
        or {p["householdId"] for p in people} != groups
    ):
        raise ValueError("Check the nine named households and their January members")
    used = sorted(
        (p for p in places if p["place_id"] in locations), key=lambda p: p["place_id"]
    )
    if len(used) != len(locations) or {p["place_id"] for p in used} != locations:
        raise ValueError("Missing or repeated household settlement")
    story = [e for e in events if e["id"] in STOPS]
    if [e["id"] for e in story] != list(STOPS) or any(
        (e["siteId"], e["personId"], e["phase"])
        != (STOPS[e["id"]], "P-001", "scenario")
        for e in story
    ):
        raise ValueError("Unexpected Marindi timeline or participant")

    def project(rows, fields):
        names = fields.split()
        return tabulate([{k: r[k] for k in names} for r in rows])

    return {
        "households.csv": project(families, "id settlementId"),
        "people.csv": project(
            people, "id householdId givenName familyName birthDate preferredLanguage"
        ),
        "solmara-gazetteer.csv": project(
            used,
            "place_id name commune_code commune_name district_code district_name province_code province_name",
        ),
        "timeline.csv": project(story, "id date phase personId siteId"),
    }
