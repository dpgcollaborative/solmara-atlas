"""Check the G2 package or resolve the shared atlas pointer with standard Python."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

EDITION = "2026.8-G2"
PARENT = "2026.8"
AS_OF = "2026-01-01"
VERSIONS = dict(
    edition=EDITION, addresses="2026.8-A4", housing="2026.8-H3", climate="2026.8-C3"
)
SITE = "2026.8-S1"
LAYOUT = "0d835f929bf027e31fabc6ba997729ef7d9c11f43efc69d9c30c3d58d538a5c3"
DATA = Path(__file__).resolve().parents[1] / "data"
CORE = (
    "solmara.gpkg",
    "addresses/addresses.gpkg",
    "addresses/housing.gpkg",
    "climate/climate.gpkg",
    "terraces/terraces.gpkg",
    "walks/effective.csv.gz",
    "walk.csv",
    "g2_transport.py",
    "explorer/district.js",
    "Growth.html",
    "country.json",
)
REQUIRED = set(CORE) | set(
    """
index.html Field.html Access.html Crossings.html Simulations.html Field.qgz Studies.qgz
catalog.json summary.json walk.json walks/summary.json walks/market_joins.gpkg walks/places.csv
addresses/Addresses.html addresses/Addresses.qgz addresses/Housing.qgz addresses/address_search.py
addresses/settlements.csv addresses/index.js climate/Climate.html climate/Climate.qgz climate/catalog.json
climate/terrain_review.csv terraces/terraces.csv terraces/terraces.json explorer/index.html
cartography/Chart.qgz cartography/SHA256SUMS cartography/Linework.html cartography/Simulations.html
national_transport.py _regional_transport.py verify_country.py HILLSIDE.md REFERENCE.md comparison.csv phases.csv floor-review.csv
orvan-nights.csv orvan-gardens.csv
""".split()
)


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def match(record, expected):
    for key, value in expected.items():
        if record.get(key) != value:
            raise ValueError(f"Different or missing {key}, expected {value}")


def check_versions(versions):
    match(versions, VERSIONS)


def check_pointer(pointer, checksum):
    match(
        pointer,
        dict(
            current=EDITION,
            root="reference",
            open="reference/index.html",
            inventory="reference/country.json",
            release="reference/reference.json",
            manifest_sha256=checksum,
            as_of=AS_OF,
            parent=PARENT,
        ),
    )


def require_files(names):
    if missing := REQUIRED - set(names):
        raise ValueError("Missing G2 files: " + ", ".join(sorted(missing)))


def inventory(root):
    products = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or path.suffix in (
            ".gpkg-wal",
            ".gpkg-shm",
            ".gpkg-journal",
            ".pyc",
        ):
            raise ValueError(f"Unexpected link or working file {path.name}")
        if path.is_file() and path.name != ".DS_Store" and path != root / "SHA256SUMS":
            products[path.relative_to(root).as_posix()] = digest(path)
    require_files(products)
    return products


def describe(root, products):
    country = read(root / "country.json")
    check_versions(country["versions"])
    counts = dict(
        places=415,
        residents=1318200,
        households=313233,
        structures=276936,
        walks=252263,
    )
    match(
        country,
        dict(**counts, administration=[1, 4, 12, 66], as_of=AS_OF, site_revision=SITE),
    )
    catalog = read(root / "catalog.json")
    match(catalog, dict(release=EDITION, parent=PARENT))
    match(catalog["inputs"], {"data/growth/national/growth.gpkg": LAYOUT})
    climate = read(root / "climate/catalog.json")
    match(
        climate,
        dict(
            edition=VERSIONS["climate"],
            parent=EDITION,
            occupancy=VERSIONS["addresses"],
            population_at=AS_OF,
            site_revision=SITE,
            growth_sha256=LAYOUT,
        ),
    )
    for name in (
        "solmara.gpkg",
        "addresses/addresses.gpkg",
        "terraces/terraces.csv",
        "terraces/terraces.json",
    ):
        match(climate["inputs"], {name: products[name]})
    for name in climate["files"]:
        if "climate/" + name not in products:
            raise ValueError(f"Missing climate file {name}")
    match(read(root / "terraces/terraces.json"), dict(context=EDITION, revision=SITE))
    match(read(root / "walk.json"), dict(edition=EDITION))
    match(
        read(root / "walks/summary.json"),
        dict(
            edition=VERSIONS["addresses"],
            site_revision=SITE,
            walks=counts["walks"],
            residents=counts["residents"],
        ),
    )
    district = (root / "explorer/district.js").read_text(encoding="utf-8")
    match(
        json.loads(district.split(" = ", 1)[1].strip().removesuffix(";")),
        dict(
            version=EDITION,
            addressVersion=VERSIONS["addresses"],
            housingVersion=VERSIONS["housing"],
        ),
    )
    for name, table, edition, parent, source in (
        ("addresses/addresses.gpkg", "edition", "addresses", "edition", "solmara.gpkg"),
        (
            "addresses/housing.gpkg",
            "housing_edition",
            "housing",
            "addresses",
            "addresses/addresses.gpkg",
        ),
    ):
        with closing(
            sqlite3.connect((root / name).as_uri() + "?mode=ro", uri=True)
        ) as db:
            if db.execute(f"select version,parent,sha256 from {table}").fetchall() != [
                (VERSIONS[edition], VERSIONS[parent], products[source])
            ]:
                raise ValueError(f"Wrong parent for {edition}")
            if edition == "addresses":
                places = {
                    f"addresses/places/{key}.js"
                    for (key,) in db.execute("select id from localities")
                }
                if len(places) != counts["places"] or places != {
                    k for k in products if k.startswith("addresses/places/")
                }:
                    raise ValueError("Inconsistent offline settlement coverage")
    return dict(
        **VERSIONS,
        parent=PARENT,
        site_revision=SITE,
        as_of=AS_OF,
        layout_sha256=LAYOUT,
        open="index.html",
        inventory="country.json",
        counts=counts,
        journeys=dict(
            households="walks/effective.csv.gz",
            weighted="walk.csv",
            router="g2_transport.py",
        ),
        comparison="comparison.csv",
        history="Growth.html",
        sha256={k: products[k] for k in CORE},
    )


def manifest(products):
    return "".join(f"{products[key]}  {key}\n" for key in sorted(products))


def seal(root):
    for name in ("reference.json", "SHA256SUMS", "verify_reference.py"):
        if (root / name).exists():
            raise FileExistsError(root / name)
    products = inventory(root)
    report = describe(root, products)
    with (root / "verify_reference.py").open("xb") as file:
        file.write(Path(__file__).read_bytes())
    with (root / "reference.json").open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    for name in ("verify_reference.py", "reference.json"):
        products[name] = digest(root / name)
    with (root / "SHA256SUMS").open("x", encoding="utf-8", newline="") as file:
        file.write(manifest(products))


def verify(root):
    products = inventory(root)
    if (root / "SHA256SUMS").read_bytes() != manifest(products).encode():
        raise ValueError(
            "Manifest mismatch. Restore a clean copy of this reference package."
        )
    if read(root / "reference.json") != describe(root, products):
        raise ValueError("Reference metadata does not match delivered products")
    return len(products)


def resolve(data=DATA):
    """Select the pinned package once at simulation startup. Never fall back to another edition."""
    data = Path(data).resolve()
    root = data / "reference"
    check_pointer(read(data / "atlas.json"), digest(root / "SHA256SUMS"))
    verify(root)
    return root


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "command", choices=("seal", "verify", "current"), nargs="?", default="verify"
    )
    cli.add_argument("folder", type=Path, nargs="?")
    args = cli.parse_args()
    if args.command == "current":
        print(EDITION, resolve(args.folder or DATA))
    else:
        root = (args.folder or Path(__file__).parent).resolve()
        if args.command == "seal":
            seal(root)
        print(EDITION, verify(root), "files verified", digest(root / "SHA256SUMS"))
