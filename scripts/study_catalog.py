"""Check the current release and its source fingerprints using the standard library."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import national_catalog as nc

RELEASE = "2026.7"
PRODUCTS = {
    "solmara.gpkg",
    "Studies.qgz",
    "Simulations.html",
    "catalog.json",
    "summary.json",
    "current_places.csv",
    "restoration.csv",
}


def verify(folder):
    folder = folder.resolve()
    data = folder.parent
    files = nc.check_files(folder)
    if {p.relative_to(folder).as_posix() for p in files} != PRODUCTS:
        raise ValueError("Incomplete simulation package")
    catalog = json.loads((folder / "catalog.json").read_text())
    nc.verify(data / "national")
    parent = json.loads((data / "national/catalog.json").read_text())
    if (
        catalog["release"] != RELEASE
        or catalog["parent"] != nc.RELEASE
        or parent["release"] != nc.RELEASE
        or catalog["administrative_revision"] != parent["administrative_revision"]
    ):
        raise ValueError("Mixed geography releases")
    nc.validate_sources(data.parent, catalog["inputs"])
    package = folder / "solmara.gpkg"
    nc.validate_links(package, catalog["joins"])
    observed = nc.describe(package)
    if observed != catalog["layers"] or any(
        observed[k]["sha256"] != r["sha256"] for k, r in parent["layers"].items()
    ):
        raise ValueError("Layer or parent digest changed")
    with closing(nc.read(package)) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Invalid SQLite storage or foreign keys")
        if db.execute(
            "select id,parent from model_releases order by fid desc limit 1"
        ).fetchone() != (RELEASE, nc.RELEASE):
            raise ValueError("Broken release lineage")
        if dict(db.execute("select id,sha256 from model_inputs")) != catalog["inputs"]:
            raise ValueError("File inventory changed")
        if (
            dict(
                db.execute(
                    "select id,target||case optional when 1 then '?' else '' end from model_links"
                )
            )
            != catalog["joins"]
        ):
            raise ValueError("Link inventory changed")
        rows = dict(
            db.execute(
                "select id,digest from model_layers where source in (select id from model_inputs)"
            )
        )
        if rows != {k: r["sha256"] for k, r in observed.items()}:
            raise ValueError("Unregistered layer or source")
    return len(files)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(
        f"Verified {verify(cli.parse_args().folder)} products, parent snapshot and all registered inputs."
    )
