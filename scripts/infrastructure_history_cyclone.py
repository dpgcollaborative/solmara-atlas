"""Six fictional clinic returns alongside three dated events in the P2 register."""

from infrastructure_history_model import change, ledger, visible

REVIEW = "2025-02-14"
DUE = "2025-03-10"
CLOSE = "2025-03-31"

# First weekly check and receipt of the February return. Blank means still
# outstanding at the planned end of follow-up. No district totals are implied.
RETURNS = {
    "HF-169": ("received", "2025-03-07"),
    "HF-171": ("outstanding", "2025-03-10"),
    "HF-172": ("outstanding", "2025-03-12"),
    "HF-173": ("outstanding", "2025-03-11"),
    "HF-174": ("outstanding", "2025-03-08"),
    "HF-175": ("outstanding", ""),
}


def build(sites, anchors):
    """Use dated evidence for service status independently of report receipts."""
    if not sites["SC-006"]["shelter_address_id"]:
        raise ValueError("SC-006 needs its separate shelter entrance")

    def event(key, source, site, day, aspect, value, summary):
        anchor = anchors[source]
        if (anchor["site_id"], anchor["date"], anchor["phase"]) != (
            site,
            day,
            "history",
        ):
            raise ValueError(f"{source} no longer matches the cyclone timeline")
        return change(
            key,
            site,
            aspect,
            value,
            day,
            day,
            summary,
            basis="source",
            source=source,
            kind="event",
        )

    def state(
        key, site, aspect, value, summary, start=REVIEW, recorded="", replaces=""
    ):
        # The planned review expires after March, irrespective of any repairs.
        return change(
            key,
            site,
            aspect,
            value,
            start,
            recorded or start,
            summary,
            end="2025-04-01",
            replaces=replaces,
        )

    rows = [
        event(
            "CY-001",
            "E-005",
            "SC-006",
            "2025-02-11",
            "shelter_hall",
            "opened",
            "The school opens its hall for cyclone shelter.",
        ),
        event(
            "CY-002",
            "E-151",
            "",
            REVIEW,
            "weekly_reporting",
            "started",
            "Weekly health updates begin for five districts.",
        ),
        event(
            "CY-003",
            "E-152",
            "",
            DUE,
            "february_return",
            "due",
            "February health reports fall due. The review distinguishes closures from delays.",
        ),
        state(
            "CY-004",
            "HF-169",
            "clinic_service",
            "open",
            "The duty log confirms the clinic is seeing patients.",
        ),
        state(
            "CY-005",
            "HF-169",
            "reporting_channel",
            "available",
            "Staff complete a test call.",
        ),
        state(
            "CY-006",
            "HF-171",
            "clinic_service",
            "open",
            "A runner brings the signed duty log.",
            recorded="2025-02-16",
        ),
        state(
            "CY-007",
            "HF-171",
            "reporting_channel",
            "unavailable",
            "The radio cannot reach the district desk.",
            recorded="2025-02-16",
        ),
        state(
            "CY-008",
            "HF-171",
            "reporting_channel",
            "available",
            "The district desk confirms a two-way radio check.",
            start="2025-02-21",
        ),
        state(
            "CY-009",
            "HF-172",
            "clinic_service",
            "open",
            "A field visit confirms the nursing station is open.",
        ),
        state(
            "CY-010",
            "HF-172",
            "reporting_channel",
            "unavailable",
            "The station cannot transmit the forms. Staff keep paper copies.",
        ),
        state(
            "CY-011",
            "HF-172",
            "reporting_channel",
            "available",
            "The station sends a test form successfully.",
            start="2025-03-11",
        ),
        state(
            "CY-012",
            "HF-173",
            "clinic_service",
            "closed",
            "The first field sheet lists the station as closed.",
        ),
        state(
            "CY-013",
            "HF-173",
            "clinic_service",
            "open",
            "The duty log corrects the entry. Only the reporting desk had closed.",
            recorded="2025-02-16",
            replaces="CY-012",
        ),
        state(
            "CY-014",
            "HF-173",
            "grid_supply",
            "off",
            "The grid supply fails at the station.",
            start="2025-02-11",
            recorded=REVIEW,
        ),
        state(
            "CY-015",
            "HF-173",
            "grid_supply",
            "restored",
            "Staff confirm power at the sockets.",
            start="2025-02-17",
        ),
        state(
            "CY-016",
            "HF-173",
            "reporting_channel",
            "unavailable",
            "The reporting terminal is out of service.",
        ),
        state(
            "CY-017",
            "HF-173",
            "reporting_channel",
            "available",
            "A replacement terminal passes a transmission test.",
            start="2025-02-20",
        ),
        state(
            "CY-018",
            "HF-174",
            "clinic_service",
            "closed",
            "The duty roster confirms a temporary suspension of care.",
            start="2025-02-12",
            recorded=REVIEW,
        ),
        state(
            "CY-019",
            "HF-174",
            "clinic_service",
            "open",
            "Staff resume consultations.",
            start="2025-02-17",
            recorded="2025-02-18",
        ),
    ]
    for site, (weekly, received) in RETURNS.items():
        if int(sites[site]["opening_year"]) >= 2025:
            raise ValueError(f"{site} must predate the February 2025 sample")
        rows.append(
            change(
                f"CY-W-{site}",
                site,
                "weekly_return",
                weekly,
                REVIEW,
                REVIEW,
                "The district desk checks its first weekly returns.",
                kind="event",
            )
        )
        if received:
            rows.append(
                change(
                    f"CY-M-{site}",
                    site,
                    "february_return",
                    "received",
                    received,
                    received,
                    "The district desk logs the February return.",
                    kind="event",
                )
            )
    return rows


def tables(sites, anchors):
    """Revisit 14 February using only evidence available at each cutoff."""
    rows = build(sites, anchors)
    results = []
    for known in (REVIEW, DUE, CLOSE):
        first = {(r["site"], r["aspect"]): r for r in visible(rows, REVIEW, known)}
        receipts = {
            r["site"]: r
            for r in ledger(rows, known, known)
            if r["aspect"] == "february_return" and r["value"] == "received"
        }
        for site in RETURNS:
            service = first.get((site, "clinic_service"), {})
            channel = first.get((site, "reporting_channel"), {})
            weekly = first[site, "weekly_return"]
            receipt = receipts.get(site, {})
            received = receipt.get("start", "")
            if received:
                outcome = "on_time" if received <= DUE else "late"
            else:
                outcome = "not_due" if known < DUE else "outstanding"
            results.append(
                {
                    "site_id": site,
                    "effective": REVIEW,
                    "recorded": known,
                    "basis": "assumption",
                    "clinic_service": service.get("value", "unknown"),
                    "service_key": service.get("key", ""),
                    "reporting_channel": channel.get("value", "unknown"),
                    "channel_key": channel.get("key", ""),
                    "weekly_return": weekly["value"],
                    "weekly_key": weekly["key"],
                    "monthly_return": outcome,
                    "received": received,
                    "receipt_key": receipt.get("key", ""),
                }
            )
    return {"cyclone_returns": results}
