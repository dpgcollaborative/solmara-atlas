"""Fictional Carrowen and Pyr operations around the 1 January 2026 snapshot."""

from infrastructure_history_model import change


def build(sites, anchors):
    """Keep radio condition separate from visits, freight and mainland submission."""
    civil = sites["PS-008"]
    if civil["kind"] != "outreach" or civil["link"] != "PS-004":
        raise ValueError("PS-008 must be visiting intake from PS-004")

    def report(key, source, aspect, value, summary):
        anchor = anchors[source]
        day = anchor["date"]
        phase = "history" if source == "E-002" else "scenario"
        if anchor["phase"] != phase or (day < "2026-01-01") != (phase == "history"):
            raise ValueError(f"{source} must remain in the {phase} period")
        return change(
            key,
            anchor["site_id"],
            aspect,
            value,
            day,
            day,
            summary,
            basis="source",
            source=source,
            kind="event",
        )

    def plan(key, site, service, notice, target, summary):
        return change(
            key,
            site,
            service + "_plan",
            target,
            notice,
            notice,
            summary,
            kind="event",
        )

    return [
        report(
            "PY-001",
            "E-002",
            "id_outreach",
            "started",
            "Carrowen launches a visiting ID service for Pyr.",
        ),
        change(
            "PY-002",
            "HF-012",
            "radio",
            "working",
            "2023-07-03",
            "2023-07-03",
            "The nursing station completes a radio check with Carrowen.",
        ),
        change(
            "PY-003",
            "HF-012",
            "radio",
            "out_of_service",
            "2023-07-11",
            "2023-07-12",
            "A broken aerial interrupts routine reporting. Staff log reports on paper.",
        ),
        change(
            "PY-004",
            "HF-012",
            "radio",
            "working",
            "2023-07-14",
            "2023-07-17",
            "The replacement aerial passes a test valid until the next check on 1 August.",
            end="2023-08-01",
        ),
        plan(
            "PY-005",
            "ID-004",
            "id_intake",
            "2026-02-02",
            "2026-02-09",
            "The ID team posts a date for offline intake on Pyr.",
        ),
        plan(
            "PY-006",
            "HF-012",
            "vaccine_cargo",
            "2026-02-05",
            "2026-02-09",
            "The district plans another shipment to the nursing station.",
        ),
        report(
            "PY-007",
            "E-009",
            "id_intake",
            "delayed",
            "Rough seas postpone ID intake on Pyr.",
        ),
        report(
            "PY-008",
            "E-157",
            "vaccine_cargo",
            "held_at_harbour",
            "The cancelled crossing leaves the vaccine shipment at Carrowen.",
        ),
        plan(
            "PY-009",
            "ID-004",
            "id_intake",
            "2026-02-10",
            "2026-02-16",
            "The ID team books a replacement visit.",
        ),
        plan(
            "PY-010",
            "PS-008",
            "civil_intake",
            "2026-02-12",
            "2026-02-23",
            "The civil office at PS-004 schedules a separate visiting counter.",
        ),
        report(
            "PY-011",
            "E-010",
            "id_intake",
            "offline_intake",
            "The visiting team takes an offline request for a replacement card.",
        ),
        report(
            "PY-012",
            "E-011",
            "id_submission",
            "submitted",
            "The returning team submits the offline request at the Carrowen ID centre.",
        ),
        change(
            "PY-013",
            "PS-008",
            "civil_intake",
            "held",
            "2026-02-23",
            "2026-02-24",
            "The civil team holds its visiting session. Take-up and decisions are unknown.",
            kind="event",
        ),
        plan(
            "PY-014",
            "HF-012",
            "vaccination_visit",
            "2026-04-14",
            "2026-04-21",
            "The district schedules a catch-up vaccination team for Pyr.",
        ),
        report(
            "PY-015",
            "E-164",
            "vaccination_visit",
            "catch_up",
            "A team reaches Pyr and gives catch-up doses. Routine supply remains unverified.",
        ),
    ]


def tables(sites, anchors):
    """One row per reported attempt. Blank capacity means unknown.

    Assume the February visit in the uninterrupted P2 quarterly civil plan,
    with six intake slots. Only the month and slot allowance come from the plan.
    """
    rows = {r["key"]: r for r in build(sites, anchors)}
    visits = []
    for plan_key, report_key, slots in (
        ("PY-005", "PY-007", ""),
        ("PY-006", "PY-008", ""),
        ("PY-009", "PY-011", ""),
        ("PY-010", "PY-013", "6"),
        ("PY-014", "PY-015", ""),
    ):
        plan, report = rows[plan_key], rows[report_key]
        visits.append(
            dict(
                site_id=report["site"],
                service=sites[report["site"]]["service"],
                activity=report["aspect"],
                plan_key=plan_key,
                planned_for=plan["value"],
                plan_basis=plan["basis"],
                report_key=report_key,
                effective=report["start"],
                recorded=report["recorded"],
                status=report["value"],
                basis=report["basis"],
                source=report["source"],
                offered_slots=slots,
            )
        )
    return {"pyr_visits": visits}
