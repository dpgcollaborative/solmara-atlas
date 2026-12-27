"""Reprice the G2 emergency journeys with K1's visit, return and ledger rules."""

import argparse
import json
import subprocess
from pathlib import Path

from emergency_access import DATA, OUTPUT as ACCESS, R1, verified
from reference_release import digest

K1 = "a1e5067817f642335b1a557d13b29121172eb2ceced50d9edf63a6e928b817a9"
OUTPUT = DATA / "emergency/affordability.json"
RUNNER = Path(__file__).with_suffix(".cjs")

# Cash is a spendable subset of opening funds. These are anonymous tests.
BUDGETS = [
    dict(id=key, label=label, opening=600, cash=cash, income=6500, spending=spending)
    for key, label, cash, spending in [
        ("pocket", "Small cash reserve", 20, 6000),
        ("limited", "Limited cash", 150, 6000),
        ("tight", "Higher bills", 600, 6740),
        ("reference", "K1 example", 600, 6000),
    ]
]
POLICIES = {
    "none": dict(label="No support", changes={}),
    "voucher": dict(label="Fare voucher", changes={"support": "voucher"}),
    "refund": dict(label="Refund at home", changes={"support": "refund"}),
    "host": dict(label="Free room", changes={"room": 0}),
    "leave": dict(label="Paid leave", changes={"wage": 0}),
}
SOLO = dict(
    meal=40,
    room=250,
    wage=300,
    work="shift",
    collection="none",
    support="none",
    companion=False,
    care=0,
    helperWage=0,
    bus=10,
    stage=6,
    shortFerry=40,
    pyr=180,
)
PRICES = dict(solo=SOLO, pair=dict(SOLO, companion=True, helperWage=300, care=60))
FEES = {"cyclone": 50, "ash": 0, "drought": 0, "slope": 0}


def verify_package(folder):
    files = [line[66:] for line in (folder / "SHA256SUMS").read_text().splitlines()]
    verified(folder, K1, files)
    if digest(folder / "r1/SHA256SUMS") != R1:
        raise ValueError("Different K1 timetable")
    return folder


def assess(plan, budget):
    if plan is None:
        return dict(test="unpriced", gap=None, balance=None)
    gap = max(0, plan["need"] - budget["cash"])
    balance = budget["opening"] + budget["income"] - budget["spending"] - plan["total"]
    return dict(
        test=("both" if gap else "month")
        if balance < 0
        else ("cash" if gap else "fits"),
        gap=gap,
        balance=balance,
    )


def check_outward(expected, out):
    keys = ("mode", "from", "to", "seconds", "line", "door")

    def legs(t):
        return [[leg.get(k) for k in keys] for leg in t["legs"]]

    if any(
        expected[k] != out[k] for k in ("status", "seconds", "arrival", "window")
    ) or legs(expected) != legs(out):
        raise ValueError(
            "K1 outward journey differs from the emergency access comparison"
        )


def queries(access):
    for slug, ex in access["cases"].items():
        for stage, record in ex["stages"].items():
            for choice, trip in record["trips"].items():
                profile, _, alt = choice.partition("_")
                route = {
                    **record["query"],
                    "profile": profile,
                    **(ex["alt"] if alt else {}),
                }
                suffix = "/".join((stage, profile, alt or "base"))
                yield slug, "service/" + suffix, route, trip
                if slug == "slope":
                    # Stop only. No last leg, confirmed shelter or assumed opening.
                    stop = dict(route, to=ex["end"])
                    del stop["site"]
                    yield slug, "stop/" + suffix, stop, None


def refresh():
    folder = verify_package(DATA / "journey-costs")
    access = json.loads(ACCESS.read_text())
    if access["parents"]["regional-access"] != R1:
        raise ValueError("Different emergency timetable")
    jobs = list(queries(access))
    batch = dict(
        requests=[dict(route=route, fee=FEES[slug]) for slug, _, route, _ in jobs],
        prices=PRICES,
        policies=POLICIES,
        budgets=BUDGETS,
    )
    run = subprocess.run(
        ["node", str(RUNNER), str(folder)],
        input=json.dumps(batch),
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    cases = {slug: {} for slug in access["cases"]}
    for (slug, key, route, expected), result in zip(
        jobs, json.loads(run.stdout), strict=True
    ):
        out = result["out"]
        if expected is not None:
            check_outward(expected, out)
            if out["destination_door"] != access["cases"][slug]["entrance"]:
                raise ValueError("Changed service door")
        trip = result["trip"]
        trip.update(route=route, arrival=out["arrival"], access=out["status"])
        cases[slug][key] = trip
    return dict(
        edition="2026.8-K1",
        manifest_sha256=K1,
        access_sha256=digest(ACCESS),
        budgets=BUDGETS,
        policies=POLICIES,
        prices=PRICES,
        fees=FEES,
        cases=cases,
    )


def rows(payload):
    for slug, cases in payload["cases"].items():
        for key, trip in cases.items():
            target, stage, profile, variant = key.split("/")
            q = trip["route"]
            for party in payload["prices"]:
                for policy in payload["policies"]:
                    plan = trip["plans"][party][policy] if trip["plans"] else None
                    for budget in payload["budgets"]:
                        yield dict(
                            exercise=slug,
                            target=target,
                            stage=stage,
                            profile=profile,
                            variant=variant,
                            party=party,
                            policy=policy,
                            budget=budget["id"],
                            cash=budget["cash"],
                            opening=budget["opening"],
                            income=budget["income"],
                            spending=budget["spending"],
                            door=q["door"],
                            destination=q.get("site", q.get("to")),
                            departure=q["departure"],
                            access=trip["access"],
                            local_help=trip["local_help"],
                            status=trip["status"],
                            nights=trip["nights"],
                            outward=None
                            if trip["outward"] is None
                            else trip["outward"]
                            * (1 + payload["prices"][party]["companion"]),
                            **{
                                k: plan[k] if plan else None
                                for k in (
                                    "fares",
                                    "relief",
                                    "food",
                                    "lodging",
                                    "care",
                                    "fees",
                                    "lost",
                                    "net",
                                    "total",
                                    "need",
                                )
                            },
                            **assess(plan, budget),
                        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    data = json.dumps(refresh(), ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    if check:
        if OUTPUT.read_text() != data:
            raise SystemExit("Stale emergency cost snapshot")
        print("Verified emergency costs against K1")
    else:
        OUTPUT.write_text(data)
        print("Wrote", OUTPUT.name)
