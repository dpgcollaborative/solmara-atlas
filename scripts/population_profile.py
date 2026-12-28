"""Reproduce the cohort controls used by the Solmara planning scenario."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data/population-inputs/profile.json"
MU = "https://statsmauritius.govmu.org/Documents/Census_and_Surveys/Census2022/HPC_TR_Vol2_Demography_Yr22%20_120126.pdf#page=15"
TL = "https://timor-leste.unfpa.org/sites/default/files/pub-pdf/final-main-report_tlphc-census_2022.pdf#page=105"


def apportion(total, weights):
    """Integer largest remainders with stable index ties. Weights must be non-negative integers."""
    if (
        type(total) is not int
        or total < 0
        or any(type(x) is not int or x < 0 for x in weights)
    ):
        raise ValueError("Invalid apportionment")
    mass = sum(weights)
    if not mass:
        if total:
            raise ValueError("Positive control without any weight")
        return [0] * len(weights)
    result = [total * x // mass for x in weights]
    for i in sorted(
        range(len(weights)), key=lambda i: (-(total * weights[i] % mass), i)
    )[: total - sum(result)]:
        result[i] += 1
    return result


def single_ages(c):
    sex = c["age_sex"]
    n = [a + b for a, b in zip(sex["male"], sex["female"], strict=True)]
    children = c["derived"]["under18Population"] - sum(n[:3])
    # Keep both planning cohorts in COUNTRY.md and reconcile the split at age 18.
    first_school = n[1] - round(n[1] / 5)
    early_teens = 143108 - first_school
    ages = (
        apportion(n[0], [1] * 5)
        + [n[1] - first_school]
        + apportion(first_school, [1] * 4)
    )
    ages += apportion(early_teens, [1] * 2) + apportion(n[2] - early_teens, [1] * 3)
    ages += apportion(children, [1] * 3) + apportion(n[3] - children, [1] * 2)
    for i in range(4, 16):
        # Linear slope from neighbouring cohort means. At 75-79 use a one-sided
        # slope because 80+ is an open interval and cannot serve as a five-year band.
        diff = n[i + 1] - n[i - 1] if i < 15 else 2 * (n[i] - n[i - 1])
        ages += apportion(n[i], [10 * n[i] + k * diff for k in range(-2, 3)])
    # Preserve the Solmara count. Only the relative shape comes from Mauritius.
    return ages + apportion(n[-1], c["comparison"]["mauritius_private_80_plus"])


def comparator(c):
    """Alternative within-band shapes for children, holding the child and adult controls fixed."""
    weights = c["comparison"]["timor_leste_0_19"]
    ages = c["age_targets"][:]
    for a, b in ((0, 5), (5, 10), (10, 15), (15, 18), (18, 20)):
        ages[a:b] = apportion(sum(ages[a:b]), weights[a:b])
    return ages


def validate(c):
    if c["as_of"] != "2026-01-01" or c["source"] != "solmara-profile-2026.2":
        raise ValueError("Wrong profile date or version")
    ages = c["age_targets"]
    if (
        len(ages) != 101
        or min(ages) < 1
        or sum(ages) != 1318200
        or ages != single_ages(c)
    ):
        raise ValueError("Invalid age distribution")
    expected = {
        "under5Population": sum(ages[:5]),
        "under18Population": sum(ages[:18]),
        "adultPopulation": sum(ages[18:]),
        "aged65Plus": sum(ages[65:]),
        "malePopulation": sum(c["age_sex"]["male"]),
        "femalePopulation": sum(c["age_sex"]["female"]),
        "naturalIncrease": c["derived"]["births"] - c["derived"]["deaths"],
    }
    for key, value in expected.items():
        if c["derived"][key] != value:
            raise ValueError("Inconsistent national control " + key)
    return c


def load(path=INPUT):
    return validate(json.loads(path.read_text(encoding="utf-8")))


def from_source(path):
    """Take a bounded slice from a local fictional country profile. No operational identifiers."""
    p = json.loads(path.read_text(encoding="utf-8"))
    d = p["demography"]
    zones = {
        z["id"]: dict(
            births_per_1000=z["crudeBirthRatePer1000"],
            registered_by_one=z["birthsRegisteredWithinOneYearShare"],
            adult_id=z["adultsWithNationalIdShare"],
        )
        for z in p["zones"]["types"]
    }
    programmes = {
        x["code"]: {
            "caseload": x["caseload"],
            "amount_xsl": x["benefit"]["amountLocal"],
            "frequency": x["benefit"]["frequency"],
        }
        for x in p["programmes"]
    }
    c = dict(
        source=p["profileVersion"],
        as_of=p["referenceDate"],
        zones=zones,
        programmes=programmes,
        derived=d["derived"],
        age_sex=d["ageSex"],
        comparison=dict(
            mauritius_source=MU,
            timor_leste_source=TL,
            mauritius_private_80_plus=[
                3416,
                3009,
                2936,
                2481,
                2292,
                2075,
                1763,
                1522,
                1279,
                1085,
                773,
                610,
                561,
                459,
                411,
                257,
                232,
                160,
                116,
                83,
                161,
            ],
            timor_leste_0_19=[
                28718,
                29438,
                34084,
                33971,
                33672,
                32893,
                33310,
                32911,
                30362,
                30116,
                29296,
                27845,
                30860,
                28873,
                30685,
                31850,
                32432,
                30541,
                31252,
                31468,
            ],
        ),
    )
    c["age_targets"] = single_ages(c)
    return validate(c)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path, help="Solmara country-profile.json")
    cli.add_argument(
        "--out",
        type=Path,
        help="New control file. Omit to compare against the existing copy.",
    )
    args = cli.parse_args()
    facts = from_source(args.source)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(facts, f, indent=2, ensure_ascii=False)
            f.write("\n")
    elif facts != load():
        raise ValueError("Different source profile")
    print(facts["source"], sum(facts["age_targets"]), "residents")
