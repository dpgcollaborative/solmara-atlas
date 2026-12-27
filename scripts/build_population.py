"""Build the population and registration coverage tables for every area.

Inputs: the gazetteer, `age-bands.csv` (national residents by age and sex) and
`zone-rates.csv` (birth and registration rates by zone). All results are
modelled. DATA.md explains the assumptions.

Run with --check to compare the published files with a fresh build.
"""

import argparse
import csv
import io
import sys
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data/country"
YEARS = range(2007, 2027)
BASE_YEAR = 2026
GROWTH = 1.011  # residents per year, the same in every area
BIRTHS = 23728  # estimated births a year, constant over the series
UNDER5_REGISTERED = 105844
SEXES = ("male", "female")


def read(name):
    with (DATA / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def spread(weights, total):
    """Share an integer total by weight. Largest remainders round up."""
    scale = total / sum(weights)
    exact = [w * scale for w in weights]
    whole = [int(x) for x in exact]
    order = sorted(range(len(exact)), key=lambda i: (whole[i] - exact[i], i))
    for i in order[: total - sum(whole)]:
        whole[i] += 1
    return whole


def fit(table, row_totals, column_totals):
    """Scale rows and columns in turn until both sets of totals match."""
    for _ in range(200):
        for row, total in zip(table, row_totals):
            scale = total / sum(row)
            row[:] = [x * scale for x in row]
        for j, total in enumerate(column_totals):
            scale = total / sum(row[j] for row in table)
            for row in table:
                row[j] *= scale
    return table


def round_table(table, row_totals, column_totals):
    """Round every cell up or down so that rows and columns keep their totals."""
    whole = [[int(x) for x in row] for row in table]
    rows = [t - sum(r) for t, r in zip(row_totals, whole)]
    columns = [t - sum(r[j] for r in whole) for j, t in enumerate(column_totals)]
    raised = [set() for _ in table]

    def place(i, seen):
        # Find a column with room, moving earlier choices if needed.
        for j in sorted(range(len(columns)), key=lambda j: whole[i][j] - table[i][j]):
            if j in seen or j in raised[i]:
                continue
            seen.add(j)
            if columns[j] > 0:
                columns[j] -= 1
                raised[i].add(j)
                return True
            for other in range(len(table)):
                if other != i and j in raised[other]:
                    raised[other].remove(j)
                    raised[i].add(j)
                    if place(other, seen):
                        return True
                    raised[i].remove(j)
                    raised[other].add(j)
        return False

    for i, needed in enumerate(rows):
        for _ in range(needed):
            if not place(i, set()):
                raise ValueError(f"No rounding fits row {i}")
    return [
        [x + (j in up) for j, x in enumerate(row)] for row, up in zip(whole, raised)
    ]


def build():
    places = read("../administrative/solmara-gazetteer.csv")
    areas = read("../administrative/solmara-administrative-areas.csv")
    level = {a["admin_code"]: a["adm_level"] for a in areas}
    parent = {a["admin_code"]: a["parent_code"] for a in areas}
    communes = [c for c in level if level[c] == "3"]
    bands = read("age-bands.csv")
    zones = {z["zone"]: z for z in read("zone-rates.csv")}

    residents, births, registered = (defaultdict(float) for _ in range(3))
    for p in places:
        zone, code, count = zones[p["zone"]], p["commune_code"], int(p["residents"])
        born = count * float(zone["birthsPer1000"]) / 1000
        residents[code] += count
        births[code] += born
        registered[code] += born * float(zone["registeredWithinOneYearPercent"]) / 100
    residents = {c: int(residents[c]) for c in communes}

    def add_up(values):
        """Copy commune values to their district, province and country."""
        total = defaultdict(lambda: [0] * len(values[communes[0]]))
        for code in communes:
            area = code
            while area:
                total[area] = [a + b for a, b in zip(total[area], values[code])]
                area = parent[area]
        return total

    # Higher birth rates go with more children and fewer older residents.
    # The effect fades to zero at age 35 and is capped from age 70.
    columns = [(sex, i) for sex in SEXES for i in range(len(bands))]
    table = []
    for code in communes:
        tilt = births[code] / residents[code] * 1000 / 18
        table.append(
            [
                int(bands[i][sex]) * tilt ** max(-1, 1 - (i * 5 + 2.5) / 35)
                for sex, i in columns
            ]
        )
    row_totals = [residents[c] for c in communes]
    column_totals = [int(bands[i][sex]) for sex, i in columns]
    fitted = round_table(
        fit(table, row_totals, column_totals), row_totals, column_totals
    )
    by_age = add_up(dict(zip(communes, fitted)))

    born = dict(zip(communes, spread([births[c] for c in communes], BIRTHS)))
    half = len(bands)
    base = {c: (sum(row[:half]), sum(row[half:])) for c, row in zip(communes, fitted)}
    national = sum(residents.values())

    yearly = {}
    for year in YEARS:
        total = round(national / GROWTH ** (BASE_YEAR - year))
        cells = spread([n for c in communes for n in base[c]], total)
        yearly[year] = add_up(
            {
                c: [cells[2 * i], cells[2 * i + 1], born[c]]
                for i, c in enumerate(communes)
            }
        )

    share = {c: registered[c] / births[c] for c in communes}
    under5 = {
        c: row[0] + row[half] for c, row in zip(communes, fitted)
    }
    on_time = {c: round(born[c] * share[c]) for c in communes}
    # Late registration adds the same proportion of the gap in every commune.
    gap = sum(under5[c] * (1 - share[c]) for c in communes)
    late = (UNDER5_REGISTERED - sum(under5[c] * share[c] for c in communes)) / gap
    known = spread(
        [under5[c] * (share[c] + late * (1 - share[c])) for c in communes],
        UNDER5_REGISTERED,
    )
    coverage = add_up(
        {
            c: [born[c], on_time[c], under5[c], known[i]]
            for i, c in enumerate(communes)
        }
    )

    def percent(part, whole):
        return f"{part * 100 / whole:.1f}"

    return {
        "population-by-age.csv": [
            ("areaCode", "admLevel", "sex", "ageBand", "residents"),
            *(
                (area, level[area], sex, bands[i]["ageBand"], by_age[area][j])
                for area in level
                for j, (sex, i) in enumerate(columns)
            ),
        ],
        "population-by-year.csv": [
            (
                "areaCode", "admLevel", "year", "male", "female",
                "residents", "estimatedBirths", "birthsPer1000",
            ),
            *(
                (area, level[area], year, m, f, m + f, b, f"{b * 1000 / (m + f):.2f}")
                for area in level
                for year in YEARS
                for m, f, b in [yearly[year][area]]
            ),
        ],
        "registration-coverage.csv": [
            (
                "areaCode", "admLevel", "estimatedBirths", "registeredWithinOneYear",
                "withinOneYearPercent", "under5", "under5Registered", "under5Percent",
            ),
            *(
                (area, level[area], b, r, percent(r, b), u, k, percent(k, u))
                for area in level
                for b, r, u, k in [coverage[area]]
            ),
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare, do not write")
    args = parser.parse_args()
    stale = []
    for name, table in build().items():
        text = io.StringIO()
        csv.writer(text, lineterminator="\n").writerows(table)
        path = DATA / name
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text.getvalue():
                stale.append(name)
        else:
            path.write_text(text.getvalue(), encoding="utf-8")
    if stale:
        sys.exit("Rebuild needed: " + ", ".join(stale))
