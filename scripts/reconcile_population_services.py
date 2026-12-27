"""Replay school choices and mobile visits against the same P2 allocation."""

from collections import Counter, defaultdict
import json
from pathlib import Path

import population_households as ph
import population_operations
import population_profile
import population_schools
import reconcile_population as population_core
from reconcile_civil import index, publication


def rollup(country, population):
    areas, coverage = publication(country, population)
    civil = index(ph.read_csv(population / "registration/areas.csv"), "code")
    places = index(ph.read_csv(population / "places.csv"), "place_id")
    schools = index(ph.read_csv(population / "schools/places.csv"), "place_id")
    if civil.keys() != areas.keys() or schools.keys() != places.keys():
        raise ValueError("P2 area and place keys do not match")
    districts = index(ph.read_csv(country / "districts.csv"), "districtCode")
    if districts.keys() != {p["district_code"] for p in places.values()}:
        raise ValueError("District school controls do not match P2")
    sums = defaultdict(Counter)
    for key, p in places.items():
        school = schools[key]
        if any(
            p[k] != school[k]
            for k in ("district_code", *population_schools.AGES.values())
        ):
            raise ValueError(f"Stale school cohort at {key}")
        counts = {
            k: int(v)
            for k, v in school.items()
            if k.endswith(("_demand", "_offerings", "_named"))
        }
        for code in population_core.codes(p):
            sums[code].update(counts)
    for code, area in areas.items():
        row = civil[code]
        if any(area[k] != row[k] for k in area.keys() & row.keys()) or (
            row["births"],
            row["registered_by_one"],
            row["under5_registered"],
        ) != (
            coverage[code]["estimatedBirths"],
            coverage[code]["registeredWithinOneYear"],
            coverage[code]["under5Registered"],
        ):
            raise ValueError(f"Stale registration controls at {code}")
        if code in districts:
            for level in population_schools.BANDS:
                if sums[code][level + "_offerings"] != int(
                    districts[code][level + "Schools"]
                ):
                    raise ValueError(f"Wrong {level} school inventory for {code}")
        yield area | row | sums[code]


def build(country: Path, reference: Path, parent: Path, population: Path):
    """Start after P2 registration. Do not reload an earlier service simulation."""
    for name in ("operations", "schools", "area_services.csv"):
        if (population / name).exists():
            raise FileExistsError(population / name)
    core = json.loads((population / "summary.json").read_text())
    civil = json.loads((population / "registration/summary.json").read_text())
    if (
        core["edition"] != population_core.VERSION
        or civil["edition"] != population_core.VERSION
    ):
        raise ValueError("Expected P2 population and registration")
    population_core.check_source(parent, population_core.P1, ["controls.json"])
    population_core.check_source(reference, ph.G2, ["solmara.gpkg"])
    controls = population_profile.load(parent / "controls.json")
    if controls != population_profile.load(population / "controls.json"):
        raise ValueError("P2 national planning controls differ from P1")
    schools = population_schools.build(reference, population)
    areas = list(rollup(country, population))
    national = next(row for row in areas if row["level"] == "country")
    if int(national["missed_by_one"]) != civil["missed_by_one"]:
        raise ValueError("Missing civil workload before scheduling")
    operations = population_operations.build(reference, population, controls)
    ph.write_csv(population / "area_services.csv", areas)
    return dict(schools=schools, operations=operations, areas=len(areas))
