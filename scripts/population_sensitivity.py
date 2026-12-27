"""Replay the household age model with different seeds and two alternative assumptions."""

import argparse
from pathlib import Path

import population_ages
import population_households as ph
import population_profile
import reference_release


SEEDS = tuple(range(ph.SEED, ph.SEED + 8))
METRICS = ("age0_4", "age6_11", "age12_17", "age65_plus", "alone65")
FILES = {
    "national": "national.csv",
    "zone": "zones.csv",
    "district": "districts.csv",
    "place": "places.csv",
}


def profiles(controls):
    """Keep the geography and household sizes fixed. Change one input at a time."""
    zones = {
        key: zone | {"births_per_1000": (18 + zone["births_per_1000"]) / 2}
        for key, zone in controls["zones"].items()
    }
    return {
        "base": controls,
        "timor": controls | {"age_targets": population_profile.comparator(controls)},
        "weak": controls | {"zones": zones},
    }


def check_baseline(source, replay):
    """Require the starting place table to agree with the baseline seed."""
    index = {p["place_id"]: p for p in source}
    if len(index) != len(source):
        raise ValueError("Found a duplicate place in the supplied baseline")
    if set(index) != {p["place_id"] for p in replay}:
        raise ValueError("Different place IDs in the supplied baseline")
    for row in replay:
        key = row["place_id"]
        for field, value in row.items():
            if index[key].get(field) != str(value):
                raise ValueError(f"Different baseline {field} at {key}")


def areas(places):
    """Each settlement contributes exactly once to each geographic level."""
    labels = {}
    members = {}
    for key, p in places.items():
        district = p["district_code"]
        for area, fields in (
            (("national", "XS"), {"name": "Solmara"}),
            (("zone", p["zone"]), {"zone": p["zone"]}),
            (
                ("district", district),
                {"district_code": district, "district_name": p["district_name"]},
            ),
            (
                ("place", key),
                {"place_id": key, "name": p["name"], "zone": p["zone"]},
            ),
        ):
            labels[area] = fields
            members.setdefault(area, []).append(key)
    for area, keys in members.items():
        for field in ("residents", "households"):
            labels[area][field] = sum(places[k][field] for k in keys)
    return labels, members


def realization(places, homes, named, controls, seed):
    ages = population_ages.allocate(homes, named, controls, seed)
    rows, hist = ph.summaries(places, homes, ages)
    if list(map(sum, zip(*hist.values(), strict=True))) != controls["age_targets"]:
        raise ValueError("National age distribution not recovered")
    if any(ages[key] != expected for key, expected in named.items()):
        raise ValueError("An authored household changed")
    return rows


def ranges(rows):
    """Summarise the observed counts within each model, after aggregation."""
    result = {}
    for row in rows:
        suffix = "" if row["model"] == "base" else "_" + row["model"]
        for metric in METRICS:
            field = metric + suffix
            value = row[metric]
            if row["seed"] == ph.SEED:
                result[field] = value
            result[field + "_min"] = min(result.get(field + "_min", value), value)
            result[field + "_max"] = max(result.get(field + "_max", value), value)
    return result


def build(reference: Path, out: Path, controls: dict):
    folder = out / "sensitivity"
    if folder.exists() or out.resolve().is_relative_to(ph.ROOT / "data"):
        raise FileExistsError("Use a fresh sensitivity folder in a staged people build")
    if reference_release.digest(reference / "SHA256SUMS") != ph.G2:
        raise ValueError("Expected the G2 reference for the age scenarios")
    population_profile.validate(controls)
    source = list(ph.read_csv(out / "places.csv"))
    places, rows = ph.snapshot(reference)
    homes, named, _ = ph.cohort_inputs(places, rows)
    del rows
    labels, members = areas(places)
    runs = {area: [] for area in members}
    variants = profiles(controls)
    for model, assumptions in variants.items():
        for seed in SEEDS:
            results = realization(places, homes, named, assumptions, seed)
            if model == "base" and seed == ph.SEED:
                check_baseline(source, results)
            index = {r["place_id"]: r for r in results}
            for (level, key), keys in members.items():
                values = {m: sum(index[k][m] for k in keys) for m in METRICS}
                runs[level, key].append(
                    dict(level=level, key=key, model=model, seed=seed, **values)
                )

    tables = {level: [] for level in FILES}
    for area in sorted(labels):
        tables[area[0]].append(labels[area] | ranges(runs[area]))
    summary = dict(
        edition=ph.VERSION,
        as_of=ph.DATE.isoformat(),
        manifest_sha256=ph.G2,
        baseline_seed=ph.SEED,
        seeds=list(SEEDS),
        models=list(variants),
        runs=len(SEEDS) * len(variants),
        metrics=list(METRICS),
        national=tables["national"][0],
        timor_source=controls["comparison"]["timor_leste_source"],
        interpretation=(
            "Counts refer to usual residence. Minima and maxima span the eight seeds "
            "within each model. They are scenario ranges, without a confidence level."
        ),
        assumptions={
            "base": "P1 age profile and zone weights.",
            "timor": "Use the relative single-age counts from Timor-Leste within each fixed age group below 20.",
            "weak": "Move each zone weight halfway towards 18 births per thousand.",
        },
    )
    folder.mkdir()
    for level, file in FILES.items():
        ph.write_csv(folder / file, tables[level])
    ph.write_csv(folder / "runs.csv", (r for area in sorted(runs) for r in runs[area]))
    ph.write_json(folder / "summary.json", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path, help="Staged people build with places.csv")
    stage = cli.parse_args().out
    report = build(ph.selected(), stage, population_profile.load())
    print(report["runs"], "household allocations in", stage / "sensitivity")
