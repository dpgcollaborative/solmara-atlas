"""Optional, staged DHIS2 Tracker illustration using the aggregate site UIDs."""

from pathlib import Path

from infrastructure_history_model import read
from partner_demo_dhis2 import encode, obj, table, uid

P2_FILES = ("registers/country/timeline.csv", "registers/health/timeline.csv")
PROGRAM = "XS_CARE"
TYPE = "XS_PARTICIPANT"
FIELD = "XS_ENCOUNTER"
STAGES = {
    "ANTENATAL": "Antenatal visit",
    "BIRTH": "Delivery",
    "VISIT": "Six-week vaccination visit",
}


def metadata():
    participant = obj(TYPE, "Solmara demo participant")
    element = dict(
        obj(FIELD, "Solmara exercise reference"),
        domainType="TRACKER",
        valueType="TEXT",
        aggregationType="NONE",
    )
    program = dict(
        obj(PROGRAM, "Solmara maternal and child care"),
        programType="WITH_REGISTRATION",
        trackedEntityType={"id": uid(TYPE)},
        accessLevel="CLOSED",
        onlyEnrollOnce=True,
        organisationUnits=[{"id": uid(site)} for site in ("HC-001", "HF-002")],
    )
    stages = [
        dict(
            obj("XS_" + code, "Solmara " + name),
            program={"id": uid(PROGRAM)},
            sortOrder=order,
            repeatable=False,
            autoGenerateEvent=False,
            minDaysFromStart=0,
            programStageDataElements=[
                {"dataElement": {"id": uid(FIELD)}, "sortOrder": 1}
            ],
        )
        for order, (code, name) in enumerate(STAGES.items(), 1)
    ]
    program["programStages"] = [{"id": s["id"]} for s in stages]
    return dict(
        trackedEntityTypes=[participant],
        dataElements=[element],
        programs=[program],
        programStages=stages,
    )


def check_source(rows, key, day, site):
    matches = [
        (r["date"], r["siteId"], r["personId"], r["phase"])
        for r in rows
        if r["id"] == key
    ]
    if matches != [(day, site, "P-001", "scenario")]:
        raise ValueError(f"Check the unique Marindi timeline entry for {key}")


def build(data: Path) -> dict[str, bytes]:
    country, health = (read(data / "reconciled" / path) for path in P2_FILES)
    meta = metadata()
    files = {
        "tracker-metadata.json": encode(meta),
        "tracker-guide.md": Path(__file__).with_suffix(".md").read_bytes(),
    }
    # P-001 in both source files is the mother, even at the child's visit.
    steps = (
        ("2026-02-03", "HC-001", [(country, "E-008")], "E-008", "P-001", "P-001"),
        (
            "2026-03-12",
            "HF-002",
            [(country, "E-012"), (health, "E-159")],
            "BIRTH-01",
            "P-001",
            "NELA-01",
        ),
        ("2026-04-23", "HC-001", [(health, "E-165")], "E-165", "NELA-01", None),
    )
    checks = []
    for stage, (day, site, sources, reference, subject, new) in zip(
        meta["programStages"], steps, strict=True
    ):
        for rows, key in sources:
            check_source(rows, key, day, site)
        stamp = day + "T12:00:00.000"
        unit = uid(site)
        body = {}
        if new:
            entity = uid("TE/" + new)
            body["trackedEntities"] = [
                dict(trackedEntity=entity, trackedEntityType=uid(TYPE), orgUnit=unit)
            ]
            body["enrollments"] = [
                dict(
                    enrollment=uid("EN/" + new),
                    program=uid(PROGRAM),
                    trackedEntity=entity,
                    orgUnit=unit,
                    enrolledAt=stamp,
                    occurredAt=stamp,
                    status="ACTIVE",
                )
            ]
        event = dict(
            event=uid("EV/" + reference),
            programStage=stage["id"],
            enrollment=uid("EN/" + subject),
            orgUnit=unit,
            occurredAt=stamp,
            status="ACTIVE",
            dataValues=[dict(dataElement=uid(FIELD), value=reference)],
        )
        body["events"] = [event]
        suffix = stage["code"].removeprefix("XS_").lower()
        filename = f"tracker-{stage['sortOrder']:02d}-{suffix}.json"
        files[filename] = encode(body)
        checks.append(
            (
                filename,
                "|".join(key for _, key in sources),
                reference,
                subject,
                uid("TE/" + subject),
                uid("TE/" + new) if new == "NELA-01" else "",
                site,
                unit,
                event["enrollment"],
                stage["id"],
                event["event"],
                stamp,
            )
        )
    files["tracker-readback.csv"] = table(
        "file source_ids reference subject trackedEntity child_at_birth site orgUnit enrollment programStage event occurredAt",
        checks,
    )
    return files
