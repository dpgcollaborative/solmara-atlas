"""Rebase the sealed climate study on the 2026.8 field atlas.

Call build(field_folder) after fixing the parent routes, summary and pads.
The climate surfaces, residential samples and hydraulic sections stay fixed.
"""

import argparse
import json
from pathlib import Path
import shutil
from zipfile import ZipFile

from osgeo import gdal, ogr
from osgeo_utils.samples import validate_gpkg

import climate_event as events
import climate_coast as coastal
import climate_model as model
from climate_model import csv_rows, read_json, write_json, write_rows
import climate_view
import national_catalog as nc
from national_services import layer as create_layer

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/climate"
EDITION = "2026.8-C2"
PARENT = "2026.8"
OCCUPANCY = "2026.8-A3"
INPUTS = ("solmara.gpkg", "summary.json", "terraces/terraces.csv")
gdal.UseExceptions()
ogr.UseExceptions()


def dispositions(raw, terraces):
    """Retain the original grade measurements alongside the pad result."""
    pads = {p["building_id"]: p for p in terraces}
    if not raw or len(pads) != len(terraces) or len(raw) != len(pads):
        raise ValueError("Incomplete or duplicate terrace inventory")
    rows = []
    for r in raw:
        p = pads.pop(r["building_id"], None)
        if not p or any(r[k] != p[k] for k in r):
            raise ValueError(f"Unmatched terrace at {r['door_id']}")
        rows.append(
            dict(
                r,
                disposition="terraced_pad",
                **{
                    k: p[k]
                    for k in (
                        "parcel_id",
                        "walk_id",
                        "footprint_pct",
                        "after_pct",
                        "pad_m",
                        "steps",
                    )
                },
            )
        )
    return rows


def check_exposure(folder, out):
    """Resample all 70 services, including the ATM that moved one cell west."""
    _, water, gt, _ = coastal.terrain()
    with gdal.Open(str(out / "coast/threshold_100m.tif")) as src:
        if src.GetGeoTransform() != gt:
            raise ValueError("Climate and terrain grids differ")
        threshold = src.ReadAsArray()
    with ogr.Open(str(folder / "solmara.gpkg")) as db:
        cells = {
            f["id"]: cell for f, cell in coastal.origins(db, "services", gt, water)
        }
    changed = []
    for site in csv_rows(SOURCE / "service_sites.csv"):
        key = site["service_id"]
        old = (
            int((float(site["latitude"]) - gt[3]) / gt[5]),
            int((float(site["longitude"]) - gt[0]) / gt[1]),
        )
        if old != cells[key]:
            changed.append(key)
    records = csv_rows(out / "coast/services.csv")
    flags = set()
    for r in records:
        k, cm = r["service_id"], int(r["level_cm"])
        i, j = cells[k]
        vicinity = (slice(max(i - 1, 0), i + 2), slice(max(j - 1, 0), j + 2))
        codes = threshold[vicinity][water[vicinity] == 0]
        limit = coastal.LEVELS_CM.index(cm) + 1
        window = (codes > 0) & (codes <= limit)
        measured = (
            int(0 < threshold[i, j] <= limit),
            int(window.all()),
            int(window.any()),
        )
        if measured != tuple(int(r[q]) for q in ("screened", "all_dry", "any_dry")):
            raise ValueError(
                f"Recompute coastal totals after reclassifying {k} at {cm} cm"
            )
        flags.add((k, cm))
    if len(flags) != len(records) or len(flags) != len(cells) * len(coastal.LEVELS_CM):
        raise ValueError("Missing or repeated coastal service observations")
    return dict(cases=len(flags), changed_cells=sorted(changed), changed_flags=0)


