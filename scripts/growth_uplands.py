"""Two alternative Orvan exercises. Export aggregate nights only."""


def tally(day, size, stays):
    """Count half-open stays. An unobserved night stays unassigned."""
    here = {}
    for person, start, end, site in stays:
        if not (0 <= person < size and start < end and site in ("first", "second")):
            raise ValueError("Invalid stay")
        if start <= day < end:
            if person in here:
                raise ValueError("Stays overlap")
            here[person] = site
    return (
        sum(v == "first" for v in here.values()),
        sum(v == "second" for v in here.values()),
        size - len(here),
    )


def nights(db):
    """Use sizes of four synthetic households as a fixture, without moving register rows."""
    sizes = dict(
        db.execute("""
        SELECT d.id,o.residents FROM doors d
        JOIN address_units u ON u.door_id=d.id JOIN occupancy o ON o.unit_id=u.id
        WHERE d.place_id='ST-0904' AND o.valid_to IS NULL AND d.households=1 AND
        d.id IN ('D-0904-16574','D-0904-16576','D-0904-16577','D-0904-100271')""")
    )
    if sizes != {
        "D-0904-16574": 6,
        "D-0904-16576": 3,
        "D-0904-16577": 8,
        "D-0904-100271": 5,
    }:
        raise ValueError("The Orvan mobility fixture has changed")
    family = sizes["D-0904-100271"]
    group = sum(sizes.values())
    first_wave = sizes["D-0904-16574"] + sizes["D-0904-16576"]
    field = [(p, 4, 20, "first") for p in range(2, family)]
    field.extend(
        [
            (0, 4, 5, "first"),
            (0, 5, 19, "second"),
            (0, 19, 20, "first"),
            (1, 4, 5, "first"),
            (1, 5, 11, "second"),
            (1, 11, 12, "first"),
            (1, 12, 19, "second"),
            (1, 19, 20, "first"),
        ]
    )
    shift = []
    for person in range(group):
        day = 8 if person < first_wave else 14
        shift.append((person, 4, day, "first"))
        if person == 0:
            shift.extend(
                [
                    (person, day, 17, "second"),
                    (person, 17, 18, "first"),
                    (person, 18, 20, "second"),
                ]
            )
        else:
            shift.append((person, day, 20, "second"))
    totals = []
    for scenario, size, stays in [("field", family, field), ("shift", group, shift)]:
        for day in range(4, 20):
            first, second, unknown = tally(day, size, stays)
            moved = (
                0
                if scenario == "field" or day < 8
                else first_wave
                if day < 14
                else group
            )
            totals.append(
                dict(
                    scenario=scenario,
                    month="2026-05",
                    day=day,
                    usual=size,
                    usual_second=moved,
                    first=first,
                    second=second,
                    unknown=unknown,
                )
            )
    return totals


def gardens():
    """Keep simulated land use separate from the information visible to an office."""
    events = [
        ("A", 2025, "cultivated", "recorded"),
        ("B", 2025, "fallow", "no entry"),
        ("C", 2025, "cultivated", "recorded"),
        ("A", 2026, "fallow", "use unknown"),
        ("B", 2026, "cultivated", "no entry"),
        ("C", 2026, "cultivated", "recorded"),
    ]
    return [
        dict(
            plot="EX-" + name,
            season=season,
            scenario_use=use,
            record_status=status,
            recorded_use=use if status == "recorded" else "",
        )
        for name, season, use, status in events
    ]
