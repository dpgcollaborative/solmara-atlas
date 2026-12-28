"""Fictional Carrowen counter upgrades and a February terminal watch."""

from infrastructure_history_model import DAY, change


def build(sites, anchors):
    """Keep the P2 power assumptions separate from dated equipment checks."""
    civil, terminal = sites["PS-004"], sites["TR-001"]
    if civil["kind"] != "cr-office" or civil["power_loss"] != "backup":
        raise ValueError("Check the PS-004 civil counter and backup supply")
    if sites["PS-008"]["link"] != "PS-004":
        raise ValueError("PS-008 must return its paperwork to PS-004")
    if (
        terminal["services"] != "Passenger tickets and freight to Pyr"
        or terminal["dependency_scope"] != "place scenario"
        or terminal["power_loss"] != "interrupted"
    ):
        raise ValueError(
            "Check TR-001 passenger and freight services and grid exposure"
        )

    pyr = [
        change(
            "HA-001",
            "PS-004",
            "power_loss",
            "interrupted",
            "2017-06-05",
            "2017-06-05",
            "The civil counter relies on the grid for desk lighting.",
        ),
        change(
            "HA-002",
            "PS-004",
            "power_loss",
            "backup",
            "2022-10-28",
            "2022-11-02",
            "A new backup circuit supplies the counter lights and one workstation.",
        ),
        change(
            "HA-009",
            "PS-004",
            "power_loss",
            civil["power_loss"],
            DAY,
            DAY,
            "The civil office lists backup power. Its running time is unknown.",
            basis="snapshot",
        ),
        change(
            "HA-010",
            "TR-001",
            "power_loss",
            terminal["power_loss"],
            DAY,
            DAY,
            "The terminal inherits the harbour area's assumed exposure to a power cut.",
            basis="snapshot",
        ),
        change(
            "HA-011",
            "PS-004",
            "pyr_return",
            "packet_received",
            "2026-02-24",
            "2026-02-25",
            "Carrowen receives the sealed return from the PS-008 visit. Decisions are unknown.",
            kind="event",
        ),
    ]

    # The watch covers the rest of February, regardless of repairs or sailings.
    until = "2025-03-01"
    cyclone = [
        change(
            "HA-003",
            "TR-001",
            "grid_supply",
            "off",
            "2025-02-11",
            "2025-02-11",
            "Staff report a power cut at the terminal.",
            end=until,
        ),
        change(
            "HA-004",
            "PS-004",
            "backup_test",
            "lamp_working",
            "2025-02-11",
            "2025-02-12",
            "The civil counter lamp passes a backup test. Public opening is unknown.",
            kind="event",
        ),
        change(
            "HA-005",
            "TR-001",
            "freight_intake",
            "paused",
            "2025-02-11",
            "2025-02-11",
            "The terminal stops accepting freight while staff check the scales.",
            end=until,
        ),
        change(
            "HA-006",
            "TR-001",
            "passenger_enquiries",
            "paper_only",
            "2025-02-11",
            "2025-02-12",
            "Staff log passenger enquiries on paper. No sailing is confirmed.",
            kind="event",
        ),
        change(
            "HA-007",
            "TR-001",
            "grid_supply",
            "restored",
            "2025-02-13",
            "2025-02-13",
            "Power returns at the terminal. Freight intake requires a separate check of the scales.",
            end=until,
        ),
        change(
            "HA-008",
            "TR-001",
            "freight_intake",
            "resumed",
            "2025-02-28",
            "2025-03-03",
            "The scales pass inspection and the terminal accepts freight again.",
            end=until,
        ),
    ]
    return [dict(r, case="pyr") for r in pyr] + [
        dict(r, case="cyclone") for r in cyclone
    ]
