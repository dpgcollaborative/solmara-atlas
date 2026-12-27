"""Compare month-end states with the record available on 30 April 2026.

Each observation describes one day. It gives neither availability throughout
the month nor the number of completed transactions.
"""

from calendar import monthrange
from collections import defaultdict
from datetime import date

from infrastructure_history_model import visible

REVIEW = "2026-04-30"


def comparison(first, final):
    if not first:
        return "late" if final else "unknown"
    if not final:
        return "withdrawn"
    if first["key"] == final["key"]:
        return "unchanged"
    if first["value"] == final["value"]:
        return "same_value_new_record"
    return "changed"


def build(rows):
    """Include gaps within each series and one blank observation after expiry."""
    states = [r for r in rows if r["kind"] == "state"]

    def view(on, known):
        return {(r["site"], r["aspect"]): r for r in visible(states, on, known)}

    cutoff = date.fromisoformat(REVIEW)
    ends = [
        date(year, month, monthrange(year, month)[1]).isoformat()
        for year in range(2023, cutoff.year + 1)
        for month in range(1, 13)
        if (2023, 12) <= (year, month) <= (cutoff.year, cutoff.month)
    ]
    series = defaultdict(dict)
    for i, on in enumerate(ends):
        first, final = view(on, on), view(on, REVIEW)
        for pair in first.keys() | final.keys():
            series[pair][i] = first.get(pair, {}), final.get(pair, {})

    result = []
    for (site, aspect), observations in series.items():
        unit = ""
        for i in range(min(observations), min(max(observations) + 2, len(ends))):
            first, final = observations.get(i, ({}, {}))
            if first and final and first["unit"] != final["unit"]:
                raise ValueError(f"Incompatible units for {site} {aspect} on {ends[i]}")
            unit = (first or final).get("unit", unit)
            result.append(
                dict(
                    month=ends[i][:7],
                    site_id=site,
                    aspect=aspect,
                    unit=unit,
                    on=ends[i],
                    as_reported=first.get("value", ""),
                    as_reported_key=first.get("key", ""),
                    revised=final.get("value", ""),
                    revised_key=final.get("key", ""),
                    revised_by=REVIEW,
                    comparison=comparison(first, final),
                )
            )
    return sorted(result, key=lambda r: (r["month"], r["site_id"], r["aspect"]))
