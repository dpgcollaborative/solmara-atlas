"""Rebuild the portable exercise and reusable G2 extracts from the reviewed inputs."""

import argparse
from collections import Counter
import csv
from io import StringIO
import json
from pathlib import Path

import reference_release
from emergency_geography import (
    geography,
    exercise_geography,
    MANIFEST_SHA256,
    verified_root,
)
from emergency_model import play, EVENT_LIMIT, GRANT, FIORETA

ROOT = Path(__file__).resolve().parents[1]
DATA = Path("data/emergency")
PAGE = Path("emergency/index.html")


def table(rows):
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def compare_at_stops(spec, geo, result):
    """Report where support arrived, without letting a map decide a case."""
    gaps = {p["id"] for p in geo["places"] if p["storm_minutes"] is None}
    totals = result["totals"]
    totals["packs_at_route_gap"] = 0
    totals["kits_without_carriers"] = totals["roof_kits"]
    for batch, row in zip(spec["batches"], result["ledger"], strict=True):
        if batch["at"] in gaps:
            totals["packs_at_route_gap"] += row["packs"]
        if batch["at"] == FIORETA and not geo["approaches"][FIORETA]["rainy_vehicle"]:
            totals["kits_without_carriers"] -= row["roof_kits"]


def cyclone_result(spec, code, geo):
    result = play(spec, code)
    compare_at_stops(spec, geo, result)
    t = result["totals"]
    town = "Olvessa" if code[0] == "1" else "Eastmere"
    reports = (
        "Two teams still owe returns. Their totals are unknown."
        if code[1] == "0"
        else "The two field returns cover 64 households, including 30 appeals."
    )
    result["receipts"] = [
        f"Your team distributed {t['packs']} packs in {town}. Distribution was open to households without a registry file.",
        f"{t['clinic_slots']} clinic slots remain. Files for {t['heard']} households arrived by day 3. {reports}",
        f"{t['corrected']} corrections accepted. {t['upheld']} refusals upheld. {t['approved']} households approved for this batch. The XSL 90 million envelope does not confer eligibility.",
        f"XSL {t['xsl']:,} sent to {t['sent']} households. {t['confirmed']} confirmed receipt by day 7. {t['usable_week']} had a stocked shop as well. {t['waiting']} approved households still await payment.",
    ]
    result["summary"] = (
        f"Of {t['households']} households, {t['approved']} were approved, {t['no_registry']} lacked registration, "
        f"{t['declined']} had refusals upheld and {t['outstanding']} still await a decision. "
        f"Of those approved, {t['waiting']} still await payment."
    )
    return result


def timeline(spec, results):
    """Emit the report following each choice. Reject spoilers across matching prefixes."""
    known = {}
    for result in results:
        run = result["run"]
        reports = [*result["receipts"], result["summary"]]
        for i, (stage, update) in enumerate(zip(spec["rounds"], reports, strict=True)):
            prefix = run[: i + 1]
            if known.setdefault(prefix, update) != update:
                raise ValueError(f"Update for {prefix} depends on a future decision")
            yield dict(
                run=run,
                round=i + 1,
                time=stage["time"],
                choice="AB"[int(run[i])],
                action=stage["choices"][int(run[i])][0],
                reveal=spec["rounds"][i + 1]["time"]
                if i + 1 < len(reports)
                else "Debrief",
                update=update,
            )


def encoded_json(data):
    return (
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    ).encode()


def check_exercise(spec, geo, results):
    ids = {p["id"] for p in geo["places"]}
    if len(spec["rounds"]) != 5 or any(len(r["choices"]) != 2 for r in spec["rounds"]):
        raise ValueError("The exercise needs five pairs of choices")
    if len(spec["focus"]) != 5 or not set(spec["focus"]) <= ids:
        raise ValueError("Check the place highlighted in each round")
    if not all(s["url"].startswith("https://") for s in spec["sources"]):
        raise ValueError("Use direct HTTPS sources")
    groups = spec["batches"]
    counts = Counter()
    for b in groups:
        if b["home"] not in ids or b["at"] not in ids:
            raise ValueError(f"Unknown location in {b['id']}")
        counts[b["home"]] += b["count"]
    for p in geo["places"]:
        capacity = p["households"] if spec["unit"] == "households" else p["residents"]
        if counts[p["id"]] > capacity or (
            "communes" in spec and p["commune_code"] != spec["communes"][p["id"]]
        ):
            raise ValueError(f"Check residence in {p['id']}")
    for i, r in enumerate(results):
        if r["run"] != f"{i:05b}" or not set(spec["metrics"]) <= r["totals"].keys():
            raise ValueError("Check run and metric names")
        for b, row in zip(groups, r["ledger"], strict=True):
            if row["id"] != b["id"] or not set(spec["columns"]) <= row.keys():
                raise ValueError(f"Check ledger at {b['id']}")


