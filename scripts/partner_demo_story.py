"""Dated rehearsal views. No product credentials, live requests or native identifiers."""

from datetime import date

# Each source's person field names the mother, even at the child's clinical visit.
EXPECTED = {
    "E-008": ("2026-02-03", "HC-001"),
    "E-012": ("2026-03-12", "HF-002"),
    "E-159": ("2026-03-12", "HF-002"),
    "E-013": ("2026-03-17", "PS-002"),
    "E-014": ("2026-03-24", "SW-001"),
    "E-165": ("2026-04-23", "HC-001"),
}


def checkpoints(rows):
    selected = [r for r in rows if r["id"] in EXPECTED]
    facts = {r["id"]: r for r in selected}
    if len(selected) != len(EXPECTED) or set(facts) != set(EXPECTED):
        raise ValueError("Check the six unique Marindi source events")
    for key, (day, site) in EXPECTED.items():
        r = facts[key]
        if (r["date"], r["siteId"], r["phase"], r["personId"]) != (
            day,
            site,
            "scenario",
            "P-001",
        ):
            raise ValueError(f"Check date, place and participant of {key}")

    def clinical(label, subject, *keys):
        r = facts[keys[0]]
        return dict(
            date=r["date"],
            site=r["siteId"],
            action=label,
            subject=subject,
            sources=list(keys),
        )

    contacts = [
        clinical("Antenatal visit", "P-001", "E-008"),
        dict(
            clinical("Delivery and birth notification", "P-001", "E-012", "E-159"),
            occurrence="BIRTH-01",
            newborn="NELA-01",
        ),
        clinical("Six-week vaccination visit", "NELA-01", "E-165"),
    ]
    stages = []
    dates = sorted({"2026-01-01", "2026-03-16"} | {r["date"] for r in selected})
    for day in dates:
        birth = day >= facts["E-012"]["date"]
        civil = day >= facts["E-013"]["date"]
        intake = day >= facts["E-014"]["date"]
        health = dict(
            events=[e for e in contacts if e["date"] <= day], births=int(birth)
        )
        crvs = dict(
            notification="sent" if birth else None,
            receipt=None,
            registered=facts["E-013"]["date"] if civil else None,
            registration_number=None,
        )
        if birth:
            crvs.update(
                exercise_child="NELA-01",
                occurrence="BIRTH-01",
                site=facts["E-012"]["siteId"],
            )
        if civil:
            crvs.update(office=facts["E-013"]["siteId"], source="E-013")
        spp = dict(
            groups=9,
            people=24 + int(intake),
            group="HH-0000001",
            members=4 + int(intake),
            drafts=int(intake),
            awards=0,
            entitlements=0,
            payments=0,
        )
        if intake:
            spp.update(
                exercise_child="NELA-01",
                site=facts["E-014"]["siteId"],
                source="E-014",
                start=facts["E-014"]["date"],
                programme="Child Support Grant",
                decision="pending",
            )
        stages.append(dict(date=day, dhis2=health, opencrvs=crvs, openspp=spp))
    return stages


def answers():
    """Minimal fictional responses, for an authorised match on the selected date only."""
    on = date.fromisoformat(EXPECTED["E-014"][0])

    def checked(born, registered):
        # The paired test uses a separate synthetic child on the exact age boundary.
        return dict(
            status="matched",
            provider="CRPD",
            as_of=on.isoformat(),
            registered=registered <= on,
            under_five=born > on.replace(year=on.year - 5),
        )

    return {
        "matched": checked(
            date.fromisoformat(EXPECTED["E-012"][0]),
            date.fromisoformat(EXPECTED["E-013"][0]),
        ),
        "unavailable": {"status": "unavailable"},
        "unmatched": {"status": "unmatched"},
        "refused": {"status": "refused"},
        "fifth_birthday": checked(date(2021, 3, 24), date(2021, 4, 1)),
    }