def _storm(folder, out, national):
    """Check that the inputs supporting the inherited hazard maps still coincide."""
    package = folder / "solmara.gpkg"
    storm = out / "storms"
    with ogr.Open(str(package)) as db:
        places = events.points(db, "places", "place_id")
        sites = events.points(db, "services", "id")
        stops = events.points(db, "net_stops", "id")
        crossings = events.points(db, "net_crossings", "id")
        hospitals = [
            k for k, s in sites.items() if s["kind"] in events.CLASSES["hospital"]
        ]
        for table, rows, key in (
            ("places", places, "place_id"),
            ("service_sites", sites, "service_id"),
        ):
            prior = csv_rows(SOURCE / (table + ".csv"))
            if {r[key] for r in prior} != set(rows):
                raise ValueError(f"Changed {table} inventory")
            for r in prior:
                rec = rows[r[key]]
                xy = (float(r["longitude"]), float(r["latitude"]))
                if table == "service_sites" and r[key] == "AT-002":
                    xy = stops["AT-002"]["xy"]
                if rec["xy"] != xy or rec["name"] != r["name"]:
                    raise ValueError(f"Changed climate location {r[key]}")
                if table == "places" and any(
                    str(rec[k]) != r[k]
                    for k in (
                        "residents",
                        "households",
                        "district_code",
                        "commune_code",
                    )
                ):
                    raise ValueError(f"Changed settlement {r[key]}")
                if table == "service_sites" and (
                    rec["settlementId"],
                    rec["category"],
                ) != (r["place_id"], r["category"]):
                    raise ValueError(f"Changed service geography {r[key]}")
        updated = model.service_sites(out, db)
    sections = csv_rows(storm / "crossings.csv")
    if {r["crossing_id"] for r in sections} != {
        k for k, v in crossings.items() if v["kind"] != "causeway"
    }:
        raise ValueError("Changed channel crossing inventory")
    for row in sections:
        crossing = crossings[row["crossing_id"]]
        if (
            crossing["xy"] != (float(row["lon"]), float(row["lat"]))
            or crossing["reach_id"] != row["reach_id"]
        ):
            raise ValueError(f"Changed crossing {row['crossing_id']}")
    plans = {
        pct: events.inspections([r for r in sections if int(r["increase_pct"]) == pct])
        for pct in events.INCREASES
    }
    # Keep climate samples at gazetteer centres but report a journey's
    # actual starting coordinates. Marindi now boards outside the hall.
    starts = {key: dict(p, xy=stops[key]["xy"]) for key, p in places.items()}
    access = events.hospital(storm, package, starts, hospitals, plans)
    for policy in plans[0]:
        base = national["operational_access"][policy]["hospital"]
        if access[policy]["paused"] != national["restrictions"][policy] or any(
            access[policy][k] != v for k, v in base.items()
        ):
            raise ValueError(f"Storm baseline differs from field atlas for {policy}")
    report = read_json(storm / "summary.json")
    report.update(edition=EDITION, parent=PARENT, hospital=access)
    report["interpretation"] = [
        s.replace("start at place points", "start at public place stops")
        for s in report["interpretation"]
    ]
    write_json(storm / "summary.json", report)
    return updated, report


def _spatial(out, sites, review, trips):
    lost = {
        r["place_id"]: int(r["residents"]) * int(r["newly_unreachable"])
        for r in trips
        if r["scenario"] == "combined_p14"
    }
    places = csv_rows(out / "places.csv")
    for p in places:
        p["stranded_14"] = lost[p["place_id"]]
    write_rows(out / "places.csv", places)
    services = {r["service_id"]: r for r in sites}
    path = out / "climate.gpkg"
    with ogr.Open(str(path), 1) as db:
        db.StartTransaction()
        for table, key, records in (
            ("service_sites", "service_id", services),
            ("places", "place_id", {k: {"stranded_14": n} for k, n in lost.items()}),
        ):
            layer = db.GetLayerByName(table)
            for f in layer:
                changes = records[f[key]]
                if any(f[k] != v for k, v in changes.items()):
                    for k, v in changes.items():
                        f.SetField(k, v)
                    if table == "service_sites":
                        point = ogr.Geometry(ogr.wkbPoint)
                        point.AddPoint_2D(changes["longitude"], changes["latitude"])
                        f.SetGeometry(point)
                    layer.SetFeature(f)
        db.CommitTransaction()
        typed = []
        for r in review:
            row = dict(r)
            for key in r:
                if key.endswith(("_pct", "_m")):
                    row[key] = float(r[key])
                if key in ("residents", "steps"):
                    row[key] = int(r[key])
            typed.append(row)
        create_layer(
            db,
            "terrain_review",
            "Original grade screen with field terrace results. Join pads by building_id.",
            typed,
        )
    errors = validate_gpkg.check(
        str(path), abort_at_first_error=False, extra_checks=True, warning_as_error=True
    )
    if errors:
        raise ValueError(str(errors[:3]))


def _visuals(folder, out, report, trips):
    # Reuse the sealed embedded climate cells and weather history. Redraw
    # the main roads, including the local bypass that now joins Island Road.
    html = (SOURCE / "Climate.html").read_text()
    head, payload = html.split('<script id="data" type="application/json">')
    text, tail = payload.split("</script>", 1)
    data = json.loads(text)
    with gdal.Open(str(out / "baseline_rain_mm.tif")) as raster:
        x, dx, _, y, _, dy = raster.GetGeoTransform()
    with ogr.Open(str(folder / "solmara.gpkg")) as db:
        data["roads"] = climate_view.group(
            [
                (round((lon - x) / dx, 3), round((lat - y) / dy, 3))
                for lon, lat in f.geometry().GetPoints()
            ]
            for f in db.GetLayerByName("net_edges")
            if f["class"] in ("main road", "causeway") or f["name"] == "Market Square"
        )
    for t in trips:
        place = data["places"][t["place_id"]]
        place["stop"] = [
            round((float(t["lon"]) - x) / dx, 3),
            round((float(t["lat"]) - y) / dy, 3),
        ]
        place["trips"][t["scenario"]] = (
            round(float(t["minutes"]), 2) if t["minutes"] else None
        )
    data["storms"] = report
    data["edition"] = EDITION
    encoded = json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    head = head.replace(
        "Solmara is fictional.",
        f"Solmara is fictional. Edition {EDITION} uses the public junction on River Road for Marindi journeys.",
    )
    tail = tail.replace("screen(s.xy)", 'screen(mode==="storms"?s.stop:s.xy)').replace(
        "db.places[id].xy", 'db.places[id][mode==="storms"?"stop":"xy"]'
    )
    tail = tail.replace(
        "Travel starts at the place centre and includes waiting.",
        "Travel starts at the public stop and includes waiting. Marindi uses the River Road stop.",
    )
    (out / "Climate.html").write_text(
        head
        + '<script id="data" type="application/json">'
        + encoded
        + "</script>"
        + tail
    )
    # The project already uses relative data sources. Refresh the metadata
    # and keep the hospital subtitle aligned with the transport graph.
    old = read_json(SOURCE / "storms/summary.json")["hospital"]["combined_p14"][
        "newly_unreachable"
    ]
    new = report["hospital"]["combined_p14"]["newly_unreachable"]
    with (
        ZipFile(SOURCE / "Climate.qgz") as src,
        ZipFile(out / "Climate.qgz", "w") as dst,
    ):
        for entry in src.infolist():
            raw = src.read(entry)
            if entry.filename.endswith(".qgs"):
                raw = raw.replace(
                    b"journeys start at place centres",
                    b"journeys start at settlement stops",
                )
                if old != new:
                    label = f"leaves {old:,} more residents".encode()
                    if label not in raw:
                        raise ValueError("Missing climate layout subtitle")
                    raw = raw.replace(label, f"leaves {new:,} more residents".encode())
            dst.writestr(entry, raw)