def render():
    import emergency_access
    import emergency_cost
    import emergency_ash
    import emergency_drought
    import emergency_slope

    root = verified_root()
    catalog = dict(
        edition=reference_release.EDITION, manifest_sha256=MANIFEST_SHA256, exercises={}
    )
    products = {}
    access = json.loads(emergency_access.OUTPUT.read_text())
    if access["parents"] != {
        "reference": MANIFEST_SHA256,
        "mobility-national": emergency_access.M2,
        "service-journeys": emergency_access.J1,
        "regional-access": emergency_access.R1,
    }:
        raise ValueError("Check the access editions")
    catalog["access"] = {"cases": "access.json", "journeys": "access.csv"}
    products[DATA / "access.csv"] = table(list(emergency_access.rows(access)))
    cost = json.loads(emergency_cost.OUTPUT.read_text())
    if cost["manifest_sha256"] != emergency_cost.K1 or cost[
        "access_sha256"
    ] != reference_release.digest(emergency_access.OUTPUT):
        raise ValueError("Rebuild affordability against the current journeys")
    catalog["affordability"] = {
        "snapshot": "affordability.json",
        "comparisons": "affordability.csv",
    }
    products[DATA / "affordability.csv"] = table(list(emergency_cost.rows(cost)))
    cost_cases = cost.pop("cases")
    payload = {}
    evidence = []
    for slug, model in (
        ("cyclone", None),
        ("drought", emergency_drought),
        ("ash", emergency_ash),
        ("slope", emergency_slope),
    ):
        folder = DATA if slug == "cyclone" else DATA / slug
        spec = json.loads((ROOT / folder / "incident.json").read_text())
        geo = geography(root) if model is None else exercise_geography(root, spec)
        runs = [f"{i:05b}" for i in range(32)]
        if model is None:
            results = [cyclone_result(spec, code, geo) for code in runs]
        else:
            results = [model.play(spec, code) for code in runs]
        check_exercise(spec, geo, results)
        for source in spec["sources"]:
            for number in source["rounds"]:
                evidence.append(
                    dict(
                        exercise=slug,
                        round=number,
                        label=spec["rounds"][number - 1]["label"],
                        title=source["title"],
                        url=source["url"],
                        lesson=source["lesson"],
                    )
                )
        payload[slug] = dict(incident=spec, geography=geo, results=results)
        case = access["cases"][slug]
        if (
            case["place"] not in {p["id"] for p in geo["places"]}
            or not {case["metric"], case["second"]} <= spec["metrics"].keys()
        ):
            raise ValueError("Check the access exercise join")
        payload[slug].update(access=case, parents=access["parents"])
        payload[slug]["cost"] = dict(cost, journeys=cost_cases[slug])
        if model is None:
            payload[slug].update(limit=EVENT_LIMIT, grant=GRANT)
        files = [
            "incident.json",
            "geography.json",
            "comparisons.csv",
            "ledger.csv",
            "timeline.csv",
        ]
        catalog["exercises"][slug] = dict(
            id=spec["id"],
            title=spec["title"],
            unit=spec["unit"],
            files={
                Path(name).stem: str((folder / name).relative_to(DATA))
                for name in files
            },
        )
        products[folder / "geography.json"] = encoded_json(geo)
        products[folder / "comparisons.csv"] = table(
            [dict(run=r["run"], **r["totals"]) for r in results]
        )
        products[folder / "ledger.csv"] = table(
            [dict(run=r["run"], **row) for r in results for row in r["ledger"]]
        )
        products[folder / "timeline.csv"] = table(list(timeline(spec, results)))
    catalog["evidence"] = "evidence.csv"
    products[DATA / "evidence.csv"] = table(evidence)
    products[DATA / "catalog.json"] = encoded_json(catalog)
    template = (ROOT / "scripts/emergency_view.html").read_text()
    if template.count("__ACCESS_SCRIPT__") != 1:
        raise ValueError("Check the access script marker")
    template = template.replace(
        "__ACCESS_SCRIPT__", (ROOT / "scripts/emergency_access.js").read_text()
    )
    if template.count("__COST_SCRIPT__") != 1:
        raise ValueError("Check the affordability script marker")
    template = template.replace(
        "__COST_SCRIPT__", (ROOT / "scripts/emergency_cost.js").read_text()
    )
    encoded = json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    if template.count("__EXERCISE__") != 1:
        raise ValueError("Check the embedded exercise marker")
    products[PAGE] = template.replace(
        "__EXERCISE__", encoded.replace("<", r"\u003c")
    ).encode()
    return products


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="compare without writing")
    args = cli.parse_args()
    for path, content in render().items():
        target = ROOT / path
        if args.check:
            if target.read_bytes() != content:
                raise SystemExit(f"Stale exercise file: {path}")
            print("Verified", path)
        else:
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(content)
            print("Wrote", path)
