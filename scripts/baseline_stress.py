"""Separate payment, clinic and seasonal stress comparisons on pinned Atlas inputs."""

import argparse
from collections import Counter
import csv
import gzip
import json
from pathlib import Path

import numpy as np

from baseline_stress_payments import payment
from infrastructure_local import M2
from population_households import G2, read_csv, write_csv, write_json
from reconcile_civil import index
from reconcile_population import check_source, P1
from baseline_sources import I1, K1

INPUTS = {
    "reference": (
        G2,
        (
            "solmara.gpkg",
            "walks/effective.csv.gz",
            "climate/places.csv",
            "climate/summary.json",
            "climate/history.csv.gz",
        ),
    ),
    "population": (P1, ("people.sqlite",)),
    "infrastructure": (
        I1,
        (
            "sites.csv",
            "local/nearest.csv.gz",
            "refit/trials.csv",
            "refit/plan.csv",
            "refit/agents.csv",
        ),
    ),
    "journey-costs": (K1, ("survey.csv", "support.csv")),
    "mobility-national": (M2, ("mobility.gpkg",)),
}


def clinic(source, places, out):
    """Fixed clinic per stop. Each weather run includes every stop, even without a trip."""
    rows = {}
    for file in ("survey", "support"):
        records = list(read_csv(source / (file + ".csv")))
        grouped = {(r["place"], r["weather"]): r for r in records}
        if len(records) != 830 or grouped.keys() != {
            (p, w) for p in places for w in ("dry", "rain")
        }:
            raise ValueError(f"Different clinic frame in {file}")
        rows[file] = grouped
    totals = []
    transitions = Counter()
    for support in ("none", "waiver", "refund", "host", "leave"):
        for cash in range(300, 901, 150):
            outcomes = {}
            for weather in ("dry", "rain"):
                counts = Counter()
                for p in places:
                    survey = rows["survey"][p, weather]
                    relief = rows["support"][p, weather]
                    if survey["site"] != rows["survey"][p, "dry"]["site"] or (
                        survey["site"],
                        survey["status"],
                    ) != (relief["site"], relief["status"]):
                        raise ValueError(f"Clinic or trip mismatch at {p}")
                    need = (
                        survey["need"]
                        if support == "none"
                        else relief[support + "_need"]
                    )
                    if survey["status"] != "complete":
                        if need:
                            raise ValueError("Unexpected cost on an incomplete journey")
                        status = "incomplete"
                    else:
                        status = "gap" if int(need) > cash else "affordable"
                    counts[status] += 1
                    if weather == "dry":
                        outcomes[p] = status
                    else:
                        transitions[support, cash, outcomes[p], status] += 1
                totals.append(
                    dict(
                        support=support,
                        cash=cash,
                        weather=weather,
                        attempts=len(places),
                        incomplete=counts["incomplete"],
                        gap=counts["gap"],
                        affordable=counts["affordable"],
                        failure=counts["gap"] + counts["incomplete"],
                    )
                )
    write_csv(out / "clinic.csv", totals)
    write_csv(
        out / "clinic_pairs.csv",
        (
            dict(support=s, cash=c, dry=d, rain=r, stops=n)
            for (s, c, d, r), n in sorted(transitions.items())
        ),
    )
    return [r for r in totals if r["cash"] == 600]


def dry_seasons(source, places):
    pos = {p: i for i, p in enumerate(places)}
    rain = np.full((44, 12, len(pos)), -1, dtype=np.int64)
    with gzip.open(
        source / "history.csv.gz", "rt", encoding="utf-8", newline=""
    ) as stream:
        for record in csv.DictReader(stream):
            i, j, k = (
                int(record["year"]) - 1981,
                int(record["month"]) - 1,
                pos[record["place_id"]],
            )
            mm = float(record["rain_mm"])
            units = round(mm * 1000)
            if (
                not 0 <= i < 44
                or not 0 <= j < 12
                or rain[i, j, k] >= 0
                or mm < 0
                or abs(mm * 1000 - units) > 1e-6
            ):
                raise ValueError("Invalid C3 monthly rainfall")
            rain[i, j, k] = units
    if np.any(rain < 0):
        raise ValueError("Missing C3 monthly rainfall")
    return rain[:, 4:10].sum(axis=1)


