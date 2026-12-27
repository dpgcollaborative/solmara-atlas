"""Build a relocatable field notebook and three native Registry Stack projects."""

import argparse
import json
from pathlib import Path
import re
import shutil
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from agri_coverage import P2, I1, build as coverage, digest
from agri_registers import CUTOFF, prepare, require, sources

EDITION = "2026.8-AG1"
EARLY = "2025-12-12"
DOCS = ("AGRICULTURE.md", "AGRICULTURE-LAND.md", "AGRICULTURE-COVERAGE.md")
MAP_INPUTS = {
    "farmland.geojson": "ea5b7756340df11524a6b10ac292a37dccd06c1b57d6a1c8091baf8b9f92d4a1",
    "built-up.geojson": "51819be86f923b65f36580ccccfb7ee1ad410b06c6281d98d5f036429fe26a2f",
}


def links(doc):
    return [
        x
        for x in re.findall(r"\]\(([^)]+)\)", doc.read_text())
        if not x.startswith(("https://", "#"))
    ]


def hashes(folder):
    return {
        p.relative_to(folder).as_posix(): digest(p)
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p != folder / "SHA256SUMS"
    }


def verify(folder):
    expected = (folder / "SHA256SUMS").read_text()
    actual = "".join(f"{h}  {path}\n" for path, h in hashes(folder).items())
    require(actual == expected, "Agriculture kit changed")
    for doc in DOCS:
        for path in links(folder / doc):
            require(
                (folder / path).is_file()
                and (folder / path).resolve().is_relative_to(folder.resolve()),
                f"Broken link {doc} {path}",
            )
    meta = json.loads((folder / "agriculture.json").read_text())
    require(meta["version"] == EDITION and meta["snapshot"] == CUTOFF, "edition")
    return digest(folder / "SHA256SUMS")


def build(root, folder):
    folder.mkdir()
    import agri_land
    import agri_native
    import agri_view
    from population_households import write_csv, write_json
    from reconcile_population import check_source

    data = root / "data"
    inputs = root / "agriculture"
    country = data / "country"
    copied = [
        "business-roles",
        "people",
        "businesses",
        "premises",
        "households",
        "resources",
    ]
    check_source(
        data / "reconciled", P2, [f"registers/country/{t}.csv" for t in copied]
    )
    for t in copied:
        require(
            (country / f"{t}.csv").read_bytes()
            == (data / f"reconciled/registers/country/{t}.csv").read_bytes(),
            f"unreconciled source {t}",
        )
    for path, sha in MAP_INPUTS.items():
        require(digest(country / path) == sha, "cartography source changed")
    land = agri_land.build(data, folder)
    places = coverage(data, folder)
    src = sources(data, inputs, folder / "land")
    jan = prepare(src)
    dec = prepare(src, as_of=EARLY)
    reg = folder / "registers"
    reg.mkdir()
    for name in ("claims", "plots", "producers", "statements"):
        shutil.copyfile(inputs / "inputs" / (name + ".csv"), reg / (name + ".csv"))
    for name in ("ledger", "review", "beans"):
        write_csv(reg / (name + ".csv"), jan[name])
    write_csv(reg / "history.csv", dec["ledger"])
    agri_native.build(inputs, jan["native"], folder / "registry-stack")
    agri_view.write(root, folder)
    for name in DOCS:
        (folder / name).write_text(
            (root / name).read_text().replace("](data/agriculture/", "]("),
            encoding="utf-8",
        )
    meta = dict(
        version=EDITION,
        snapshot=CUTOFF,
        comparison=EARLY,
        open="index.html",
        sources={
            "2026.8-G2": land["manifest_sha256"],
            "2026.8-P2": P2,
            "2026.8-I1": I1,
            **MAP_INPUTS,
        },
        fields=land["fields"],
        candidates=land["candidates"],
        places=places["places"],
        mapped_places=places["mapped_places"],
        receipts=len(src["statements"]),
        review_rows=len(jan["review"]),
        projects={
            name: {t: len(rows) for t, rows in tables.items()}
            for name, tables in jan["native"].items()
        },
        limits="Synthetic field exercise. No population inference, title, production census, policy determination or transfer authority.",
    )
    write_json(folder / "agriculture.json", meta)
    (folder / "SHA256SUMS").write_text(
        "".join(f"{h}  {path}\n" for path, h in hashes(folder).items())
    )
    return verify(folder)


def package(folder, dest):
    verify(folder)
    with ZipFile(dest, "x") as z:
        for name in ["SHA256SUMS", *hashes(folder)]:
            p = ZipInfo(f"Solmara-{EDITION}/{name}", (2026, 1, 1, 0, 0, 0))
            p.external_attr = 0o100644 << 16
            z.writestr(
                p,
                (folder / name).read_bytes(),
                compress_type=ZIP_DEFLATED,
                compresslevel=9,
            )
    with ZipFile(dest) as z:
        require(
            z.testzip() is None
            and all(
                z.read(p) == (folder / p.split("/", 1)[1]).read_bytes()
                for p in z.namelist()
            ),
            "zip mismatch",
        )
    return digest(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["build", "verify", "package"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--zip", type=Path)
    args = parser.parse_args()
    if args.operation == "package":
        if args.zip is None or args.zip.resolve().is_relative_to(args.folder.resolve()):
            parser.error("Choose --zip outside the kit")
        print(package(args.folder.resolve(), args.zip))
    elif args.operation == "build":
        print(build(Path(__file__).resolve().parents[1], args.folder.resolve()))
    else:
        print(verify(args.folder.resolve()))
