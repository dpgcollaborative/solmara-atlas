"""Build the standalone K1 scenario from pinned Atlas and January inputs."""

import csv
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from journey_cost_households import households
from journey_cost_survey import pairs

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PINS = {
    "reference/SHA256SUMS": "155a704f2e835e3c212e4f8c66722e20c66364d9e6dcda675ea4a6dfc1d14e2b",
    "mobility-national/SHA256SUMS": "dfb0c21503c4706165e51fc5d9d6fd954fe9ffe7e586c1055bc0e5b74756cf43",
    "service-journeys/SHA256SUMS": "89a57c7d1ea4d761b23f85bb7c0ebc3f36b5b731c97fcdbb3b7c3b9da3511ba9",
    "regional-access/SHA256SUMS": "047f22e69ec6c06124a9354654ff4cdfd7ece8ebbde2f8245cfd5172437991f7",
    "country/households.csv": "294356c3858fa3f10421ee04d294c795070d62a8bd3a1c5ac2a1aa4cc4c59f05",
    "country/budgets.csv": "a39cdea47771e7f1bba35309ae2a72fb83a72d924ff75e449a7cf61de07967df",
    "country/resources.csv": "2677f9287319d5fd91f15512a0a5805602263d91d54cb5af51f2c6257ec44118",
    "country/livelihoods.csv": "439ea898473d8f77dc403e3bca3f5082a628394f477b9e13381c10fac67b884d",
}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def check():
    for name, value in PINS.items():
        if digest(DATA / name) != value:
            raise ValueError(f"Changed input {name}")
    for parent in ("reference", "regional-access"):
        for line in (DATA / parent / "SHA256SUMS").read_text().splitlines():
            value, name = line.split("  ", 1)
            if parent == "regional-access" or name in (
                "solmara.gpkg",
                "addresses/addresses.gpkg",
            ):
                if digest(DATA / parent / name) != value:
                    raise ValueError(f"Changed input {name}")


def inputs():
    homes = households(ROOT)
    h = next(h for h in homes if h["id"] == "HH-0000003")

    def bank(collection="both", weather="rain", **options):
        route = dict(place=h["place"], door=h["door"], site="BK-006", weather=weather)
        if collection == "canceled":
            route["closed"] = ["FR-02"]
        return dict(
            household=h["id"],
            route=route,
            prices=dict(collection=collection, **options),
        )

    prices = dict(meal=40, room=250, wage=300, fee=50)
    examples = dict(
        halvi=bank(),
        dry=bank(weather="dry"),
        retry=bank("retry"),
        pension=bank("pension"),
        closed=bank("canceled"),
        helper=bank(companion=True, helperWage=300, care=60),
        clinic=dict(
            route=dict(place="ST-0739", door="D-0739-16145", site="HF-013"),
            prices=prices,
        ),
        orvan=dict(
            route=dict(place="ST-0904", door="D-0904-100702", site="HF-013"),
            prices=prices,
        ),
        galel=dict(
            route=dict(place="LC-020207-02", door="D-020207-02-100439", site="MK-001"),
            prices=dict(wage=300, meal=40),
        ),
    )
    return dict(
        edition="2026.8-K1",
        parents=PINS,
        homes=homes,
        pairs=pairs(ROOT),
        budget=dict(id="example", opening=600, cash=600, income=6500, spending=6000),
        surveyPrices=prices,
        examples=examples,
    )


def engine(out):
    for name in ("time.js", "ledger.js", "query.cjs"):
        shutil.copyfile(ROOT / "scripts" / ("journey_cost_" + name), out / name)


def audit(out):
    subprocess.run(
        [
            "mise",
            "exec",
            "--",
            "node",
            str(ROOT / "scripts/journey_cost_audit.cjs"),
            str(out),
        ],
        check=True,
        cwd=ROOT,
    )
    rows = json.loads(
        (out / "survey.js")
        .read_text()
        .splitlines()[0]
        .removeprefix("const survey=")[:-1]
    )
    write_table(out / "survey.csv", rows)
    write_table(out / "support.csv", json.loads((out / "support.json").read_text()))


def write_table(path, rows):
    if len(rows) != 830:
        raise ValueError("Incomplete clinic comparison")
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def prepare(out):
    check()
    out.mkdir()
    shutil.copytree(DATA / "regional-access", out / "r1")
    engine(out)
    (out / "economy.js").write_text(
        "const economy="
        + json.dumps(inputs(), separators=(",", ":"))
        + ";\nif(typeof module!=='undefined')module.exports=economy;\n"
    )
    audit(out)


def web(out):
    for name in ("view.js", "index.html", "view.css"):
        shutil.copyfile(ROOT / "scripts" / ("journey_cost_" + name), out / name)


def seal(out):
    for name in ("JOURNEY-COSTS.md", "JOURNEY-COST-SOURCES.md"):
        text = (ROOT / name).read_text()
        for local, portable in {
            "data/journey-costs/": "",
            "data/regional-access/": "r1/",
            "(REGIONAL-ACCESS.md": "(r1/REGIONAL-ACCESS.md",
            "[household story](HOUSEHOLD-ECONOMY.md#one-family-two-households)": "household story",
            "[cash actually on hand](data/country/resources.csv)": "cash actually on hand",
            "[January budget](data/country/budgets.csv)": "January budget",
        }.items():
            text = text.replace(local, portable)
        (out / name).write_text(text)
    files = sorted(p for p in out.rglob("*") if p.is_file() and p != out / "SHA256SUMS")
    (out / "SHA256SUMS").write_text(
        "".join(f"{digest(p)}  {p.relative_to(out)}\n" for p in files)
    )
    print(len(files), digest(out / "SHA256SUMS"))


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    prepare(folder)
    web(folder)
    seal(folder)