def rotate(places, hits, weights, mode):
    """Roll entire district or province histories together, preserving local frequencies."""
    field = "province_code" if mode == "province" else "district_code"
    ids, groups = np.unique([r[field] for r in places.values()], return_inverse=True)
    mask = groups[:, None] == np.arange(len(ids))
    population = (hits * weights) @ mask
    counts = hits.astype(np.int64) @ mask
    # Draw once per group. Sharing the district shifts pairs the two district comparisons.
    offsets = np.random.default_rng(2026).integers(44, size=(1000, len(ids)))
    if mode == "half_aligned":
        order = np.random.default_rng(2027).random(offsets.shape).argsort(axis=1)
        np.put_along_axis(offsets, order[:, : len(ids) // 2], 0, axis=1)
    year = (np.arange(44)[None, :, None] - offsets[:, None, :]) % 44
    demand = population[year, np.arange(len(ids))].sum(axis=2)
    extent = counts[year, np.arange(len(ids))].sum(axis=2)
    if not (
        np.all(demand.sum(axis=1) == 9 * weights.sum())
        and np.all(extent.sum(axis=1) == 9 * len(weights))
    ):
        raise ValueError("Rotation changed trigger frequency")
    peaks = demand.max(axis=1)
    over = (demand > weights.sum() // 2).sum(axis=1)
    rows = [
        dict(
            mode=mode,
            draw=i,
            peak=int(peaks[i]),
            years_over_half=int(over[i]),
            resident_years=int(demand[i].sum()),
            place_years=int(extent[i].sum()),
            offsets=" ".join(map(str, offsets[i])),
        )
        for i in range(len(peaks))
    ]
    low, median, high = np.percentile(peaks, [5, 50, 95])
    return rows, dict(
        group_order=ids.tolist(),
        peak_p05=round(float(low), 2),
        peak_median=float(median),
        peak_p95=round(float(high), 2),
        years_over_half_median=float(np.median(over)),
    )


def climate(source, places, out):
    meta = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if meta["edition"] != "2026.8-C3":
        raise ValueError("Expected C3 histories")
    rain = dry_seasons(source, places)
    weights = np.array([int(p["residents"]) for p in places.values()])
    anomaly = rain / rain.mean(axis=0) - 1
    energy = np.linalg.svd(anomaly, compute_uv=False) ** 2
    pairs = np.corrcoef(anomaly.T)[np.triu_indices(len(weights), 1)]
    hits = np.zeros_like(rain, dtype=bool)
    # Stable ties favour earlier years, with rainfall summed in thousandths of a millimetre.
    np.put_along_axis(hits, rain.argsort(axis=0, kind="stable")[:9], True, axis=0)
    demand = hits @ weights
    place_ids = list(places)
    write_csv(
        out / "dry_flags.csv",
        (
            dict(
                year=1981 + int(i),
                place_id=place_ids[j],
                rain_mm=rain[i, j] / 1000,
                residents=weights[j],
            )
            for i, j in zip(*np.nonzero(hits), strict=True)
        ),
    )
    write_csv(
        out / "dry_years.csv",
        (
            dict(year=1981 + i, places=hits[i].sum(), residents=n)
            for i, n in enumerate(demand)
        ),
    )
    report = dict(
        edition=meta["edition"],
        first_component=round(float(energy[0] / energy.sum()), 9),
        beyond_four=float(f"{energy[4:].sum() / energy.sum():.6g}"),
        median_correlation=round(float(np.median(pairs)), 9),
        peak=int(demand.max()),
        resident_years=int(demand.sum()),
        years_over_half=int((demand > weights.sum() // 2).sum()),
        rotations={},
    )
    draws = []
    for mode in ("district", "half_aligned", "province"):
        rows, metrics = rotate(places, hits, weights, mode)
        draws.extend(rows)
        report["rotations"][mode] = metrics
    write_csv(out / "rotations.csv", draws)
    return report


def build(data: Path, folder: Path) -> dict:
    folder = folder.resolve()
    out = folder / "stress"
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    if any((p / "SHA256SUMS").exists() for p in (folder, *folder.parents)):
        raise ValueError("Choose an unsealed folder")
    for package, (seal, names) in INPUTS.items():
        check_source(data / package, seal, names)
    source = data / "reference/climate"
    places = index(read_csv(source / "places.csv"), "place_id")
    if (
        len(places) != 415
        or sum(int(p["residents"]) for p in places.values()) != 1318200
    ):
        raise ValueError("Different G2 population")
    out.mkdir(parents=True)
    report = dict(
        manifests={k: v[0] for k, v in INPUTS.items()},
        clinic=clinic(data / "journey-costs", places, out),
        climate=climate(source, places, out),
        payment=payment(data, places, out),
    )
    write_json(out / "summary.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    build(args.data, args.folder)