def build(folder):
    folder = Path(folder).resolve()
    out = folder / "climate"
    if out.exists():
        raise FileExistsError(out)
    national = read_json(folder / "summary.json")
    if national["release"] != PARENT:
        raise ValueError("Expected 2026.8 field geography")
    products = nc.check_files(SOURCE)
    catalog = read_json(SOURCE / "catalog.json")
    if {p.relative_to(SOURCE).as_posix() for p in products} != set(catalog["files"]) | {
        "catalog.json"
    }:
        raise ValueError("Incomplete climate archive")
    review = dispositions(
        csv_rows(SOURCE / "terrain_review.csv"),
        csv_rows(folder / "terraces/terraces.csv"),
    )
    for name in catalog["files"]:
        (out / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(SOURCE / name, out / name)
    write_rows(out / "terrain_review.csv", review)
    sites, report = _storm(folder, out, national)
    trips = csv_rows(out / "storms/hospital.csv")
    _spatial(out, sites, review, trips)
    _visuals(folder, out, report, trips)
    coast = read_json(out / "coast/summary.json")
    coast["service_check"] = check_exposure(folder, out)
    coast["inputs"][1:] = [
        f"{PARENT} places, residential_points and services",
        f"{OCCUPANCY} occupied doors and building footprints",
    ]
    write_json(out / "coast/summary.json", coast)
    info = read_json(out / "summary.json")
    info.update(
        edition=EDITION,
        parent=PARENT,
        occupancy=OCCUPANCY,
        terrain=dict(
            pads=len(review),
            residents=sum(int(r["residents"]) for r in review),
            interpretation="Original slopes describe the underlying terrain. Join terrain_review to terrace pads by building_id. The 100 m climate surface is unchanged.",
        ),
    )
    write_json(out / "summary.json", info)
    # Preserve the numerical projection fields, updating the edition tag
    # and the offline exporter's matching edition check together.
    tool = out / "climate_grid.py"
    tool.write_text(tool.read_text().replace(catalog["edition"], EDITION))
    for name in catalog["grids"]:
        with gdal.Open(str(out / name), gdal.GA_Update) as grid:
            grid.SetMetadataItem("edition", EDITION)
    catalog.update(
        edition=EDITION,
        parent=PARENT,
        occupancy=OCCUPANCY,
        inputs={key: nc.sha(folder / key) for key in INPUTS},
        source_manifest_sha256=nc.sha(SOURCE / "SHA256SUMS"),
        description="Fictional climate scenarios using the field network, unchanged weather surfaces and occupied cells. The input paths start at the national folder.",
    )
    write_json(out / "catalog.json", catalog)
    nc.seal(out, [out / k for k in [*catalog["files"], "catalog.json"]])
    return dict(
        edition=EDITION,
        products=verify(folder),
        pads=len(review),
        service_sites=len(sites),
        journeys=len(trips),
    )


def verify(folder):
    folder = Path(folder).resolve()
    out = folder / "climate"
    catalog = read_json(out / "catalog.json")
    if (catalog["edition"], catalog["parent"], catalog["occupancy"]) != (
        EDITION,
        PARENT,
        OCCUPANCY,
    ) or set(catalog["inputs"]) != set(INPUTS):
        raise ValueError("Mixed field climate editions")
    nc.validate_sources(folder, catalog["inputs"])
    checked = nc.check_files(out)
    if {p.relative_to(out).as_posix() for p in checked} != set(catalog["files"]) | {
        "catalog.json"
    }:
        raise ValueError("Incomplete field climate package")
    return len(checked)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["build", "verify"])
    cli.add_argument("folder", type=Path)
    opt = cli.parse_args()
    print((build if opt.command == "build" else verify)(opt.folder))
